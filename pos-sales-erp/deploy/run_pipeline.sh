#!/usr/bin/env bash
# Scheduler wrapper: one call per store-day file. Works with cron or any enterprise job scheduler.
# Exit codes the scheduler can branch on:
#   0 = posted   1 = file rejected (moved to error dir)   3 = posted with held transactions (notify sales audit)
set -euo pipefail

ENV="${1:?usage: run_pipeline.sh <dev|test|prod> <file>}"
FILE="${2:?usage: run_pipeline.sh <dev|test|prod> <file>}"
APP_HOME="$(cd "$(dirname "$0")/../.." && pwd)"
CONFIG="$APP_HOME/pos-sales-erp/config/$ENV.json"
ARCHIVE_DIR="$(python3 -c "import json,sys; print(json.load(open(sys.argv[1]))['archive_dir'])" "$CONFIG")"
ERROR_DIR="$(python3 -c "import json,sys; print(json.load(open(sys.argv[1]))['error_dir'])" "$CONFIG")"
RUN_ID="$(date +%Y%m%dT%H%M%S)-$(basename "$FILE")"
OUT="$ARCHIVE_DIR/$RUN_ID.json"

echo "[$RUN_ID] env=$ENV file=$FILE"
if ! python3 "$APP_HOME/tools/pos_sales.py" "$FILE" --env "$ENV" > "$OUT"; then
  mv "$FILE" "$ERROR_DIR/"
  echo "[$RUN_ID] file rejected -> $ERROR_DIR"
  exit 1
fi

mv "$FILE" "$ARCHIVE_DIR/"
HELD="$(python3 -c "import json,sys; print(len(json.load(open(sys.argv[1]))['held']))" "$OUT")"
echo "[$RUN_ID] journal written to $OUT, held=$HELD"
[ "$HELD" -eq 0 ] || exit 3
