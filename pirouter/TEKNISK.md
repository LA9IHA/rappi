# Teknisk dokumentasjon

## Arkitektur og avgrensning

`pirouter.py` er et Python 3-program uten eksterne Python-pakker. `dialog` gir terminalgrensesnittet; `nmcli` og NetworkManager administrerer en navngitt, vedvarende LAN-profil. `ipv4.method=shared` starter NetworkManagers dnsmasq for DHCP/DNS, slår på videresending og legger normalt inn NAT mot aktuell standardrute. LAN-profilen har IPv6 deaktivert. Den faktiske WAN-profilen administreres separat av brukeren og endres ikke.

Programmet setter egne regler i nftables-tabellen `inet pirouter`. I en forward-kjede med prioritet -10 tillates IPv4-trafikk fra LAN til angitt WAN; øvrig videresending fra LAN og nye forbindelser til LAN blokkeres. IPv4-returtrafikk fra angitt WAN til LAN tillates for etablerte/relaterte forbindelser. I lukket modus blokkeres videresending både fra og til LAN. Dette erstatter ikke NetworkManagers NAT-regler eller annen vertsbrannmur. nftables-`accept` i én kjede overstyrer ikke nødvendigvis andre kjeder som avslår pakken. Annen brannmur, VPN, policy routing, DNS- eller DHCP-tjeneste kan kreve manuell tilpasning. DNS-spørringer videresendt av Pi-en selv er lokal utgående trafikk, ikke videresendt klienttrafikk, og kan følge en annen standardrute hvis WAN endres.

Valgfri input-kjede begrenser trafikk fra LAN til Pi-en til DHCP, DNS, etablerte forbindelser og angitte TCP/UDP-porter. Den endrer ikke trafikk inn fra WAN. Kjedens standardpolicy er accept slik at andre grensesnitt ikke påvirkes av denne tabellen.

DNS-innstillingene skrives til `/etc/NetworkManager/dnsmasq-shared.d/pirouter.conf`. Automatisk DNS bruker dnsmasqs normale resolver; egne servere bruker `no-resolv` og `server=`. Lukket modus setter `no-resolv` uten ekstern server. Andre filer i dnsmasq-shared.d og andre aktive delte NetworkManager-profiler fører til at programmet stopper, for å redusere konflikter. Fordi dette er en global NetworkManager-mappe må andre delte profiler ikke aktiveres parallelt etterpå. Isolasjonen kan likevel ikke garanteres mot applikasjonsproxyer eller andre lokale tjenester.

Standard DHCP-område velges av NetworkManager i LAN-nettet. Egendefinert område/leietid bruker NetworkManagers `ipv4.shared-dhcp-range` og `ipv4.shared-dhcp-lease-time`; disse må støttes av den installerte versjonen. Kontroll utføres før aktivering. Det kontrolleres mot nåværende IPv4-ruter, ikke fremtidige endringer eller nett på frakoblede grensesnitt. Vanlig kildebasert NAT brukes; WAN-maskiner kan ikke uten videre initiere tilkoblinger til LAN-maskiner. Dette er ruting, ikke en transparent nettverksbro.

## Filer og oppstart

* `/usr/local/sbin/pirouter`: programmet.
* `/etc/NetworkManager/system-connections/pirouter-<uuid>.nmconnection`: LAN-profil, root-lesbar, inneholder eventuelt WPA-passord.
* `/etc/pirouter/state.json`: sist bekreftet konfigurasjon uten WPA-passord.
* `/etc/pirouter/firewall.nft`: lagret nftables-regelsett.
* `/etc/NetworkManager/dnsmasq-shared.d/pirouter.conf`: dnsmasq-alternativer.
* `/etc/systemd/system/pirouter-firewall.service`: laster nftables-regelen før NetworkManager.
* `/etc/systemd/system/NetworkManager.service.d/pirouter.conf`: gjør brannmurtjenesten påkrevd før NetworkManager starter.

Avhengigheten gjør at NetworkManager kan nekte å starte hvis regelsettet eller nftables feiler. Dette er tilsiktet for å unngå at et delt LAN starter uten PiRouter-brannmur. Ha lokal tilgang for gjenoppretting. Manuell sletting av nftables-regler, `nft flush ruleset`, tredjeparts brannmur som laster regler senere, eller bruk av annet nettverksoppsett kan fjerne denne beskyttelsen. Kontroller aktiv tabell etter oppstart.

Ved ordinær feil under aktivering forsøker programmet å gjenopprette forrige DNS, brannmur og aktiv LAN-profil; eventuelle feil i gjenopprettingen skrives til terminalen. Et strømbrudd, en drept prosess eller en mistet SSH-økt kan avbryte oppsettet midt i en endring; det finnes ingen automatisk tidsstyrt rollback. Bruk lokal konsoll og sikkerhetskopi. Gamle, ikke-PiRouter-profiler slettes ikke, men kan bli deaktivert under aktivering.

## Manuell gjenoppretting

Med lokal konsoll, undersøk feilen først:

```bash
sudo systemctl status pirouter-firewall.service NetworkManager
sudo journalctl -u pirouter-firewall.service -u NetworkManager -b --no-pager
sudo nft list table inet pirouter
sudo nmcli connection show
```

For å gå tilbake til en eksisterende NetworkManager-profil, noter profilens UUID fra `nmcli connection show`, koble ned og slett kun den relevante `pirouter-...`-profilen, og aktiver den tidligere profilen med `sudo nmcli connection up uuid UUID`. Hvis brannmurtjenesten hindrer oppstart, kan administrator med lokal tilgang deaktivere PiRouter-avhengigheten og gjenopprette tidligere oppsett. Før dette gjøres må den delte profilen deaktiveres slik at den ikke starter uten brannmuren. Dette er en manuell operasjon; det finnes ingen automatisk avinstallerer.

## Kontroll på faktisk maskinvare

For hver modus må følgende prøves på en Pi før løsningen tas i bruk: oppstart og omstart, DHCP-leie og DNS fra klient, trafikk mellom to LAN-klienter, ruting/NAT mot riktig WAN, blokkering mot andre grensesnitt, og ingen ruting/DNS til internett i lukket modus. Kontroller også at nettverkstjenester på Pi-en er tilgjengelige bare der ønsket, og at WAN-bortfall ikke fører LAN over et annet grensesnitt. Wi-Fi-klienter og switcher kan ha egen klientisolasjon. Test USB-adapteren, dens firmware og landkode separat med `iw list` og `nmcli device show`. Det finnes ingen hardvareverifikasjon i dette prosjektet.

Referanser: [NetworkManager-innstillinger](https://networkmanager.pages.freedesktop.org/NetworkManager/NetworkManager/nm-settings-nmcli.html), [NetworkManager keyfile](https://networkmanager.pages.freedesktop.org/NetworkManager/NetworkManager/nm-settings-keyfile.html), [dnsmasq](https://thekelleys.org.uk/dnsmasq/docs/dnsmasq-man.html).
