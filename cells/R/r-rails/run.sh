#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/lib.sh"
port=$(svc_port)
export PGHOST=127.0.0.1 PGPORT="$port" PGUSER=postgres PGPASSWORD=postgres
cd "$BENCH_WORK/src/activerecord"
# A fixed subset: the base, persistence, transaction, relation, finder, migration and association test files.
bundle exec rake test:postgresql TEST="test/cases/{base,persistence,transactions,relations,finder,calculations,migration,dirty,callbacks,validations,autosave_association}_test.rb"
