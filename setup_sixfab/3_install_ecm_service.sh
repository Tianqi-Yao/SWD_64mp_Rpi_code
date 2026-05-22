#!/bin/bash

echo "Creating ecm-connect.service..."
cat <<EOF | sudo tee /etc/systemd/system/ecm-connect.service > /dev/null
[Unit]
Description=Start ECM Cellular Connection via USB Modem
After=network.target
Wants=network.target

[Service]
Type=simple
User=pi
WorkingDirectory=/home/paalab/Desktop
ExecStart=/bin/bash run_code/setup_sixfab/2_open_once_ecm_bootstrap.sh
Restart=on-failure
RestartSec=5
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
EOF

echo "Reloading systemd daemon..."
sudo systemctl daemon-reexec
sudo systemctl daemon-reload

echo "Enabling ECM connection service..."
sudo systemctl enable ecm-connect.service

echo "Starting ECM connection service..."
sudo systemctl start ecm-connect.service

echo "Installation complete!"
echo "Check status with: sudo systemctl status ecm-connect.service"
read -p "Press Enter to close..."