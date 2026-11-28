#!/usr/bin/env bash
# Pull the latest code and restart. Run: sudo bash /opt/earmark/deploy/update.sh
set -euo pipefail
cd /opt/earmark
sudo -u earmark git pull --ff-only
UV_PYTHON_INSTALL_DIR=/opt/uv-python uv pip install --python .venv/bin/python -r requirements.txt -q
chown -R earmark:earmark .venv
systemctl restart earmark
echo "Updated and restarted."
