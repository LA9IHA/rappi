# rappi
An access point for small computers like Raspoberry Pi etc

Jeg har laget pakken for deg:

📦

Last ned pakken

Pakken inneholder:

- makeserver.sh
- install/hostapd.conf
- install/dnsmasq.conf
- install/apache-illuminate.conf
- install/captive-portal.html
- docs/README.md


## Viktig

Dette er en første prototype. Før du installerer på Raspberry Pi-en vil jeg anbefale noen forbedringer:

- Oppdage Wi‑Fi-interface automatisk (ikke anta wlan0)
- Full støtte for Raspberry Pi OS Bookworm
- Backup og rollback av eksisterende dnsmasq- og Apache-konfigurasjon
- Automatisk captive-portal-deteksjon for Windows, macOS, Android og iPhone
- SSL-støtte (https://illuminate)
- Konfigurerbart SSID og passord
- Statusvisning av tilkoblede klienter
- Loggfil (/var/log/illuminate-ap.log)
- Uninstall-script

For en Raspberry Pi 5 som skal brukes til å demonstrere Illuminate på messer, workshops eller hos kunder, ville jeg laget en mer robust v2-pakke med disse funksjonene før produksjonsbruk.

