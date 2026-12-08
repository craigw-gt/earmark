#!/usr/bin/env bash
# Start the voicing helper (scripts/helper.py) automatically when you log in
# to this Mac, and keep it running in the background.
#   Install:  bash scripts/helper_login_item.sh
#   Remove:   bash scripts/helper_login_item.sh remove
# Its log is in ~/Library/Logs/earmark-helper.log
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LABEL=org.earmark.helper
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
LOG="$HOME/Library/Logs/earmark-helper.log"

launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
for _ in 1 2 3 4 5 6 7 8 9 10; do  # unloading finishes in the background
  launchctl print "gui/$(id -u)/$LABEL" >/dev/null 2>&1 || break
  sleep 1
done
if [ "${1:-}" = "remove" ]; then
  rm -f "$PLIST"
  echo "Removed. The helper won't start at login any more."
  exit 0
fi

[ -f "$ROOT/.env.helper" ] || { echo "Create .env.helper first (see SETUP.md step 9)."; exit 1; }
pkill -f "$ROOT/scripts/helper.py" 2>/dev/null || pkill -f "scripts/helper.py" 2>/dev/null || true
mkdir -p "$HOME/Library/LaunchAgents" "$HOME/Library/Logs"
cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array>
    <string>$ROOT/.venv/bin/python</string>
    <string>-W</string><string>ignore</string>
    <string>$ROOT/scripts/helper.py</string>
  </array>
  <key>WorkingDirectory</key><string>$ROOT</string>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>ThrottleInterval</key><integer>30</integer>
  <key>ProcessType</key><string>Interactive</string>
  <key>StandardOutPath</key><string>$LOG</string>
  <key>StandardErrorPath</key><string>$LOG</string>
</dict>
</plist>
EOF
launchctl bootstrap "gui/$(id -u)" "$PLIST"
sleep 10
tail -n 3 "$LOG"
echo
echo "Installed. If the log above says 'Operation not permitted', macOS is blocking"
echo "background access to this folder. Move the project out of Documents, Desktop"
echo "or Downloads (your home folder is fine) and run this again."
