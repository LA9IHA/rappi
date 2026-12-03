# Brukerveiledning

## Før du begynner

Bruk oppdatert Raspberry Pi OS med aktiv NetworkManager, og koble til skjerm/tastatur før første forsøk. På Pi 3/4/5 avhenger AP av Wi-Fi-maskinvare og driver. USB-dongelen MT7612U er tiltenkt aksesspunkt i valg 5 og 6, men maskinvare, firmware og landkode må verifiseres på den aktuelle Pi-en. Angi Wi-Fi-landkode i `sudo raspi-config`. For valg 5/6 trenger du to fysiske Wi-Fi-enheter.

Kopier hele prosjektmappen til Pi-en, start installasjonen med `sudo bash install.sh`, og kjør `sudo pirouter`. Installering krever internettilgang. Siste Raspberry Pi OS for maskinvaren er utgangspunktet; eldre NetworkManager-versjoner kan mangle valgfri innstilling for DHCP-område.

Menyen bruker piltaster, Tab, Enter og Esc. Avbryt før bekreftelsen for å la oppsettet være uendret. Ved oppsett over SSH anbefales `sudo tmux`, deretter `pirouter`, slik at prosessen fortsetter hvis forbindelsen faller. Dette erstatter ikke lokal tilgang eller sikkerhetskopi. Sikkerhetskopier eksisterende nettverks- og brannmuroppsett først.

## WAN og LAN

1. For valg 1, 2, 5 og 6: koble WAN til eksisterende nett først med skrivebordets nettverksmeny eller `sudo nmtui`. Kontroller at den valgte forbindelsen faktisk er IPv4-standardrute: `ip -4 route show default`.
2. Kjør `sudo pirouter` og velg modus. Velg deretter riktig nettverksenhet for hver rolle. Valg 1: Ethernet/WAN og Wi-Fi/LAN; valg 2 er motsatt. Valg 3 og 4 har ikke WAN. Valg 5 og 6 bruker vanligvis innebygd Wi-Fi som WAN og USB-dongelen som LAN.
3. Ved Wi-Fi/LAN angis SSID og et WPA2-passord med 8–63 utskrivbare ASCII-tegn. Sett et sterkt passord. Passordet lagres i NetworkManagers root-beskyttede tilkoblingsfil.
4. Velg LAN-adresse, vanligvis `10.1.2.1/24`. Den må være i RFC 1918 og må ikke overlappe en rute på et annet grensesnitt. Standardforslaget forsøker å unngå overlapp. Koble aldri LAN-porten til et eksisterende nett som allerede har DHCP-server.
5. Du kan velge egne IPv4-DNS-servere, avgrense tilgang fra LAN til tjenester på Pi-en, og eventuelt definere DHCP-område og leietid. DHCP og DNS tillates alltid når tilgangsbegrensning er på. Angi ekstra porter som `tcp/22,tcp/80,udp/123`. Velg standard DHCP-område hvis NetworkManager ikke støtter egendefinert område. Lukket nett bruker ikke ekstern DNS.
6. Les advarselen og bekreft. Eksisterende profil på LAN-grensesnittet kan bli frakoblet. Koble klientene til SSID-en eller en Ethernet-switch, og be dem hente IP automatisk. Klienter i samme LAN kommuniserer vanligvis direkte via aksesspunkt eller switch; de rutes ikke via WAN.

Hvis klientene ikke når internett, sjekk at WAN er riktig standardrute, at LAN og WAN ikke overlapper, og at andre brannmurer tillater trafikken. Koble klienten til på nytt etter endring av IP/DHCP. Oppsettet tilbyr ikke IPv6-ruting fra LAN.

## Status og feilsøking

```bash
sudo pirouter --status
nmcli device status
ip -4 route
sudo nft list table inet pirouter
sudo journalctl -u NetworkManager -u pirouter-firewall.service -b --no-pager
```

Status viser konfigurert rolle og aktuell IPv4-adresse; `DHCP` er forventet oppsett, ikke en kontroll av at en klient faktisk har fått adresse. Display er ikke støttet uten modellspesifikk driver. Se [teknisk dokumentasjon](TEKNISK.md) for feilhåndtering og begrensninger.

## Sikkerhet

Valg 3/4 hindrer IP-videresending mellom valgt LAN og andre grensesnitt i PiRouter-regelen og slår av DNS-videresending i den administrerte dnsmasq-konfigurasjonen. Dette er ikke en garanti for fysisk isolasjon: klienter med flere nettverkskort, andre aksesspunkter, egne tjenester/proxyer på Pi-en, annen DNS-konfigurasjon eller senere endringer i brannmuren kan gi andre veier ut. Test isolasjonen fra en klient, også etter omstart. Klientene kan normalt kommunisere med hverandre, og egne brannmurer på klientene kan blokkere dette.

Eksisterende tjenester på Pi-en er som standard tilgjengelige etter deres egne lytte- og brannmurinnstillinger. Når tilgangsbegrensning velges, må du eksplisitt åpne de nødvendige tjenesteportene fra LAN, inkludert SSH hvis du trenger det. Regelen påvirker ikke tilgang til Pi-en fra WAN; systemets øvrige brannmur må beskytte denne siden.
