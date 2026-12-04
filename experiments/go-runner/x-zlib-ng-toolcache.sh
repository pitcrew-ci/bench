#!/usr/bin/env bash
# x-zlib-ng-toolcache: faster DEFLATE for the host work of a job:
# tool-cache .tar.gz archives, pip wheels and git packs.
# Workloads (inputs are on the local disk; no network in the timed part):
#   tar_ms: tar -xzf of the Go 1.27.4 and Node 22.23.5 archives for this
#           CPU, as @actions/tool-cache does on a cache miss
#   pip_ms: pip install --no-index --no-compile of 10 pinned packages and their dependencies into a new folder
#   git_ms: git clone --no-local of cli/cli (full history) from a local copy
#   off:   /usr/bin/gzip and the system libz.so.1
#   igzip: /usr/local/bin/gzip and gunzip -> igzip (package isal)
#   zlibng: igzip + LD_PRELOAD of zlib-ng 2.3.3 built with ZLIB_COMPAT=ON
set -euo pipefail
# shellcheck source=experiments/go-runner/lib.sh
source "$(dirname "$0")/lib.sh"
EXP=x-zlib-ng-toolcache
ZNG_SHA=12731092979c6d07f42da27da673a9f6c7b13586   # zlib-ng 2.3.3
GOVER=1.27.4
NODEVER=22.23.5
case "$(uname -m)" in
  x86_64) GOARCHN=amd64; NODEARCH=x64
    GO_SHA=7226736c2339719cda28fbf3a54d71aa63bcefe376e98cef00034268dab24840
    NODE_SHA=c54118104acc524633b5abe106bbf44a53126ec8b4e5fa105cb92b5d7de8a1a1 ;;
  aarch64) GOARCHN=arm64; NODEARCH=arm64
    GO_SHA=3392582988a273a87ab5043ee1b2c9c17a2c3c00580bf9326c47a2e0aaaeac92
    NODE_SHA=8bd3dc69eee8f3f226315a80d7d1d4faccf217a4c8fae500168ac2e38f3bdba3 ;;
esac
IN="$G_WORK/in"
mkdir -p "$IN"

# Inputs.
curl -fsSL -o "$IN/go.tar.gz" "https://go.dev/dl/go$GOVER.linux-$GOARCHN.tar.gz"
curl -fsSL -o "$IN/node.tar.gz" "https://nodejs.org/dist/v$NODEVER/node-v$NODEVER-linux-$NODEARCH.tar.gz"
echo "$GO_SHA  $IN/go.tar.gz" | sha256sum -c --quiet
echo "$NODE_SHA  $IN/node.tar.gz" | sha256sum -c --quiet
python3 -m venv "$G_WORK/venv"
"$G_WORK/venv/bin/pip" -q download -d "$IN/wheels" --only-binary=:all: \
  numpy==2.5.5 pandas==3.1.2 scipy==1.18.1 matplotlib==3.11.2 pillow==13.0.0 \
  requests==2.34.2 sqlalchemy==2.1.9 pydantic==2.14.4 boto3==1.44.18 pytest==9.2.0
note "workload wheels=$(find "$IN/wheels" -name '*.whl' | wc -l) wheels_mb=$(du -sm "$IN/wheels" | cut -f1)"
git clone -q --mirror "https://github.com/$CLI_REPO" "$IN/cli.git"
note "workload git_pack_mb=$(du -sm "$IN/cli.git" | cut -f1) tar_mb=$(du -smc "$IN"/*.tar.gz | tail -1 | cut -f1)"

# Tools.
command -v igzip >/dev/null || sudo apt-get install -y -qq isal >/dev/null
note "facts igzip=$(igzip --version 2>&1 | head -1 | tr ' ' '_') gzip=$(/usr/bin/gzip --version | head -1 | tr ' ' '_')"
note "facts system_libz=$(readlink -f "$(ldconfig -p | awk '/libz.so.1 / {print $NF; exit}')")"
fetch_src zlib-ng/zlib-ng "$ZNG_SHA" "$G_WORK/zng-src"
cmake -S "$G_WORK/zng-src" -B "$G_WORK/zng-build" -DZLIB_COMPAT=ON -DBUILD_TESTING=OFF -DCMAKE_BUILD_TYPE=Release >/dev/null
cmake --build "$G_WORK/zng-build" -j "$(nproc)" >/dev/null
ZNG_LIB=$(find "$G_WORK/zng-build" -name 'libz.so.1*' -type f | head -1)
note "facts zlibng_lib=$(basename "$ZNG_LIB")"

SHIM="$G_WORK/shim"
mkdir -p "$SHIM"
ln -sf "$(command -v igzip)" "$SHIM/gzip"
ln -sf "$(command -v igzip)" "$SHIM/gunzip"

# with_variant <variant> <command ...>
with_variant() {
  local v="$1"; shift
  case "$v" in
    off) env "$@" ;;
    igzip) env PATH="$SHIM:$PATH" "$@" ;;
    zlibng) env PATH="$SHIM:$PATH" LD_PRELOAD="$ZNG_LIB" "$@" ;;
  esac
}

one_round() {
  local v="$1" t out="$G_WORK/out"
  rm -rf "$out"; mkdir -p "$out/go" "$out/node"
  sync
  t=$(ms with_variant "$v" bash -c "tar -xzf '$IN/go.tar.gz' -C '$out/go' && tar -xzf '$IN/node.tar.gz' -C '$out/node'")
  emit "$EXP" "$v" tar_ms "$t"
  t=$(ms with_variant "$v" "$G_WORK/venv/bin/pip" install -q --no-index --no-compile --no-deps --target "$out/site" "$IN"/wheels/*.whl)
  emit "$EXP" "$v" pip_ms "$t"
  t=$(ms with_variant "$v" git clone -q --no-local --bare "$IN/cli.git" "$out/cli.git")
  emit "$EXP" "$v" git_ms "$t"
}

for _ in $(seq 1 "$X_ROUNDS"); do
  for v in off igzip zlibng; do one_round "$v"; done
done

# Verify.
note "verify igzip_gzip=$(with_variant igzip sh -c 'command -v gzip; gzip --version 2>&1 | head -1' | tr ' \n' '_,')"
note "verify zlibng_python=$(with_variant zlibng python3 -c 'import zlib; print(zlib.ZLIB_RUNTIME_VERSION)')"
note "verify off_python=$(python3 -c 'import zlib; print(zlib.ZLIB_RUNTIME_VERSION)')"
note "verify zlibng_git_libs=$(with_variant zlibng env LD_DEBUG=libs git --version 2>&1 | grep -c zng-build || true)"
if command -v strace >/dev/null; then
  with_variant igzip strace -f -e trace=execve -o "$G_WORK/st" tar -tzf "$IN/node.tar.gz" >/dev/null 2>&1 || true
  note "verify tar_exec=$(grep -oE 'execve\("[^"]*gzip"' "$G_WORK/st" | head -1 | tr -d '"' || true)"
fi
