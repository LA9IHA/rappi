#!/usr/bin/env python3
"""Terminalbasert oppsett for ett lokalt nett med NetworkManager."""

import configparser
import io
import ipaddress
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import uuid

ROOT = Path("/etc/pirouter")
STATE = ROOT / "state.json"
FIREWALL = ROOT / "firewall.nft"
DNS = Path("/etc/NetworkManager/dnsmasq-shared.d/pirouter.conf")
CONNECTIONS = Path("/etc/NetworkManager/system-connections")
NM_DROPIN = Path("/etc/systemd/system/NetworkManager.service.d/pirouter.conf")
DEVICE_RE = re.compile(r"^[A-Za-z0-9_.-]{1,15}$")
PRIVATE_NETWORKS = tuple(ipaddress.ip_network(net) for net in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))


class Cancelled(Exception):
    pass


def run(*args, check=True, input_text=None):
    result = subprocess.run(
        args, text=True, input=input_text, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, check=False,
    )
    if check and result.returncode:
        detail = result.stderr.strip() or result.stdout.strip()
        raise RuntimeError(f"{args[0]} feilet: {detail}")
    return result


def dialog(*args):
    result = run("dialog", "--stdout", "--backtitle", "PiRouter", *args, check=False)
    if result.returncode in (1, 255):
        raise Cancelled()
    if result.returncode:
        raise RuntimeError(f"dialog feilet: {result.stderr.strip()}")
    return result.stdout.rstrip("\n")


def message(text):
    dialog("--msgbox", text, "18", "78")


def menu(text, choices):
    args = []
    for key, label in choices:
        args.extend((key, label))
    return dialog("--menu", text, "21", "78", "12", *args)


def question(text, default=""):
    return dialog("--inputbox", text, "12", "78", default).strip()


def confirm(text):
    try:
        dialog("--defaultno", "--yesno", text, "17", "78")
        return True
    except Cancelled:
        return False


def write_atomic(path, text, mode=0o600):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=".pirouter-", dir=str(path.parent))
    try:
        os.fchmod(fd, mode)
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def load_state():
    if not STATE.exists():
        return None
    return json.loads(STATE.read_text(encoding="utf-8"))


def valid_device(name):
    if not DEVICE_RE.fullmatch(name) or not Path("/sys/class/net", name).exists():
        raise ValueError(f"Ugyldig eller ukjent nettverksgrensesnitt: {name}")
    return name


def device_info(name, field):
    return run("nmcli", "-g", field, "device", "show", name).stdout.strip()


def select_device(title, kind):
    result = run("nmcli", "-t", "--escape", "no", "-f", "DEVICE,TYPE,STATE", "device", "status")
    choices = []
    for line in result.stdout.splitlines():
        parts = line.split(":", 2)
        if len(parts) == 3 and parts[1] == kind and DEVICE_RE.fullmatch(parts[0]):
            choices.append((parts[0], parts[2]))
    if not choices:
        raise ValueError(f"Fant ingen NetworkManager-enheter av typen {kind}.")
    return valid_device(menu(title, choices))


def networks_on_other_interfaces(lan):
    routes = json.loads(run("ip", "-j", "-4", "route", "show", "table", "all").stdout)
    result = []
    for route in routes:
        dst = route.get("dst", "default")
        if dst == "default" or route.get("dev") == lan:
            continue
        try:
            result.append(ipaddress.ip_network(dst, strict=False))
        except ValueError:
            continue
    return result


def validate_address(value, existing):
    try:
        addr = ipaddress.ip_interface(value)
    except ValueError as exc:
        raise ValueError("Skriv en IPv4-adresse med prefiks, f.eks. 10.1.2.1/24.") from exc
    if addr.version != 4 or addr.network.prefixlen != 24 or not any(addr.network.subnet_of(net) for net in PRIVATE_NETWORKS):
        raise ValueError("LAN-adressen ma vaere en privat IPv4-adresse med /24.")
    if addr.ip in (addr.network.network_address, addr.network.broadcast_address):
        raise ValueError("LAN-adressen kan ikke vaere nettverks- eller kringkastingsadressen.")
    if any(addr.network.overlaps(net) for net in existing):
        raise ValueError("LAN-nettet overlapper en eksisterende rute pa et annet grensesnitt.")
    return str(addr)


