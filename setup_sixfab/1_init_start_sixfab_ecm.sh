#!/bin/bash

# Start ECM cellular connection
echo "======Starting ECM cellular connection..."

# Ensure the interface is up
sudo ip link set wwan0 up

# Try to get IP address via DHCP
echo "======Requesting IP address via DHCP..."
sudo dhclient -v wwan0

# Set DNS server manually
echo "======Setting DNS..."
echo "======nameserver 8.8.8.8" | sudo tee /etc/resolv.conf

# Show current IP address
echo "======Current status of wwan0:"
ip addr show wwan0

# Test internet connectivity
echo "======Testing ping to Google DNS..."
ping -I wwan0 -c 3 8.8.8.8

echo "======Finished."
read -p "Press Enter to exit..."
