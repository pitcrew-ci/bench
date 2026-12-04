#!/usr/bin/env bash
# Shared helpers for the X1 Docker experiments.
# Each measurement prints one line: exp <id> <variant> <metric>=<value>
# The lines also go to $X_OUT, and summary.py reads that file.

X_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
X_OUT="${X_OUT:-${RUNNER_TEMP:-/tmp}/x1-results.txt}"
X_ROUNDS="${X_ROUNDS:-5}"
export X_DIR X_OUT X_ROUNDS

now_ms() { date +%s%3N; }

emit() {
  # emit <exp> <variant> <metric> <value>
  local line="exp $1 $2 $3=$4"
  echo "$line"
  echo "$line" >>"$X_OUT"
}

note() {
  # A fact or a side effect, not a measurement.
  local line="note $*"
  echo "$line"
  echo "$line" >>"$X_OUT"
}

# The sum of the flush requests and the write requests of all whole disks.
# Field 4+4=8 is writes completed; field 4+16=20 is flushes completed (kernel >= 5.5).
disk_counts() {
  local w=0 f=0 dev
  while read -r _ _ dev _ _ _ _ wr _ _ _ _ _ _ _ _ _ _ fl _; do
    [ -e "/sys/block/$dev" ] || continue
    case "$dev" in loop*|ram*|zram*|dm-*) continue ;; esac
    w=$((w + wr)); f=$((f + ${fl:-0}))
  done </proc/diskstats
  echo "$w $f"
}

DAEMON_JSON=/etc/docker/daemon.json
DAEMON_BASE="${RUNNER_TEMP:-/tmp}/daemon.base.json"

docker_setup() {
  # Keep the runner's daemon.json as the base, and stop the restart limit.
  if [ -f "$DAEMON_JSON" ]; then sudo cp "$DAEMON_JSON" "$DAEMON_BASE"; else echo '{}' >"$DAEMON_BASE"; fi
  sudo chmod 644 "$DAEMON_BASE"
  sudo mkdir -p /etc/systemd/system/docker.service.d
  printf '[Unit]\nStartLimitIntervalSec=0\n' | sudo tee /etc/systemd/system/docker.service.d/x1-limit.conf >/dev/null
  sudo systemctl daemon-reload
}

docker_wait() {
  
  for _ in $(seq 1 120); do
    if docker info >/dev/null 2>&1; then return 0; fi
    sleep 0.5
  done
  echo "docker did not start" >&2
  sudo journalctl -u docker --no-pager -n 50 >&2 || true
  return 1
}

docker_config() {
  # docker_config '<jq patch object>' [env lines for the service]
  local patch="$1" envs="${2:-}"
  jq -s '.[0] * .[1]' "$DAEMON_BASE" <(echo "$patch") | sudo tee "$DAEMON_JSON" >/dev/null
  if [ -n "$envs" ]; then
    printf '[Service]\n%s\n' "$envs" | sudo tee /etc/systemd/system/docker.service.d/x1-env.conf >/dev/null
  else
    sudo rm -f /etc/systemd/system/docker.service.d/x1-env.conf
  fi
  sudo systemctl daemon-reload
  sudo systemctl reset-failed docker docker.socket >/dev/null 2>&1 || true
  sudo systemctl restart docker
  docker_wait
}

docker_empty() {
  docker ps -aq | xargs -r docker rm -f >/dev/null 2>&1 || true
  docker system prune -af --volumes >/dev/null 2>&1 || true
  docker builder prune -af >/dev/null 2>&1 || true
}

TMPFS_ROOT=/mnt/x1-docker

dataroot_tmpfs_on() {
  sudo systemctl stop docker docker.socket
  sudo mkdir -p "$TMPFS_ROOT"
  mountpoint -q "$TMPFS_ROOT" && sudo umount "$TMPFS_ROOT"
  sudo mount -t tmpfs -o size=6g tmpfs "$TMPFS_ROOT"
  docker_config "{\"data-root\": \"$TMPFS_ROOT\"}"
}

dataroot_tmpfs_off() {
  sudo systemctl stop docker docker.socket
  mountpoint -q "$TMPFS_ROOT" && sudo umount "$TMPFS_ROOT"
  docker_config '{}'
}

runner_facts() {
  note "facts nproc=$(nproc)"
  note "facts mem_total_mb=$(awk '/MemTotal/ {print int($2/1024)}' /proc/meminfo)"
  note "facts mem_avail_mb=$(awk '/MemAvailable/ {print int($2/1024)}' /proc/meminfo)"
  note "facts kernel=$(uname -r)"
  note "facts docker=$(docker version --format '{{.Server.Version}}' 2>/dev/null)"
  note "facts containerd=$(containerd --version 2>/dev/null | awk '{print $3}')"
  note "facts storage_driver=$(docker info --format '{{.Driver}}' 2>/dev/null)"
  note "facts docker_root_disk_free_gb=$(df -BG --output=avail /var/lib/docker 2>/dev/null | tail -1 | tr -d ' G')"
  note "facts cpu=$(awk -F': ' '/model name/ {print $2; exit}' /proc/cpuinfo | tr ' ' '_')"
  note "facts pigz=$(command -v unpigz || echo none)"
  note "facts daemon_json=$(jq -c . "$DAEMON_JSON" 2>/dev/null || echo none)"
}

# Wait until a container is healthy. Prints the elapsed ms from $2 (start ms).
wait_healthy() {
  local name="$1" start="$2" limit_ms="${3:-120000}" s
  while :; do
    s=$(docker inspect -f '{{.State.Health.Status}}' "$name" 2>/dev/null || echo gone)
    if [ "$s" = healthy ]; then echo $(($(now_ms) - start)); return 0; fi
    if [ $(($(now_ms) - start)) -gt "$limit_ms" ]; then echo -1; return 1; fi
    sleep 0.05
  done
}