def check_wan(wan):
    if not device_info(wan, "GENERAL.STATE").startswith("100 "):
        raise ValueError(f"{wan} er ikke tilkoblet. Koble til WAN forst med nmtui.")
    routes = json.loads(run("ip", "-j", "-4", "route", "show", "default").stdout)
    routes = sorted(routes, key=lambda route: route.get("metric", 0))
    if not routes or routes[0].get("dev") != wan:
        raise ValueError(
            f"{wan} er ikke foretrukket standardrute for IPv4. "
            "Koble til eller juster rutemetrikk med nmtui for du fortsetter."
        )


def check_ap(device):
    if device_info(device, "WIFI-PROPERTIES.AP").lower() not in ("yes", "ja"):
        raise ValueError(f"{device} rapporterer ikke stotte for aksesspunkt i NetworkManager.")


def build_profile(config, profile_id):
    parser = configparser.ConfigParser(interpolation=None)
    parser["connection"] = {
        "id": "pirouter-" + profile_id,
        "uuid": profile_id,
        "type": "wifi" if config["wifi"] else "ethernet",
        "interface-name": config["lan"],
        "autoconnect": "true",
        "autoconnect-priority": "999",
    }
    if config["wifi"]:
        parser["wifi"] = {"mode": "ap", "ssid": keyfile_string(config["ssid"])}
        parser["wifi-security"] = {"key-mgmt": "wpa-psk", "proto": "rsn;", "psk": keyfile_string(config["password"])}
    else:
        parser["ethernet"] = {}
    parser["ipv4"] = {"method": "shared", "address1": config["address"]}
    if config["dhcp_start"]:
        parser["ipv4"]["shared-dhcp-range"] = f'{config["dhcp_start"]},{config["dhcp_end"]}'
        parser["ipv4"]["shared-dhcp-lease-time"] = str(config["lease"])
    parser["ipv6"] = {"method": "disabled"}
    output = io.StringIO()
    parser.write(output, space_around_delimiters=False)
    return output.getvalue()


def keyfile_string(value):
    value = value.replace("\\", "\\\\")
    leading = len(value) - len(value.lstrip(" "))
    trailing = len(value) - len(value.rstrip(" "))
    if not value.strip(" "):
        return r"\s" * len(value)
    return r"\s" * leading + value[leading:len(value) - trailing if trailing else None] + r"\s" * trailing


def build_firewall(config):
    lan, wan = config["lan"], config["wan"]
    lines = [
        "add table inet pirouter",
        "flush table inet pirouter",
        "add chain inet pirouter forward { type filter hook forward priority -10; policy accept; }",
    ]
    if wan:
        lines.append(f'add rule inet pirouter forward iifname "{lan}" oifname "{wan}" meta nfproto ipv4 accept')
    lines.append(f'add rule inet pirouter forward iifname "{lan}" drop')
    if wan:
        lines.append(f'add rule inet pirouter forward iifname "{wan}" oifname "{lan}" meta nfproto ipv4 ct state established,related accept')
    lines.append(f'add rule inet pirouter forward oifname "{lan}" drop')
    if config["restrict"]:
        lines.extend([
            "add chain inet pirouter input { type filter hook input priority -10; policy accept; }",
            f'add rule inet pirouter input iifname "{lan}" ct state established,related accept',
            f'add rule inet pirouter input iifname "{lan}" udp dport {{ 53, 67 }} accept',
            f'add rule inet pirouter input iifname "{lan}" tcp dport 53 accept',
        ])
        for protocol, port in config["ports"]:
            lines.append(f'add rule inet pirouter input iifname "{lan}" {protocol} dport {port} accept')
        lines.append(f'add rule inet pirouter input iifname "{lan}" drop')
    return "\n".join(lines) + "\n"


def build_dns(config):
    if not config["wan"]:
        return "no-resolv\n"
    if config["dns"]:
        return "no-resolv\n" + "".join(f"server={address}\n" for address in config["dns"])
    return "# NetworkManager velger oppstroms DNS.\n"


