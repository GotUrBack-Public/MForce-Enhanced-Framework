"""External-tool adapters: command building, metadata and discovery."""
import unittest

from src.mforce.tools import AdapterError, all_adapters, discover, get


class AdapterTests(unittest.TestCase):
    def test_every_adapter_has_gate_compatible_manifest(self):
        for adapter in all_adapters():
            m = adapter.manifest
            for key in ("id", "name", "category", "permission", "risk",
                        "requires_authorization", "options", "external_tool"):
                self.assertIn(key, m)
            self.assertIn(m["permission"],
                          {"local", "passive-network", "authorized-network", "maintenance"})

    def test_nmap_builds_bounded_non_evasive_command(self):
        nmap = get("nmap")
        cmd = nmap.build_command({"TARGET": "203.0.113.10", "PORTS": "1-1000",
                                  "SERVICE_DETECTION": "true"})
        self.assertEqual(cmd[0], "nmap")
        self.assertIn("-sT", cmd)
        self.assertIn("203.0.113.10", cmd)
        self.assertIn("-sV", cmd)
        evasion = {"-f", "-D", "--data-length", "-T0", "-T1", "--badsum",
                   "-S", "--spoof-mac", "--source-port", "-g", "-sS"}
        self.assertFalse(set(cmd) & evasion, f"evasion flag present: {cmd}")

    def test_nmap_requires_target(self):
        with self.assertRaises(AdapterError):
            get("nmap").build_command({})

    def test_tcpdump_requires_interface_and_positive_count(self):
        with self.assertRaises(AdapterError):
            get("tcpdump").build_command({"INTERFACE": "eth0"})
        with self.assertRaises(AdapterError):
            get("tcpdump").build_command({"INTERFACE": "eth0", "COUNT": "0"})
        cmd = get("tcpdump").build_command({"INTERFACE": "eth0", "COUNT": "10"})
        self.assertEqual(cmd[0], "tcpdump")
        self.assertIn("-c", cmd)
        self.assertIn("10", cmd)
        self.assertIn("-p", cmd)  # non-promiscuous by default

    def test_john_builds_offline_command(self):
        cmd = get("john").build_command({"HASHFILE": "/tmp/h", "WORDLIST": "/tmp/w"})
        self.assertEqual(cmd[0], "john")
        self.assertIn("--wordlist=/tmp/w", cmd)
        self.assertIn("/tmp/h", cmd)

    def test_msfconsole_is_handoff_only(self):
        msf = get("msfconsole")
        self.assertTrue(msf.handoff)
        self.assertEqual(msf.build_command({}), ["msfconsole", "-q"])

    def test_no_phishing_or_credential_harvesting_adapter(self):
        ids = {a.id for a in all_adapters()}
        self.assertNotIn("evilginx", ids)
        self.assertNotIn("evilginx2", ids)

    def test_discover_returns_subset(self):
        found = {a.id for a in discover()}
        self.assertTrue(found.issubset({a.id for a in all_adapters()}))


if __name__ == "__main__":
    unittest.main()
