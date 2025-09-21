#!/usr/bin/env bash
set -euo pipefail

echo "Starting AI Trends Collector Scheduler"
echo "API_URL: ${API_URL:-}"
echo "CRON_SCHEDULE: ${CRON_SCHEDULE:-0 */6 * * *}"
echo "CRON_MODE: ${CRON_MODE:-collect}"
echo "API_TOKEN: ${API_TOKEN:+[SET]}${API_TOKEN:-[NOT SET]}"

# Resolve absolute python path for cron
PYBIN="$(command -v python || command -v python3 || echo /usr/local/bin/python)"
echo "Using Python at: $PYBIN"

# Build API client command
API_TOKEN_ARG=""
if [[ -n "${API_TOKEN:-}" ]]; then
  API_TOKEN_ARG="--token ${API_TOKEN}"
fi

# Default values if not set
API_URL="${API_URL:-http://localhost:8000}"
CRON_SCHEDULE="${CRON_SCHEDULE:-0 */6 * * *}"
CRON_MODE="${CRON_MODE:-collect}"

# Ensure log file exists
mkdir -p /var/log/cron
touch /var/log/cron/scheduler.log

# Lightweight connectivity test (non-fatal)
echo "Testing API connectivity..."
if ${PYBIN} /app/api_client.py --url "${API_URL}" ${API_TOKEN_ARG} health; then
  echo "API connection OK"
else
  echo "Warning: API connectivity test failed (will still schedule cron)"
fi

# Wrapper script to avoid overlaps and add logging
WRAPPER=/usr/local/bin/run_ai_trends.sh
cat > "$WRAPPER" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail

LOG_FILE="/var/log/cron/scheduler.log"
LOCK_FILE="/tmp/ai_trends_cron.lock"

# Expand env at runtime (cron provides these)
PYBIN="${PYBIN}"
API_URL="${API_URL}"
API_TOKEN="${API_TOKEN:-}"
CRON_MODE="${CRON_MODE}"

API_TOKEN_ARG=""
if [[ -n "${API_TOKEN}" ]]; then
  API_TOKEN_ARG="--token ${API_TOKEN}"
fi

log() {
  echo "$(date '+%Y-%m-%d %H:%M:%S') - $*" >> "$LOG_FILE"
}

# basic lock
if [[ -f "$LOCK_FILE" ]] && kill -0 "$(cat "$LOCK_FILE")" 2>/dev/null; then
  log "Another run is active; skipping"
  exit 0
fi
echo $$ > "$LOCK_FILE"
trap 'rm -f "$LOCK_FILE"' EXIT

# quick health check (non-fatal)
if ! curl -fsS --max-time 10 "${API_URL}/health" >/dev/null 2>&1; then
  log "API health check failed; will try anyway"
fi

log "Triggering ${CRON_MODE} run"
if ${PYBIN} /app/api_client.py --url "${API_URL}" ${API_TOKEN_ARG} trigger --mode "${CRON_MODE}" --wait >> "$LOG_FILE" 2>&1; then
  log "Run completed"
else
  log "Run FAILED (exit $?)"
  exit 1
fi
EOF
chmod +x "$WRAPPER"

# Write crontab (include PATH & needed env)
CRON_TMP=/tmp/crontab
{
  echo "PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
  echo "PYBIN=${PYBIN}"
  echo "API_URL=${API_URL}"
  echo "API_TOKEN=${API_TOKEN:-}"
  echo "CRON_MODE=${CRON_MODE}"
  echo "${CRON_SCHEDULE} ${WRAPPER}"
} > "$CRON_TMP"

crontab "$CRON_TMP"

# Start cron in foreground so container stays alive
echo "Scheduler started. Tailing /var/log/cron/scheduler.log..."
cron
tail -f /var/log/cron/scheduler.log