def parse_ports(value):
    result = []
    for entry in value.split(","):
        entry = entry.strip()
        if not entry:
            continue
        match = re.fullmatch(r"(tcp|udp)/([0-9]{1,5})", entry)
        if not match or not 1 <= int(match.group(2)) <= 65535:
            raise ValueError(f"Ugyldig port: {entry}. Bruk f.eks. tcp/22,udp/123.")
        result.append((match.group(1), int(match.group(2))))
    return result


def collect(mode):
    wifi = mode in ("1", "3", "5", "6")
    lan = select_device("Velg LAN-grensesnitt" + (" (aksesspunkt)" if wifi else ""), "wifi" if wifi else "ethernet")
    wan = ""
    if mode in ("1", "2", "5", "6"):
        wan = select_device("Velg allerede tilkoblet WAN", "ethernet" if mode == "1" else "wifi")
        if wan == lan:
            raise ValueError("WAN og LAN ma bruke forskjellige grensesnitt.")
        check_wan(wan)
    if wifi:
        check_ap(lan)
        ssid = question("SSID for det nye lokale tradlose nettet:", "PiRouter")
        password = dialog("--insecure", "--passwordbox", "WPA2-passord (8-63 ASCII-tegn):", "10", "78")
        if not 1 <= len(ssid.encode("utf-8")) <= 32 or any(ord(c) < 32 or ord(c) == 127 or c == ";" for c in ssid):
            raise ValueError("SSID ma ha 1-32 byte og kan ikke inneholde kontrolltegn eller semikolon.")
        if not 8 <= len(password) <= 63 or any(ord(c) < 32 or ord(c) > 126 for c in password):
            raise ValueError("Passordet ma ha 8-63 utskrivbare ASCII-tegn.")
    else:
        ssid, password = "", ""
    networks = networks_on_other_interfaces(lan)
    default = next(
        (f"{prefix}.1/24" for prefix in ("10.1.2", "10.77.0", "172.20.77", "192.168.77")
         if not any(ipaddress.ip_network(f"{prefix}.0/24").overlaps(net) for net in networks)),
        "",
    )
    address = validate_address(question("LAN-adresse med /24:", default), networks)
    dns_text = question("DNS-servere for LAN, kommaseparert. Tomt = automatisk. Lukket nett bruker ingen ekstern DNS:", "")
    dns = []
    if dns_text:
        if not wan:
            raise ValueError("Lukket nett kan ikke bruke eksterne DNS-servere.")
        for part in dns_text.split(","):
            dns.append(str(ipaddress.IPv4Address(part.strip())))
    restrict = confirm("Begrens tilgang fra LAN til tjenester pa Raspberry Pi? DHCP og DNS tillates alltid.")
    ports = parse_ports(question("Tillatte porter, f.eks. tcp/22,tcp/80. Tomt = ingen ekstra:", "tcp/22")) if restrict else []
    dhcp_start = dhcp_end = ""
    lease = 0
    if confirm("Vil du angi eget DHCP-omrade? Krever NetworkManager med shared-dhcp-range."):
        network = ipaddress.ip_interface(address).network
        dhcp_start = str(ipaddress.IPv4Address(question("Forste DHCP-adresse:", str(network.network_address + 100))))
        dhcp_end = str(ipaddress.IPv4Address(question("Siste DHCP-adresse:", str(network.network_address + 200))))
        first, last = ipaddress.IPv4Address(dhcp_start), ipaddress.IPv4Address(dhcp_end)
        gateway = ipaddress.ip_interface(address).ip
        if first not in network or last not in network or not network.network_address < first <= last < network.broadcast_address or first <= gateway <= last:
            raise ValueError("DHCP-omradet ma ligge i LAN-nettet og ikke inkludere ruteradressen.")
        lease = int(question("Leietid i sekunder (minst 120):", "3600"))
        if not (120 <= lease <= 31536000 or lease == 2147483647):
            raise ValueError("Ugyldig DHCP-leietid.")
    return dict(mode=mode, lan=lan, wan=wan, wifi=wifi, ssid=ssid, password=password,
                address=address, dns=dns, restrict=restrict, ports=ports,
                dhcp_start=dhcp_start, dhcp_end=dhcp_end, lease=lease)


def read_optional(path):
    return path.read_text(encoding="utf-8") if path.exists() else None


