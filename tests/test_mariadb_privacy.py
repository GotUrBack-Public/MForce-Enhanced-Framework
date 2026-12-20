"""Privacy regression tests for opt-in, metadata-only MariaDB logging."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "src/core/mariadb.sh"


class DatabasePrivacyTests(unittest.TestCase):
    def run_shell(self, code, **env):
        return subprocess.run(
            ["bash", "-c", f'source "{SCRIPT}"; {code}'],
            capture_output=True, text=True, timeout=10,
            env={**os.environ, **env},
        )

    def test_database_is_off_by_default(self):
        with tempfile.TemporaryDirectory() as directory:
            result = self.run_shell(
                'mf_db_start; printf "READY=%s\\n" "${MF_DB_READY:-0}"',
                XDG_STATE_HOME=directory, MF_DB_ENABLE="0",
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("READY=0", result.stdout)
            self.assertFalse((Path(directory) / "mforce").exists())

    def test_disabled_overrides_opt_in(self):
        result = self.run_shell(
            'mf_db_start; printf "READY=%s\\n" "${MF_DB_READY:-0}"',
            MF_DB_ENABLE="1", MF_DB_DISABLE="1",
        )
        self.assertEqual(result.returncode, 0)
        self.assertIn("READY=0", result.stdout)

    def test_invalid_retention_rejected_before_disk_access(self):
        for retention in ("0", "366", "abc", "1;DROP", "-1"):
            with self.subTest(retention=retention):
                with tempfile.TemporaryDirectory() as directory:
                    result = self.run_shell(
                        "mf_db_start", MF_DB_ENABLE="1",
                        MF_DB_RETENTION_DAYS=retention,
                        XDG_STATE_HOME=directory,
                    )
                    self.assertEqual(result.returncode, 0)
                    self.assertIn("invalid MF_DB_RETENTION_DAYS", result.stderr)
                    self.assertFalse((Path(directory) / "mforce").exists())

    def test_record_never_reads_or_stores_raw_output(self):
        with tempfile.TemporaryDirectory() as directory:
            bin_dir = Path(directory) / "bin"
            bin_dir.mkdir()
            output = Path(directory) / "sql.txt"
            fake = bin_dir / "mariadb"
            fake.write_text('#!/bin/sh\ncat > "$MF_TEST_SQL"\n')
            fake.chmod(0o755)
            socket = Path(directory) / "mysql.sock"
            # Bash -S requires a real Unix-domain socket.
            import socket as sockets
            server = sockets.socket(sockets.AF_UNIX)
            try:
                server.bind(str(socket))
                result = self.run_shell(
                    'MF_DB_READY=1; mf_db_record tcp401 0 /path/to/private/output',
                    MF_DB_SOCKET=str(socket), MF_TEST_SQL=str(output),
                    PATH=str(bin_dir) + os.pathsep + os.environ["PATH"],
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                sql = output.read_text()
                self.assertIn("'tcp401',0,NULL", sql)
                self.assertNotIn("private", sql)
                self.assertNotIn("UNHEX", sql)
            finally:
                server.close()

    def capture_record(self, directory, code, **env):
        """Run mf_db_record with a fake mariadb that captures the SQL it receives."""
        import socket as sockets
        bin_dir = Path(directory) / "bin"
        bin_dir.mkdir(exist_ok=True)
        output = Path(directory) / "sql.txt"
        fake = bin_dir / "mariadb"
        fake.write_text('#!/bin/sh\ncat >> "$MF_TEST_SQL"\n')
        fake.chmod(0o755)
        path = str(Path(directory) / "mysql.sock")
        sock = sockets.socket(sockets.AF_UNIX)
        try:
            sock.bind(path)
            result = self.run_shell(
                code, MF_DB_SOCKET=path, MF_TEST_SQL=str(output),
                PATH=str(bin_dir) + os.pathsep + os.environ["PATH"], **env,
            )
        finally:
            sock.close()
        return result, (output.read_text() if output.exists() else None)

    def test_record_quotes_validated_identifier_exactly(self):
        with tempfile.TemporaryDirectory() as directory:
            result, sql = self.capture_record(
                directory, 'MF_DB_READY=1; mf_db_record nmap 130')
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(
                sql,
                "INSERT INTO mforce_logs.module_runs (module_id,exit_code,output) "
                "VALUES ('nmap',130,NULL);\n",
            )

    def test_record_rejects_untrusted_identifiers(self):
        hostile = [
            "x'); DROP TABLE x; --",
            "x' OR '1'='1",
            "tcp401\\",
            "a b",
            "",
            "m" * 129,
        ]
        for module in hostile:
            with self.subTest(module=module):
                with tempfile.TemporaryDirectory() as directory:
                    result, sql = self.capture_record(
                        directory, 'MF_DB_READY=1; mf_db_record "$MF_TEST_MODULE" 0',
                        MF_TEST_MODULE=module)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertIsNone(sql, "SQL must not be sent for an invalid identifier")

    def test_record_rejects_invalid_status(self):
        for status in ("-1", "256", "1;DROP", "", "0x1"):
            with self.subTest(status=status):
                with tempfile.TemporaryDirectory() as directory:
                    result, sql = self.capture_record(
                        directory, 'MF_DB_READY=1; mf_db_record tcp401 "$MF_TEST_STATUS"',
                        MF_TEST_STATUS=status)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertIsNone(sql)

    def test_record_is_skipped_when_database_not_ready(self):
        with tempfile.TemporaryDirectory() as directory:
            result, sql = self.capture_record(directory, 'MF_DB_READY=0; mf_db_record tcp401 0')
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIsNone(sql)

    def test_startup_retention_uses_utc_time_basis(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            bin_dir = root / "bin"
            bin_dir.mkdir()
            log = root / "calls.txt"
            (bin_dir / "mariadbd").write_text(
                f'#!/bin/sh\nprintf "mariadbd %s\\n" "$*" >> "{log}"\nexec sleep 30\n')
            (bin_dir / "mariadb-install-db").write_text(
                '#!/bin/sh\nfor a; do case "$a" in --datadir=*) mkdir -p "${a#--datadir=}/mysql";; esac; done\n')
            (bin_dir / "mariadb").write_text(
                f'#!/bin/sh\nprintf "mariadb %s\\n" "$*" >> "{log}"\n'
                f'[ -t 0 ] || cat >> "{log}"\n')
            for name in ("mariadbd", "mariadb-install-db", "mariadb"):
                (bin_dir / name).chmod(0o755)
            result = self.run_shell(
                'MF_ROOT="' + str(ROOT) + '"; mf_db_start </dev/null; '
                'printf "READY=%s\\n" "${MF_DB_READY:-0}"; mf_db_stop',
                MF_DB_ENABLE="1", MF_DB_RETENTION_DAYS="30", XDG_STATE_HOME=str(root / "state"),
                PATH=str(bin_dir) + os.pathsep + os.environ["PATH"],
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("READY=1", result.stdout)
            calls = log.read_text()
            self.assertIn("--default-time-zone=+00:00", calls)
            self.assertIn("--skip-networking", calls)
            self.assertIn("SET time_zone = '+00:00'", calls)
            self.assertIn("started_at < UTC_TIMESTAMP() - INTERVAL 30 DAY", calls)
            self.assertNotIn("NOW()", calls)

    def test_manual_retention_uses_the_same_utc_basis(self):
        script = (ROOT / "scripts/mariadb-retention.sh").read_text()
        startup = SCRIPT.read_text()
        self.assertNotIn("NOW()", script)
        self.assertIn("UTC_TIMESTAMP() - INTERVAL $days DAY", script)
        self.assertIn("--init-command=\"$utc_init\"", script)
        self.assertIn("SET time_zone = '+00:00'", script)
        self.assertIn("SET time_zone = '+00:00'", startup)


if __name__ == "__main__":
    unittest.main()
