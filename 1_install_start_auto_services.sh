#!/bin/bash

echo "Creating camera.service..."
cat <<EOF | sudo tee /etc/systemd/system/camera.service > /dev/null
[Unit]
Description=Run batch_focus_capture.py in background
After=network.target

[Service]
Type=simple
User=paalab
WorkingDirectory=/home/paalab/Desktop
ExecStart=/usr/bin/python3 run_code/run.py
Restart=always
RestartSec=5
Environment=QT_QPA_PLATFORM=xcb

[Install]
WantedBy=multi-user.target
EOF

echo "Reloading systemd daemon..."
sudo systemctl daemon-reload

echo "Enabling camera service..."
sudo systemctl enable camera.service

echo "Starting camera service..."
sudo systemctl start camera.service

echo "Installation complete! Use the following command to check status:"
echo "sudo systemctl status camera.service"
