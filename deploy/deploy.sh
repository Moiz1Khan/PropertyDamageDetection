#!/usr/bin/env bash
set -euo pipefail

APP_ROOT="/var/www/offmarketstream"
cd "$APP_ROOT"

echo "==> Pull latest (if not already updated by CI)"
git fetch origin main
git reset --hard origin/main

echo "==> Backend"
mkdir -p "$APP_ROOT/backend/uploads/property"
chown -R ubuntu:ubuntu "$APP_ROOT/backend/uploads" 2>/dev/null || true

cd "$APP_ROOT/backend"
python3 -m venv .venv
source .venv/bin/activate
pip install -q --upgrade pip
pip install -q -r requirements.txt
if [ -f requirements-cv.txt ]; then
  pip install -q -r requirements-cv.txt
fi
mkdir -p "$APP_ROOT/backend/models/damage_yolov8n"

echo "==> Backend import smoke test"
python -c "from app.main import app"

echo "==> Frontend"
cd "$APP_ROOT/frontend"
export VITE_API_URL="/api"
if command -v npm >/dev/null 2>&1; then
  npm ci
  npm run build
else
  echo "npm not found; install Node.js on the server (see deploy/README.md)"
  exit 1
fi

echo "==> Restart API"
sudo systemctl restart offmarketstream-api
sleep 5
sudo systemctl reload nginx || sudo systemctl restart nginx

echo "==> Health check"
ok=0
for i in $(seq 1 15); do
  if curl -fsS http://127.0.0.1:8000/api/health >/dev/null; then
    ok=1
    break
  fi
  sleep 3
done
if [ "$ok" -ne 1 ]; then
  echo "API health check failed"
  sudo journalctl -u offmarketstream-api -n 100 --no-pager || true
  sudo systemctl status offmarketstream-api --no-pager || true
  exit 1
fi
curl -fsS http://127.0.0.1:8000/api/health
echo ""
echo "Deploy complete."
