import importlib.util
import ipaddress
from pathlib import Path
import unittest
from unittest.mock import patch
from types import SimpleNamespace

spec = importlib.util.spec_from_file_location("pirouter", Path(__file__).with_name("pirouter.py"))
pirouter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pirouter)


def config(**overrides):
    value = dict(mode="5", lan="wlan1", wan="wlan0", wifi=True, ssid="Test",
                 password="12345678", address="10.1.2.1/24", dns=[],
                 restrict=False, ports=[], dhcp_start="", dhcp_end="", lease=0)
    value.update(overrides)
    return value


class ConfigurationTests(unittest.TestCase):
    def test_rfc1918_and_overlap(self):
        self.assertEqual(pirouter.validate_address("10.1.2.1/24", []), "10.1.2.1/24")
        for value in ("127.0.0.1/24", "169.254.1.1/24", "10.1.2.0/24", "10.1.2.1/16"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                pirouter.validate_address(value, [])
        with self.assertRaises(ValueError):
            pirouter.validate_address("10.1.2.1/24", [ipaddress.ip_network("10.1.0.0/16")])

    def test_closed_and_routed_firewall(self):
        closed = pirouter.build_firewall(config(wan="", restrict=True, ports=[("tcp", 22)]))
        routed = pirouter.build_firewall(config())
        self.assertNotIn("ct state established,related accept", closed.split("add chain inet pirouter input")[0])
        self.assertIn('iifname "wlan1" drop', closed)
        self.assertIn("tcp dport 22 accept", closed)
        self.assertIn('iifname "wlan1" oifname "wlan0" meta nfproto ipv4 accept', routed)
        self.assertIn('iifname "wlan0" oifname "wlan1" meta nfproto ipv4 ct state established,related accept', routed)
        self.assertIn('oifname "wlan1" drop', routed)
        self.assertNotIn("chain inet pirouter input", routed)

    def test_closed_dns_never_configures_upstream(self):
        self.assertEqual(pirouter.build_dns(config(wan="")), "no-resolv\n")
        self.assertEqual(pirouter.build_dns(config(dns=["1.1.1.1"])), "no-resolv\nserver=1.1.1.1\n")

    def test_keyfile_escapes_password_and_does_not_change_percent(self):
        profile = pirouter.build_profile(config(password=" test\\123% "), "abc")
        self.assertIn(r"psk=\stest\\123%\s", profile)
        self.assertIn("method=shared", profile)
        self.assertIn("method=disabled", profile)

    def test_parse_ports_rejects_bad_values(self):
        self.assertEqual(pirouter.parse_ports("tcp/22,udp/5353"), [("tcp", 22), ("udp", 5353)])
        for value in ("tcp/0", "tcp/65536", "icmp/1", "tcp/22;drop"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                pirouter.parse_ports(value)

    def test_previous_lan_is_stopped_before_replacing_firewall(self):
        previous = {"profile_id": "old-uuid", "lan": "eth0"}
        calls = []

        def fake_run(*args, **kwargs):
            calls.append(args)
            return SimpleNamespace(returncode=0, stdout="", stderr="")

        def fake_info(device, field):
            return "old-uuid" if device == "eth0" else "--"

        with patch.object(pirouter, "load_state", return_value=previous), \
             patch.object(pirouter, "check_conflicts"), \
             patch.object(pirouter, "device_info", side_effect=fake_info), \
             patch.object(pirouter, "read_optional", return_value="old"), \
             patch.object(pirouter, "write_atomic"), \
             patch.object(pirouter, "run", side_effect=fake_run):
            pirouter.apply(config())
        stopped = calls.index(("nmcli", "connection", "down", "uuid", "old-uuid"))
        changed = calls.index(("nft", "-f", "-"))
        self.assertLess(stopped, changed)

    def test_failed_activation_restores_firewall_and_old_connection(self):
        previous = {"profile_id": "old-uuid", "lan": "eth0"}
        calls = []

        def fake_run(*args, **kwargs):
            calls.append((args, kwargs))
            if args[:5] == ("nmcli", "--wait", "45", "connection", "up"):
                raise RuntimeError("aktivering feilet")
            return SimpleNamespace(returncode=0, stdout="", stderr="")

        def fake_info(device, field):
            return "old-uuid" if device == "eth0" else "--"

        with patch.object(pirouter, "load_state", return_value=previous), \
             patch.object(pirouter, "check_conflicts"), \
             patch.object(pirouter, "device_info", side_effect=fake_info), \
             patch.object(pirouter, "read_optional", return_value="previous firewall"), \
             patch.object(pirouter, "write_atomic"), \
             patch.object(pirouter, "run", side_effect=fake_run):
            with self.assertRaisesRegex(RuntimeError, "aktivering feilet"):
                pirouter.apply(config())
        self.assertTrue(any(args == ("nft", "-f", "-") and kwargs.get("input_text") == "previous firewall"
                            for args, kwargs in calls))
        self.assertTrue(any(args == ("nmcli", "--wait", "30", "connection", "up", "uuid", "old-uuid", "ifname", "eth0")
                            for args, _ in calls))


if __name__ == "__main__":
    unittest.main()