def check_conflicts(old_state):
    if not old_state and (DNS.exists() or NM_DROPIN.exists() or FIREWALL.exists()):
        raise RuntimeError("Fant eksisterende PiRouter-filer uten tilstandsfil. Undersok disse manuelt for du fortsetter.")
    if DNS.parent.exists():
        others = [path for path in DNS.parent.iterdir() if path.is_file() and path != DNS and not path.name.startswith(".")]
        if others:
            raise RuntimeError("Andre dnsmasq-shared.d-filer kan endre DNS eller DHCP. Undersok dem for du fortsetter.")
    active = run("nmcli", "-g", "UUID", "connection", "show", "--active").stdout.splitlines()
    for profile in active:
        if old_state and profile == old_state["profile_id"]:
            continue
        method = run("nmcli", "-g", "ipv4.method", "connection", "show", "uuid", profile).stdout.strip()
        if method == "shared":
            raise RuntimeError("En annen delt NetworkManager-forbindelse er aktiv. Stopp den for du fortsetter.")


def restore_file(path, content):
    if content is None:
        path.unlink(missing_ok=True)
    else:
        write_atomic(path, content)


def apply(config):
    old_state = load_state()
    check_conflicts(old_state)
    profile_id = str(uuid.uuid4())
    old_active = device_info(config["lan"], "GENERAL.CON-UUID")
    old_fw, old_dns = read_optional(FIREWALL), read_optional(DNS)
    old_dropin = read_optional(NM_DROPIN)
    new_fw = build_firewall(config)
    new_dns = build_dns(config)
    new_profile = build_profile(config, profile_id)
    profile_path = CONNECTIONS / f"pirouter-{profile_id}.nmconnection"
    run("nft", "-c", "-f", "-", input_text=new_fw)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8") as temp:
        temp.write(new_dns)
        temp.flush()
        run("dnsmasq", "--test", "--conf-file=" + temp.name)
    loaded = False
    changed_firewall = False
    old_profile_stopped = False
    try:
        write_atomic(profile_path, new_profile)
        run("nmcli", "connection", "load", str(profile_path))
        loaded = True
        if config["dhcp_start"]:
            actual = run("nmcli", "-g", "ipv4.shared-dhcp-range", "connection", "show", profile_id).stdout.strip()
            expected = f'{config["dhcp_start"]},{config["dhcp_end"]}'
            if actual.replace(" ", "") != expected:
                raise RuntimeError("NetworkManager stotter ikke valgt DHCP-omrade. Bruk standardomradet.")
        if old_state and device_info(old_state["lan"], "GENERAL.CON-UUID") == old_state["profile_id"]:
            run("nmcli", "connection", "down", "uuid", old_state["profile_id"])
            old_profile_stopped = True
        write_atomic(DNS, new_dns)
        run("nft", "-f", "-", input_text=new_fw)
        changed_firewall = True
        write_atomic(FIREWALL, new_fw)
        write_atomic(NM_DROPIN, "[Unit]\nRequires=pirouter-firewall.service\nAfter=pirouter-firewall.service\n", 0o644)
        run("systemctl", "daemon-reload")
        run("systemctl", "enable", "pirouter-firewall.service")
        run("nmcli", "--wait", "45", "connection", "up", "uuid", profile_id, "ifname", config["lan"])
        public = {key: value for key, value in config.items() if key != "password"}
        public["profile_id"] = profile_id
        write_atomic(STATE, json.dumps(public, indent=2, ensure_ascii=False) + "\n")
    except (OSError, RuntimeError, ValueError):
        errors = []
        restore_file(DNS, old_dns)
        restore_file(FIREWALL, old_fw)
        restore_file(NM_DROPIN, old_dropin)
        result = run("systemctl", "daemon-reload", check=False)
        if result.returncode:
            errors.append("Kunne ikke laste systemd-konfigurasjon: " + result.stderr.strip())
        if old_fw is None:
            result = run("systemctl", "disable", "pirouter-firewall.service", check=False)
            if result.returncode:
                errors.append("Kunne ikke deaktivere brannmurtjeneste: " + result.stderr.strip())
        if changed_firewall:
            if old_fw is not None:
                result = run("nft", "-f", "-", input_text=old_fw, check=False)
            else:
                result = run("nft", "delete", "table", "inet", "pirouter", check=False)
            if result.returncode:
                errors.append("Kunne ikke gjenopprette brannmur: " + result.stderr.strip())
        if loaded:
            result = run("nmcli", "connection", "delete", "uuid", profile_id, check=False)
            if result.returncode:
                errors.append("Kunne ikke slette ny profil: " + result.stderr.strip())
        else:
            profile_path.unlink(missing_ok=True)
        if old_active and old_active != "--":
            result = run("nmcli", "--wait", "30", "connection", "up", "uuid", old_active, "ifname", config["lan"], check=False)
            if result.returncode:
                errors.append("Kunne ikke gjenopprette gammel forbindelse: " + result.stderr.strip())
        if old_profile_stopped and old_state["profile_id"] != old_active:
            result = run("nmcli", "--wait", "30", "connection", "up", "uuid", old_state["profile_id"], "ifname", old_state["lan"], check=False)
            if result.returncode:
                errors.append("Kunne ikke gjenopprette forrige PiRouter-profil: " + result.stderr.strip())
        if errors:
            print("\n".join(errors), file=sys.stderr)
        raise
    if old_state and old_state.get("profile_id") != profile_id:
        result = run("nmcli", "connection", "delete", "uuid", old_state["profile_id"], check=False)
        if result.returncode:
            raise RuntimeError("Nytt oppsett er aktivt, men gammel PiRouter-profil kunne ikke slettes: " + result.stderr.strip())


