#!/usr/bin/env bash
# Sync the latest Men's CBB dashboard HTML into nba-prop-model/src/nba_props/web/static/cbb.html,
# commit & push to chrismcguirk07/nba-prop-model main, and deploy to Railway production
# (https://nba-prop-model-production.up.railway.app/cbb) with SUCCESS verification.
set -euo pipefail

CBB_REPO="/home/antigravity/chrismcguirk07/cbb-betting-model"
NBA_REPO="/home/antigravity/chrismcguirk07/nba-prop-model"
PROJECT_ID="4bfdae88-a947-47c2-a951-ffb45e62d777"
ENV_ID="004ddb5f-0125-43d8-a238-867b4b742568"
SERVICE_ID="652dc213-1b02-4587-a772-d9493902b398"
LIVE_URL="https://nba-prop-model-production.up.railway.app"
RAILWAY_BIN="${RAILWAY_BIN:-$HOME/.railway/bin/railway}"
if ! command -v "$RAILWAY_BIN" >/dev/null 2>&1; then
  RAILWAY_BIN="$(command -v railway)"
fi

DRY_RUN=0
SRC_HTML="$CBB_REPO/dashboards/cbb_dashboard.html"
MSG="Sync updated Men's CBB dashboard to /cbb"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run) DRY_RUN=1; shift ;;
    --src) SRC_HTML="$2"; shift 2 ;;
    -m|--message) MSG="$2"; shift 2 ;;
    *) echo "Unknown argument: $1" >&2; exit 2 ;;
  esac
done

if [[ ! -f "$SRC_HTML" ]]; then
  echo "ERROR: Could not find CBB dashboard HTML at $SRC_HTML" >&2
  exit 1
fi

DEST_HTML="$NBA_REPO/src/nba_props/web/static/cbb.html"

# 1. Verify JS syntax & unified NBA | NFL | CBB navigation before syncing
node -e '
const fs = require("fs"), vm = require("vm");
const h = fs.readFileSync(process.argv[1], "utf8");
const m = h.match(/<script>([\s\S]*?)<\/script>/);
if (!m) throw new Error("Missing <script> block");
new vm.Script(m[1]);
for (const href of ["href=\"/\"", "href=\"/nfl\"", "href=\"/cbb\""]) {
  if (!h.includes(href)) throw new Error("Missing sport toggle link " + href);
}
console.log("Verified CBB dashboard JS syntax & NBA|NFL|CBB toggle (" + h.length + " bytes)");
' "$SRC_HTML"

if [[ -f "$DEST_HTML" ]] && cmp -s "$SRC_HTML" "$DEST_HTML"; then
  echo "Already in sync: $DEST_HTML matches $SRC_HTML (no deploy needed)."
  exit 0
fi

if [[ "$DRY_RUN" -eq 1 ]]; then
  echo "[DRY RUN] Would copy $SRC_HTML -> $DEST_HTML, push main, and deploy to $LIVE_URL/cbb"
  exit 0
fi

git -C "$NBA_REPO" checkout main
git -C "$NBA_REPO" pull --ff-only origin main

cp "$SRC_HTML" "$DEST_HTML"
git -C "$NBA_REPO" add src/nba_props/web/static/cbb.html
if ! git -C "$NBA_REPO" diff --cached --quiet; then
  git -C "$NBA_REPO" commit -m "$MSG"
  git -C "$NBA_REPO" push origin main
fi

SESSION_ID="railway-cbb-sync-$(date +%s)-$$"
DEPLOY_JSON="$(
  cd "$NBA_REPO" && \
  RAILWAY_CALLER="skill:use-railway@1.7.0" RAILWAY_AGENT_SESSION="$SESSION_ID" \
  "$RAILWAY_BIN" up \
    --project "$PROJECT_ID" \
    --environment "$ENV_ID" \
    --service "$SERVICE_ID" \
    --detach --json \
    -m "$MSG"
)"
DEPLOY_ID="$(echo "$DEPLOY_JSON" | jq -r '.deploymentId // empty')"
if [[ -z "$DEPLOY_ID" ]]; then
  echo "ERROR: railway up did not return a deploymentId: $DEPLOY_JSON" >&2
  exit 1
fi
echo "Uploaded Railway deployment $DEPLOY_ID — polling status..."

FINAL_ST=""
for i in $(seq 1 24); do
  FINAL_ST="$(
    RAILWAY_CALLER="skill:use-railway@1.7.0" RAILWAY_AGENT_SESSION="$SESSION_ID" \
    "$RAILWAY_BIN" deployment list \
      --project "$PROJECT_ID" \
      --environment "$ENV_ID" \
      --service "$SERVICE_ID" \
      --limit 5 --json | jq -r --arg id "$DEPLOY_ID" '.[] | select(.id==$id) | .status'
  )"
  echo "  poll $i: $FINAL_ST"
  case "$FINAL_ST" in
    SUCCESS|FAILED|CRASHED|REMOVED|SKIPPED|NEEDS_APPROVAL|SLEEPING) break ;;
  esac
  sleep 10
done

if [[ "$FINAL_ST" != "SUCCESS" ]]; then
  echo "ERROR: Deployment $DEPLOY_ID ended with status: $FINAL_ST" >&2
  exit 1
fi

HTTP_NBA="$(curl -fsS -o /dev/null -w "%{http_code}" "$LIVE_URL/")"
HTTP_NFL="$(curl -fsS -o /dev/null -w "%{http_code}" "$LIVE_URL/nfl")"
HTTP_CBB="$(curl -fsS -o /dev/null -w "%{http_code}" "$LIVE_URL/cbb")"
echo "LIVE VERIFIED: / ($HTTP_NBA) | /nfl ($HTTP_NFL) | /cbb ($HTTP_CBB) — Deployment $DEPLOY_ID SUCCESS!"
