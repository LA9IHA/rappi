#!/bin/bash
set -euo pipefail

if [[ ${EUID} -ne 0 ]]; then
    echo "Kjor installasjonen med sudo: sudo bash install.sh" >&2
    exit 1
fi

source_dir="$(cd -- "$(dirname -- "$0")" && pwd)"
if ! command -v apt-get >/dev/null; then
    echo "Denne installasjonen krever Raspberry Pi OS med apt." >&2
    exit 1
fi
if ! systemctl is-active --quiet NetworkManager; then
    echo "NetworkManager ma vaere aktiv for installasjon. Se dokumentasjonen." >&2
    exit 1
fi

export DEBIAN_FRONTEND=noninteractive
apt-get update
if apt-cache show firmware-mediatek >/dev/null 2>&1; then
    firmware_package=firmware-mediatek
else
    firmware_package=firmware-misc-nonfree
fi
apt-get install -y python3 dialog network-manager dnsmasq-base nftables iproute2 iw wpasupplicant "$firmware_package" tmux
install -m 0755 "$source_dir/pirouter.py" /usr/local/sbin/pirouter
install -m 0644 "$source_dir/pirouter-firewall.service" /etc/systemd/system/pirouter-firewall.service
systemctl daemon-reload
echo "Installert. Start med: sudo pirouter"
echo "Installasjonen endrer ikke nettverksoppsettet."
