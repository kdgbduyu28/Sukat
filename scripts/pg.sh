#!/usr/bin/env bash
# Local Postgres for Sukat.
#
# Runs its own cluster (own data directory, own port) from the binaries bundled
# with Postgres.app, so it never touches any other project's database.
# No Postgres.app? Use `docker compose up -d` instead (same port, same login).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PGBIN="${SUKAT_PGBIN:-/Applications/Postgres.app/Contents/Versions/latest/bin}"
PGDATA="${SUKAT_PGDATA:-$ROOT/.pgdata}"
PGPORT="${SUKAT_DB_PORT:-5434}"
PGUSER="sukat"
PGDB="sukat"

die() { echo "error: $*" >&2; exit 1; }
[ -x "$PGBIN/pg_ctl" ] || die "Postgres binaries not found at $PGBIN (install Postgres.app, set SUKAT_PGBIN, or use docker compose)"

case "${1:-}" in
  init)
    if [ -f "$PGDATA/PG_VERSION" ]; then echo "cluster already exists at $PGDATA"; "$0" up; exit 0; fi
    "$PGBIN/initdb" -D "$PGDATA" -U "$PGUSER" --encoding=UTF8 --locale=C >/dev/null
    "$0" up
    "$PGBIN/psql" -h localhost -p "$PGPORT" -U "$PGUSER" -d postgres -qc "ALTER ROLE $PGUSER WITH PASSWORD '$PGUSER';"
    "$PGBIN/psql" -h localhost -p "$PGPORT" -U "$PGUSER" -d postgres -qc "CREATE DATABASE $PGDB OWNER $PGUSER;"
    echo "initialized database '$PGDB' on port $PGPORT (data in $PGDATA)"
    ;;
  up)
    if "$PGBIN/pg_ctl" -D "$PGDATA" status >/dev/null 2>&1; then
      echo "already running on port $PGPORT"
    else
      [ -d "$PGDATA" ] || die "no cluster at $PGDATA, run: $0 init"
      "$PGBIN/pg_ctl" -D "$PGDATA" -o "-p $PGPORT -k /tmp" -l "$PGDATA/server.log" -w start >/dev/null
      echo "started on port $PGPORT"
    fi
    ;;
  down)
    "$PGBIN/pg_ctl" -D "$PGDATA" -m fast stop
    ;;
  status)
    "$PGBIN/pg_ctl" -D "$PGDATA" status
    ;;
  psql)
    shift
    exec "$PGBIN/psql" -h localhost -p "$PGPORT" -U "$PGUSER" -d "$PGDB" "$@"
    ;;
  *)
    echo "usage: $0 {init|up|down|status|psql}" >&2; exit 2
    ;;
esac
