#!/usr/bin/env bash
# shellcheck source-path=SCRIPTDIR
# K2 (micro model): the setup of two tool archives with and without the
# igzip shim of pit. The steps copy what actions/setup-go and
# actions/setup-node do: download an archive, then `tar xz`.
# Variants (the three steps of the setup time are in the sum):
#   off:     system gzip
#   igzip:   igzip is in PATH; the shim setup is timed (setup_ms)
#   install: no igzip; the setup installs the Ubuntu package isal (with the
#            apt lists of the image; an apt-get update only when it is needed), then makes
#            the shim (setup_ms holds both). The package files are removed
#            and the apt download cache is empty before each run.
# Metrics: dl_ms (both downloads), extract_ms (both extracts), setup_ms,
# total_ms = setup + download + extract, tiny_ms (100 starts of a small
# decompression: the cost of the extra program start).
# Must be true: the bytes of `tar -czf` are the same with and without the shim.
set -euo pipefail
# shellcheck source=lib.sh
source "$(dirname "$0")/lib.sh"
case "$(uname -m)" in
  x86_64) GOARCH=amd64 NODEARCH=x64; ARCHTAG=x64 ;;
  aarch64) GOARCH=arm64 NODEARCH=arm64; ARCHTAG=arm ;;
  *) echo "unknown arch" >&2; exit 1 ;;
esac
E="k2-$ARCHTAG"
GO_URL="https://go.dev/dl/go1.27.4.linux-$GOARCH.tar.gz"
NODE_URL="https://nodejs.org/dist/v22.23.5/node-v22.23.5-linux-$NODEARCH.tar.gz"
SHIM="$KC_WORK/shim"
IN="$KC_WORK/k2-in"
OUT="$KC_WORK/k2-out"
mkdir -p "$IN" "$OUT"
kc_facts
note "facts igzip_in_image=$(command -v igzip || echo none) gzip=$(gzip --version | head -1 | tr ' ' '_')"
note "facts isal_installed=$(dpkg -s isal 2>/dev/null | awk '/^Status/ {print $4}' || true)"

download() { curl -fsSL --retry 3 -o "$IN/go.tgz" "$GO_URL" && curl -fsSL --retry 3 -o "$IN/node.tgz" "$NODE_URL"; }
extract() {
  # The command line of @actions/tool-cache.
  rm -rf "$OUT/go" "$OUT/node"
  mkdir -p "$OUT/go" "$OUT/node"
  tar xz --warning=no-unknown-keyword --overwrite -C "$OUT/go" -f "$IN/go.tgz"
  tar xz --warning=no-unknown-keyword --overwrite -C "$OUT/node" -f "$IN/node.tgz"
}
# The package lists of the runner image, as they are at the start of the job.
# Each install run starts from them, as a new runner does.
APT_SNAP="$KC_WORK/apt-lists.tar"
sudo tar -C /var/lib/apt -cf "$APT_SNAP" lists
remove_isal() {
  sudo apt-get remove -y -qq isal >/dev/null 2>&1 || true
  sudo apt-get autoremove -y -qq >/dev/null 2>&1 || true
  sudo apt-get clean
  sudo rm -rf /var/lib/apt/lists
  sudo tar -C /var/lib/apt -xf "$APT_SNAP"
}
have_isal() { command -v igzip >/dev/null || sudo apt-get install -y -qq isal >/dev/null 2>&1 || { sudo apt-get update -qq >/dev/null; sudo apt-get install -y -qq isal >/dev/null; }; }

setup() {
  # setup <variant>: the pit step. Sets SETUP_MS and the PATH prefix.
  local v="$1" t0
  rm -rf "$SHIM" "$SHIM.apt"
  SETUP_MS=0
  APT_UPDATE=0
  PFX=""
  [ "$v" = off ] && return 0
  if [ "$v" = install ]; then remove_isal; fi
  if [ "$v" = igzip ]; then have_isal; fi
  t0=$(now_ms)
  "$KC_DIR/k2-shim.sh" "$SHIM" "$([ "$v" = install ] && echo install || echo on)" >"$KC_WORK/shim.out"
  SETUP_MS=$(($(now_ms) - t0))
  PFX="$SHIM:"
  APT_UPDATE=0
  [ -f "$SHIM.apt" ] && APT_UPDATE=1
  return 0
}

tiny() {
  # 100 starts of a small decompression through PATH.
  local t0
  head -c 20000 /dev/urandom | base64 | gzip -c >"$KC_WORK/tiny.gz"
  t0=$(now_ms)
  for _ in $(seq 1 100); do PATH="$PFX$PATH" gzip -dc "$KC_WORK/tiny.gz" >/dev/null; done
  echo $(($(now_ms) - t0))
}

one() {
  local v="$1" record="$2" t0 dl ex ti
  setup "$v"
  t0=$(now_ms); download; dl=$(($(now_ms) - t0))
  t0=$(now_ms); PATH="$PFX$PATH" extract; ex=$(($(now_ms) - t0))
  ti=$(tiny)
  [ "$record" = 1 ] || return 0
  emit "$E" "$v" setup_ms "$SETUP_MS"
  [ "$v" = install ] && emit "$E" "$v" apt_update_needed "$APT_UPDATE"
  emit "$E" "$v" dl_ms "$dl"
  emit "$E" "$v" extract_ms "$ex"
  emit "$E" "$v" total_ms $((SETUP_MS + dl + ex))
  emit "$E" "$v" tiny_ms "$ti"
}

# Verify: the shim is used for the extract; igzip is not used for compression.
have_isal
setup igzip
{
  note "verify shim_gunzip_path=$(PATH="$SHIM:$PATH" command -v gunzip) shim_gzip_path=$(PATH="$SHIM:$PATH" command -v gzip)"
  download
  strace -f -e trace=execve -o "$KC_WORK/st" env PATH="$SHIM:$PATH" tar xz -C "$OUT" -f "$IN/node.tgz" >/dev/null 2>&1 || true
  note "verify extract_execs=$(grep -c 'execve.*igzip' "$KC_WORK/st" 2>/dev/null || true)_igzip $(grep -c 'execve.*gzip' "$KC_WORK/st" 2>/dev/null || true)_gzip_total"
} || true
# Must be true: the bytes of tar -czf.
mkdir -p "$KC_WORK/tree"
cp -a "$OUT/node/." "$KC_WORK/tree/" 2>/dev/null || true
a=$(tar -C "$KC_WORK/tree" -czf - . | sha256sum | cut -c1-16)
b=$(PATH="$SHIM:$PATH" tar -C "$KC_WORK/tree" -czf - . | sha256sum | cut -c1-16)
c=$(tar -C "$KC_WORK/tree" -czf - . | sha256sum | cut -c1-16)
if [ "$a" = "$b" ] && [ "$a" = "$c" ]; then emit "$E" shim same_bytes 1; else emit "$E" shim same_bytes 0; fi
note "verify tar_czf sha_off=$a sha_shim=$b sha_off2=$c"
# A decompression of the shim output equals the system gzip output.
tar -C "$KC_WORK/tree" -czf "$KC_WORK/t.tgz" .
if PATH="$SHIM:$PATH" tar -tzf "$KC_WORK/t.tgz" >/dev/null && tar -tzf "$KC_WORK/t.tgz" >/dev/null; then emit "$E" shim roundtrip_ok 1; else emit "$E" shim roundtrip_ok 0; fi
rm -rf "$KC_WORK/tree"

for v in off igzip install; do one "$v" 0; done
for r in $(seq 1 "$X_ROUNDS"); do
  for v in $(order "$r" off igzip install); do one "$v" 1; done
done
remove_isal
