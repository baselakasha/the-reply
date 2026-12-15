#!/usr/bin/env bash
# Back up or restore the local Postgres (Docker service "db").
#   code/scripts/db.sh backup         -> data/backups/newspaper-YYYYMMDD-HHMMSS.dump  (keeps the last 10)
#   code/scripts/db.sh restore FILE   -> replaces the database contents with FILE (asks first)
#   code/scripts/db.sh list
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT/code"
DIR="$ROOT/data/backups"
mkdir -p "$DIR"
PSQL=(docker compose exec -T db)

case "${1:-}" in
  backup)
    OUT="$DIR/newspaper-$(date +%Y%m%d-%H%M%S).dump"
    "${PSQL[@]}" pg_dump -U newspaper -d newspaper -Fc > "$OUT.tmp"
    mv "$OUT.tmp" "$OUT"
    ls -1t "$DIR"/newspaper-*.dump | tail -n +11 | while read -r old; do rm -f "$old"; done
    echo "backup written: $OUT ($(du -h "$OUT" | cut -f1))"
    ;;
  restore)
    FILE="${2:?usage: scripts/db.sh restore FILE}"
    [ -f "$FILE" ] || { echo "no such file: $FILE" >&2; exit 1; }
    read -r -p "This REPLACES everything in the local database with $FILE. Type 'yes' to continue: " A
    [ "$A" = "yes" ] || { echo "cancelled"; exit 1; }
    "${PSQL[@]}" pg_restore -U newspaper -d newspaper --clean --if-exists --no-owner < "$FILE"
    echo "restored from $FILE"
    ;;
  list)
    ls -lht "$DIR"/newspaper-*.dump 2>/dev/null || echo "no backups yet"
    ;;
  *)
    echo "usage: scripts/db.sh backup | restore FILE | list" >&2; exit 2
    ;;
esac
