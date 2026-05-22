#!/bin/bash
# Install and start camera64.service (systemd, auto-start on boot).
# Runs batch_focus_capture.py in the background, restarts on failure.

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
SERVICE_USER="${USER:-paalab}"

echo "Creating /etc/systemd/system/camera64.service ..."
cat <<EOF | sudo tee /etc/systemd/system/camera64.service > /dev/null
[Unit]
Description=64MP Arducam batch focus capture
After=network.target

[Service]
Type=simple
User=$SERVICE_USER
WorkingDirectory=$SCRIPT_DIR
ExecStart=/usr/bin/python3 $SCRIPT_DIR/batch_focus_capture.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable camera64.service
sudo systemctl start camera64.service

echo "Done. Check status with:"
echo "  sudo systemctl status camera64.service"
echo "  sudo journalctl -u camera64.service -f"
