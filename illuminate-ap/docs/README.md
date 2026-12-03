# Illuminate AP Package

## Purpose
Creates a standalone Raspberry Pi Wi-Fi network named Illuminate with DHCP, DNS, captive portal and Apache VirtualHost.

## Commands

sudo ./makeserver.sh start
sudo ./makeserver.sh status
sudo ./makeserver.sh stop

## Notes
- Does not modify /opt/illuminate
- Uses Apache
- Creates VirtualHost illuminate
- Landing page provides links to documentation and application
