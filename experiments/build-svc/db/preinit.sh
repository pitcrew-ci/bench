#!/bin/sh
# Copy the pre-initialized data directory into an empty data directory (a tmpfs),
# then start the official entrypoint. The entrypoint skips the init when "mysql" exists.
set -e
if [ ! -d /var/lib/mysql/mysql ]; then
  cp -a /x3c-seed/. /var/lib/mysql/
fi
exec docker-entrypoint.sh "$@"