def show_status():
    state = load_state()
    if not state:
        return "PiRouter er ikke konfigurert."
    lines = []
    for device, role in ((state["wan"], "WAN"), (state["lan"], "LAN")):
        if not device:
            continue
        result = run("ip", "-j", "-4", "addr", "show", "dev", device, check=False)
        if result.returncode:
            lines.append(f"{device}: {role} (grensesnitt mangler)")
            continue
        info = json.loads(result.stdout)
        addresses = [a["local"] for item in info for a in item.get("addr_info", []) if a.get("family") == "inet"]
        lines.append(f'{device}: {role} ({", ".join(addresses) or "ingen IPv4"})' + (" DHCP" if role == "LAN" else ""))
    lines.append("Modus: " + ("lukket LAN" if not state["wan"] else "ruter"))
    return "\n".join(lines)


def main():
    if os.geteuid() != 0:
        print("Kjor med sudo pirouter.", file=sys.stderr)
        return 1
    if len(sys.argv) == 2 and sys.argv[1] == "--status":
        print(show_status())
        return 0
    if len(sys.argv) != 1:
        print("Bruk: sudo pirouter [--status]", file=sys.stderr)
        return 2
    while True:
        try:
            selection = menu("Velg oppsett. WAN ma vaere tilkoblet pa forhand.", [
                ("1", "eth0/WAN til Wi-Fi/LAN"),
                ("2", "Wi-Fi/WAN til eth0/LAN"),
                ("3", "Lukket Wi-Fi/LAN"),
                ("4", "Lukket eth0/LAN"),
                ("5", "Innebygd Wi-Fi/WAN til USB Wi-Fi/LAN"),
                ("6", "Wi-Fi/WAN til USB Wi-Fi/LAN (samme som 5)"),
                ("s", "Vis status"),
                ("q", "Avslutt"),
            ])
            if selection == "q":
                break
            if selection == "s":
                message(show_status())
                continue
            config = collect(selection)
            summary = (
                f'LAN: {config["lan"]} {config["address"]}\n'
                f'WAN: {config["wan"] or "ingen (lukket nett)"}\n'
                f'SSID: {config["ssid"] or "ikke aktuelt"}\n\n'
                "Dette endrer LAN-grensesnittet, og kan bryte SSH. Ha skjerm/tastatur "
                "tilgjengelig. Eksisterende brannmurregler og andre delte nett kan pavirkes. Fortsett?"
            )
            if confirm(summary):
                apply(config)
                message("Oppsettet er aktivert.\n\n" + show_status())
        except Cancelled:
            continue
        except (ValueError, RuntimeError, OSError, json.JSONDecodeError) as exc:
            try:
                message("Feil: " + str(exc))
            except Cancelled:
                pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
