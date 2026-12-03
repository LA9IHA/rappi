# PiRouter

PiRouter er et terminalbasert, norskspråklig oppsett for Raspberry Pi OS med NetworkManager. Det setter opp **ett** IPv4-LAN om gangen. Det bruker systemets NetworkManager til aksesspunkt, DHCP, DNS og NAT, og en egen nftables-regel for å begrense videresending. Menyen bruker `dialog`, i samme type tekstgrensesnitt som mange Linux-installasjoner.

**Viktig:** Dette er ikke testet på en faktisk Raspberry Pi. Nettverksoppsett kan bryte SSH, og feilaktige eller andre brannmurregler kan påvirke isolasjon og tjenester. Test først på et eget nett uten sensitive data, med skjerm og tastatur tilgjengelig. Se [brukerveiledningen](BRUKERVEILEDNING.md) og [teknisk dokumentasjon](TEKNISK.md).

## Oppsett

| Valg | WAN | LAN |
|---|---|---|
| 1 | Ethernet | Wi-Fi-aksesspunkt |
| 2 | Wi-Fi | Ethernet |
| 3 | Ingen | Lukket Wi-Fi-aksesspunkt |
| 4 | Ingen | Lukket Ethernet |
| 5 og 6 | Innebygd Wi-Fi | USB-Wi-Fi-aksesspunkt |

Valg 5 og 6 er bevisst samme løsning etter avklaring. Brukeren velger faktisk enhet i menyen: navnene kan være `wlan0` og `wlan1` eller andre navn. WAN må være tilkoblet og ha den foretrukne IPv4-standardruten **før** oppsettet. Lukket Ethernet kan knyttes til en switch/hub for flere klienter. Aksesspunkt krever maskinvare, driver og landkode som støtter AP. Pi 3 kan ha mer begrenset støtte enn Pi 4/5.

Som standard foreslås `10.1.2.1/24`; den dekker ønsket om `10.1.2.*` når Wi-Fi/WAN bruker `192.*`. Hvis nettet overlapper en eksisterende rute, foreslås et annet privat nett. Ved endring av WAN-adresse senere må du selv kontrollere overlapp på nytt.

## Installer på Raspberry Pi

Kopier hele mappen til Pi-en, f.eks. med `scp`, og kjør deretter:

```bash
cd pirouter
sudo bash install.sh
sudo pirouter
```

Installeren bruker `apt` til å installere nødvendige pakker. Den krever en aktiv NetworkManager, men endrer ikke nettverksoppsettet før du bekrefter et valg i menyen. OS-et må ha aktive pakkebrønner for firmware, vanligvis `non-free-firmware`.

Terminalstatus: `sudo pirouter --status`. Displaymodellen er ukjent; fysisk displaystøtte er derfor ikke implementert.
