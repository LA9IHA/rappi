#!/bin/bash
set -e
SSID="Illuminate"
PASS="Illuminate123"
IP="10.42.0.1"

start_server() {
apt-get update
apt-get install -y hostapd dnsmasq avahi-daemon apache2
systemctl stop hostapd 2>/dev/null || true
systemctl stop dnsmasq 2>/dev/null || true

cat > /etc/dhcpcd.conf <<EOC
interface wlan0
static ip_address=${IP}/24
nohook wpa_supplicant
EOC

cp install/hostapd.conf /etc/hostapd/hostapd.conf
cp install/dnsmasq.conf /etc/dnsmasq.conf
cp install/apache-illuminate.conf /etc/apache2/sites-available/illuminate.conf
mkdir -p /srv/illuminate-demo
cp install/captive-portal.html /srv/illuminate-demo/index.html

a2ensite illuminate.conf
systemctl reload apache2
systemctl enable hostapd dnsmasq avahi-daemon
systemctl restart dnsmasq
systemctl restart hostapd
}

stop_server(){
systemctl stop hostapd
systemctl stop dnsmasq
}

status_server(){
 echo "SSID: $SSID"
 systemctl is-active apache2 || true
 systemctl is-active hostapd || true
 systemctl is-active dnsmasq || true
}

case "$1" in
 start) start_server ;;
 stop) stop_server ;;
 status) status_server ;;
 *) echo "Usage: $0 {start|stop|status}" ;;
esac
