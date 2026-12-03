#!/usr/bin/env bash
# Copy local best.pt to Lightsail (weights are not in git).
# Usage: LIGHTSAIL_HOST=3.14.42.168 SSH_KEY=~/.ssh/lightsail bash deploy/upload_yolo_weights.sh [path-to-best.pt]
set -euo pipefail
HOST="${LIGHTSAIL_HOST:-3.14.42.168}"
USER="${LIGHTSAIL_USER:-ubuntu}"
KEY="${SSH_KEY:-}"
SRC="${1:-$(cd "$(dirname "$0")/.." && pwd)/backend/models/damage_yolov8n/best.pt}"
REMOTE_DIR="/var/www/offmarketstream/backend/models/damage_yolov8n"

if [[ ! -f "$SRC" ]]; then
  echo "Missing weights: $SRC"
  exit 1
fi

SCP=(scp -o StrictHostKeyChecking=accept-new)
SSH=(ssh -o StrictHostKeyChecking=accept-new)
[[ -n "$KEY" ]] && SCP+=(-i "$KEY") && SSH+=(-i "$KEY")

echo "Uploading $(basename "$SRC") ($(( $(stat -f%z "$SRC" 2>/dev/null || stat -c%s "$SRC") / 1024 / 1024 )) MB) …"
"${SCP[@]}" "$SRC" "${USER}@${HOST}:/tmp/yolo_best.pt"
"${SSH[@]}" "${USER}@${HOST}" bash -s <<'REMOTE'
set -euo pipefail
DIR=/var/www/offmarketstream/backend/models/damage_yolov8n
sudo -u ubuntu mkdir -p "$DIR"
if [[ -f "$DIR/best.pt" ]]; then
  cp "$DIR/best.pt" "$DIR/best.pt.bak.$(date +%Y%m%d%H%M)"
fi
mv /tmp/yolo_best.pt "$DIR/best.pt"
chown ubuntu:ubuntu "$DIR/best.pt"
cd /var/www/offmarketstream/backend && source .venv/bin/activate
pip install -q -U 'ultralytics>=8.3.74'
sudo systemctl restart offmarketstream-api
sleep 4
curl -fsS http://127.0.0.1:8000/api/health
echo ""
REMOTE
echo "Done."