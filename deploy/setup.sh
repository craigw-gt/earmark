#!/usr/bin/env bash
# One-time server setup for Earmark on Ubuntu 24.04 or 26.04.
# Run as root from the cloned repo:   sudo bash /opt/earmark/deploy/setup.sh
# Safe to run again (e.g. after changing your domain or passcode).
set -euo pipefail

APP_DIR=/opt/earmark
[ "$(id -u)" -eq 0 ] || { echo "Run with sudo."; exit 1; }
[ -f "$APP_DIR/app/main.py" ] || { echo "Expected the code in $APP_DIR. See SETUP.md step 4."; exit 1; }

echo "== Earmark setup =="
read -rp "Your app address, without https:// (e.g. yourname-earmark.duckdns.org): " DOMAIN
DOMAIN=${DOMAIN#https://}; DOMAIN=${DOMAIN#http://}; DOMAIN=${DOMAIN%/}
while true; do
  read -rsp "Choose a passcode for the app (at least 10 characters): " PASSCODE; echo
  [ ${#PASSCODE} -ge 10 ] && break
  echo "Too short, try again."
done

echo "== Installing system packages =="
apt-get update -y
apt-get install -y ffmpeg git curl ufw debian-keyring debian-archive-keyring apt-transport-https gnupg

echo "== Installing Caddy (web server with automatic HTTPS) =="
if ! command -v caddy >/dev/null; then
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' | gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' > /etc/apt/sources.list.d/caddy-stable.list
  apt-get update -y && apt-get install -y caddy
fi

echo "== Adding swap so the voice model never runs out of memory =="
if ! swapon --show | grep -q .; then
  fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
  grep -q '/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

echo "== Creating app user and Python environment =="
id earmark >/dev/null 2>&1 || useradd --system --home "$APP_DIR" --shell /usr/sbin/nologin earmark
# The voice library supports Python 3.10-3.13, but Ubuntu 26.04 ships 3.14.
# uv installs a private Python 3.13 just for this app, so the Ubuntu version
# doesn't matter and the system Python is left alone.
if ! command -v uv >/dev/null; then
  curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR=/usr/local/bin INSTALLER_NO_MODIFY_PATH=1 sh
fi
export UV_PYTHON_INSTALL_DIR=/opt/uv-python
rm -rf "$APP_DIR/.venv"
uv venv --seed --python 3.13 --python-preference only-managed "$APP_DIR/.venv"
uv pip install --python "$APP_DIR/.venv/bin/python" -r "$APP_DIR/requirements.txt" -q
chmod -R a+rX /opt/uv-python

echo "== Downloading the voice model (about 350MB) =="
bash "$APP_DIR/scripts/download_models.sh"

echo "== Writing settings =="
SECRET_KEY=$(grep -s '^SECRET_KEY=' "$APP_DIR/.env" | cut -d= -f2- || true)
[ -n "$SECRET_KEY" ] || SECRET_KEY=$(python3 -c 'import secrets; print(secrets.token_hex(32))')
cat > "$APP_DIR/.env" <<EOF
PASSCODE=$PASSCODE
SECRET_KEY=$SECRET_KEY
BASE_URL=https://$DOMAIN
DATA_DIR=$APP_DIR/data
EOF
chmod 600 "$APP_DIR/.env"
mkdir -p "$APP_DIR/data"
chown -R earmark:earmark "$APP_DIR"

echo "== Starting the app =="
cp "$APP_DIR/deploy/earmark.service" /etc/systemd/system/earmark.service
systemctl daemon-reload
systemctl enable --now earmark
systemctl restart earmark

echo "== Configuring HTTPS for $DOMAIN =="
cat > /etc/caddy/Caddyfile <<EOF
$DOMAIN {
    encode gzip
    reverse_proxy 127.0.0.1:8000
}
EOF
systemctl reload caddy || systemctl restart caddy

echo "== Firewall: allow SSH, HTTP, HTTPS only =="
ufw allow OpenSSH >/dev/null
ufw allow 80/tcp >/dev/null
ufw allow 443/tcp >/dev/null
ufw --force enable >/dev/null

sleep 3
if systemctl is-active --quiet earmark; then
  echo
  echo "Done. Open https://$DOMAIN on your phone (HTTPS can take a minute the first time)."
else
  echo "The app didn't start. Run: journalctl -u earmark -n 50"
fi
