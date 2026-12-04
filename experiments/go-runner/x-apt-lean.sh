#!/usr/bin/env bash
# x-apt-lean: apt-get update and apt-get install on the host runner without
# the slow side work.
# Workload: apt-get update, then apt-get install -y of 7 common CI packages
# (with their recommends, as a workflow does). The .deb files stay in the
# apt cache after round 0, so install_ms has no download.
# Before each run: the packages that the last run added are purged, and the
# package lists go back to the state at the start of the job.
#   off:     the runner default
#   nodoc:   dpkg path-exclude for man, doc and locale files, and the man-db
#            auto-update flag removed (no man-db trigger)
#   lean:    nodoc + dpkg force-unsafe-io + update of the Ubuntu sources
#            only, no translation files, no command-not-found update hook
set -euo pipefail
# shellcheck source=experiments/go-runner/lib.sh
source "$(dirname "$0")/lib.sh"
EXP=x-apt-lean
PKGS="libpq-dev libxml2-dev libxslt1-dev ffmpeg imagemagick postgresql-client redis-tools"
LISTS_SNAP="$G_WORK/lists-snap"
DPKG_CFG=/etc/dpkg/dpkg.cfg.d/99-x3b
APT_CFG=/etc/apt/apt.conf.d/99-x3b
PARTS="$G_WORK/sources-ubuntu"
export DEBIAN_FRONTEND=noninteractive

note "facts man_db_auto_update=$([ -e /var/lib/man-db/auto-update ] && echo present || echo absent)"
note "facts dpkg_cfg=$(find /etc/dpkg/dpkg.cfg.d/ -mindepth 1 -printf '%f,')"
note "facts sources_d=$(find /etc/apt/sources.list.d/ -mindepth 1 -printf '%f,')"
note "facts post_invoke=$(apt-config dump | grep -c 'Post-Invoke-Success' || true)"
note "facts lists_files=$(find /var/lib/apt/lists -maxdepth 1 -type f | wc -l)"
note "workload apt-get update; apt-get install -y $PKGS"

sudo rm -rf "$LISTS_SNAP"
sudo cp -a /var/lib/apt/lists "$LISTS_SNAP"
MANDB_FLAG=0
[ -e /var/lib/man-db/auto-update ] && MANDB_FLAG=1
mkdir -p "$PARTS"
for f in /etc/apt/sources.list.d/ubuntu.sources /etc/apt/sources.list.d/ubuntu.list; do
  [ -e "$f" ] && cp "$f" "$PARTS/"
done
note "facts lean_sources=$(find "$PARTS" -mindepth 1 -printf '%f,')"
dpkg-query -W -f='${Package}\n' | sort >"$G_WORK/base-pkgs"

set_variant() {
  sudo rm -f "$DPKG_CFG" "$APT_CFG"
  if [ "$MANDB_FLAG" = 1 ]; then sudo touch /var/lib/man-db/auto-update; fi
  case "$1" in
    nodoc|lean)
      printf 'path-exclude=/usr/share/man/*\npath-exclude=/usr/share/doc/*\npath-exclude=/usr/share/locale/*\n' | sudo tee "$DPKG_CFG" >/dev/null
      sudo rm -f /var/lib/man-db/auto-update ;;
  esac
  if [ "$1" = lean ]; then
    echo 'force-unsafe-io' | sudo tee -a "$DPKG_CFG" >/dev/null
    printf 'Acquire::Languages "none";\n#clear APT::Update::Post-Invoke-Success;\nDir::Etc::SourceParts "%s";\n' "$PARTS" | sudo tee "$APT_CFG" >/dev/null
  fi
}

reset_state() {
  local added
  dpkg-query -W -f='${Package}\n' | sort >"$G_WORK/now-pkgs"
  added=$(comm -13 "$G_WORK/base-pkgs" "$G_WORK/now-pkgs" | tr '\n' ' ')
  if [ -n "$added" ]; then
    # shellcheck disable=SC2086
    sudo apt-get purge -y -qq $added >/dev/null 2>&1 || true
  fi
  sudo rm -rf /var/lib/apt/lists
  sudo cp -a "$LISTS_SNAP" /var/lib/apt/lists
  sync
}

one_run() {
  local v="$1" record="$2" t_up t_in
  reset_state
  set_variant "$v"
  t_up=$(ms sudo apt-get update)
  cp "$G_WORK/last.log" "$G_WORK/update-$v.log"
  # shellcheck disable=SC2086
  t_in=$(ms sudo -E apt-get install -y $PKGS)
  cp "$G_WORK/last.log" "$G_WORK/install-$v.log"
  [ "$record" = 1 ] || return 0
  emit "$EXP" "$v" update_ms "$t_up"
  emit "$EXP" "$v" install_ms "$t_in"
  emit "$EXP" "$v" total_ms $((t_up + t_in))
  emit "$EXP" "$v" update_sources "$(grep -cE '^(Hit|Get|Ign):' "$G_WORK/update-$v.log" || true)"
  emit "$EXP" "$v" mandb_trigger "$(grep -c 'Processing triggers for man-db' "$G_WORK/install-$v.log" || true)"
  emit "$EXP" "$v" man_page_present "$([ -e /usr/share/man/man1/ffmpeg.1.gz ] && echo 1 || echo 0)"
  emit "$EXP" "$v" new_pkgs "$(grep -oE '[0-9]+ newly installed' "$G_WORK/install-$v.log" | awk '{print $1}')"
}

# Round 0 fills the .deb cache.
one_run off 0
for _ in $(seq 1 "$X_ROUNDS"); do
  for v in off nodoc lean; do one_run "$v" 1; done
done
ffmpeg -version >/dev/null && pg_config --version >/dev/null && note "verify tools_run=yes"
set_variant off
grep 'Processing triggers' "$G_WORK/install-off.log" | sort | uniq -c | tr -s ' ' | while read -r l; do note "verify off_trigger $(echo "$l" | tr ' ' '_')"; done
