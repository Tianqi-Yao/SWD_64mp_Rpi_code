#!/bin/bash

DEVICE="/dev/ttyUSB2"

echo "Sending AT#ECM=1,0 to $DEVICE..."

# Send AT command to start ECM mode
echo -e "AT#ECM=1,0\r" > $DEVICE
sleep 2

# Wait for modem to initialize
echo "Waiting for ECM interface to settle..."
sleep 10

# Bring up interface
echo "Bringing up wwan0..."
sudo ip link set wwan0 up

# Request DHCP address
echo "Requesting IP address..."
sudo dhclient -v wwan0

# Set default route
echo "Setting default route..."
sudo ip route del default 2>/dev/null
sudo ip route add default dev wwan0

# Set DNS
echo "Setting DNS to 8.8.8.8..."
echo "nameserver 8.8.8.8" | sudo tee /etc/resolv.conf

# Show status
echo "wwan0 status:"
ip addr show wwan0

# Ping test
echo "Testing connectivity..."
ping -I wwan0 -c 3 8.8.8.8

# Ping test
echo "Testing connectivity google..."
ping -I wwan0 -c 3 google.com

echo "ECM startup completed."
read -p "Press Enter to close..."
