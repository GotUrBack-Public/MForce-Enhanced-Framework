"""Tests for the guided, single-host Nmap adapter."""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class NmapAdapterTests(unittest.TestCase):
    def run_bash(self, code, *args, env=None):
        return subprocess.run(
            ["bash", "-c", code, "test", *args], cwd=ROOT, text=True,
            capture_output=True, timeout=8, env={**os.environ, **(env or {})},
        )

    def kind(self, target):
        result = self.run_bash('source src/tools/nmap.lib && mf_nmap_target_kind "$1"', target)
        return result.stdout.strip() if result.returncode == 0 else None

    def test_accepts_ip_and_hostname(self):
        result = self.run_bash(
            'source src/tools/nmap.lib && '
            'mf_nmap_validate_target "$1" && mf_nmap_validate_target "$2"',
            "192.0.2.10", "scan.example.org",
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_rejects_ranges_and_shell_syntax(self):
        for target in ("192.0.2.0/24", "example.org;id", "-oN/tmp/x", "bad host", "*.example.org"):
            with self.subTest(target=target):
                result = self.run_bash(
                    'source src/tools/nmap.lib && mf_nmap_validate_target "$1"', target,
                )
                self.assertNotEqual(result.returncode, 0)

    def test_profiles_are_fixed_and_bounded(self):
        result = self.run_bash(
            'source src/tools/nmap.lib && '
            'mf_nmap_profile discovery && printf "%s\\n" "${MF_NMAP_ARGS[*]}" && '
            'mf_nmap_profile quick && printf "%s\\n" "${MF_NMAP_ARGS[*]}" && '
            'mf_nmap_profile services && printf "%s\\n" "${MF_NMAP_ARGS[*]}"'
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("-sn -T3", result.stdout)
        self.assertIn("-sT -F -T3", result.stdout)
        self.assertIn("-sT -sV --top-ports 100", result.stdout)

    def test_nmap_is_registered_in_tool_catalog(self):
        import json
        catalog = json.loads((ROOT / "src/tools/catalog.json").read_text())
        self.assertEqual([item["id"] for item in catalog["tools"]], ["nmap"])
        self.assertEqual(catalog["tools"][0]["command"], "nmap")

    def test_unknown_profile_is_rejected(self):
        result = self.run_bash(
            'source src/tools/nmap.lib && mf_nmap_profile arbitrary'
        )
        self.assertNotEqual(result.returncode, 0)


    def test_target_kinds(self):
        for target, kind in (("192.0.2.10", "ipv4"), ("::1", "ipv6"), ("2001:db8::5", "ipv6"),
                             ("fe80::1%eth0", "ipv6"), ("scan.example.org", "hostname"),
                             ("localhost", "hostname"), ("1password.com", "hostname"),
                             ("example.org.", "hostname")):
            with self.subTest(target=target):
                self.assertEqual(self.kind(target), kind)

    def test_rejects_numeric_shorthand_pseudo_hostnames(self):
        # inet_aton() expands these to other addresses: 127.1 -> 127.0.0.1,
        # 2130706433 -> 127.0.0.1, 10 -> 0.0.0.10, 192.168.1 -> 192.168.0.1.
        for target in ("127.1", "2130706433", "10", "192.168.1", "0x7f.1", "0x7f000001",
                       "010.0.0.1", "127.0.0.1.", "host.123", "fe80::1%a b", "fe80::1%;id"):
            with self.subTest(target=target):
                self.assertIsNone(self.kind(target))

    def test_ipv6_profiles_add_family_flag(self):
        result = self.run_bash(
            'source src/tools/nmap.lib && '
            'mf_nmap_arguments discovery "::1" && printf "%s\\n" "${MF_NMAP_ARGS[*]}" && '
            'mf_nmap_arguments quick 192.0.2.1 && printf "%s\\n" "${MF_NMAP_ARGS[*]}" && '
            'mf_nmap_arguments services scan.example.org && printf "%s\\n" "${MF_NMAP_ARGS[*]}"'
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        lines = result.stdout.splitlines()
        self.assertEqual(lines[0], "-6 -sn -T3 --reason --host-timeout 2m ::1")
        self.assertEqual(lines[1], "-sT -F -T3 --reason --host-timeout 3m 192.0.2.1")
        self.assertNotIn("-6", lines[2])
        self.assertTrue(lines[2].endswith(" scan.example.org"))

    def test_run_passes_validated_argv_to_registered_nmap(self):
        with tempfile.TemporaryDirectory() as temp:
            bin_dir = Path(temp) / "bin"
            bin_dir.mkdir()
            log = Path(temp) / "argv.json"
            fake = bin_dir / "nmap"
            fake.write_text("#!/usr/bin/env python3\nimport json, sys\n"
                            f"open({str(log)!r}, 'w').write(json.dumps(sys.argv[1:]))\n")
            fake.chmod(0o755)
            env = {"PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}"}
            code = ('source src/core/runtime.sh && source src/core/tool_manager.lib && '
                    'source src/tools/nmap.lib && mf_tools_load && mf_nmap_run "$1" "$2"')
            result = self.run_bash(code, "quick", "::1", env=env)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(log.read_text()),
                             ["-6", "-sT", "-F", "-T3", "--reason", "--host-timeout", "3m", "::1"])
            log.unlink()
            result = self.run_bash(code, "quick", "127.1", env=env)
            self.assertEqual(result.returncode, 2)
            self.assertFalse(log.exists(), "rejected targets must never reach nmap")

if __name__ == "__main__":
    unittest.main(verbosity=2)
