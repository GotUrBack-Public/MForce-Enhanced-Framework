"""Smoke test the installers in temporary sandboxes; never touches the network."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def make_source(directory, installer):
    """A minimal extracted package or checkout whose launcher prints its root."""
    (directory / "packaging").mkdir(parents=True)
    (directory / "src" / "data").mkdir(parents=True)
    shutil.copy2(ROOT / installer, directory / installer)
    (directory / "src" / "data" / "funcs.json").write_text('{"functions": []}\n')
    script = directory / "xrm742.sh"
    script.write_text('#!/usr/bin/env bash\n'
                      'printf "offline-ok %s\\n" "$(cd "$(dirname "$0")" && pwd)"\n'
                      'printf "args=%s\\n" "$*"\n')
    script.chmod(0o755)
    return directory


def clean_env(home, **extra):
    env = {key: value for key, value in os.environ.items() if not key.startswith("MFORCE_")}
    env["HOME"] = str(home)
    env.update(extra)
    return env


class PackageInstallTests(unittest.TestCase):
    def run_installer(self, script, env, cwd=None, stdin=None):
        return subprocess.run(["bash", *([str(script)] if script else [])], env=env, cwd=cwd,
                              input=stdin, capture_output=True, text=True, timeout=20)

    def test_offline_install_creates_launcher_without_overwrite(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            package = make_source(root / "unpacked", "packaging/install-local.sh")
            destination = root / "installed"
            bin_dir = root / "bin"
            env = clean_env(root, MFORCE_INSTALL_DIR=str(destination), MFORCE_BIN_DIR=str(bin_dir))
            cmd = package / "packaging" / "install-local.sh"
            first = self.run_installer(cmd, env)
            self.assertEqual(first.returncode, 0, first.stderr)
            # The launcher must work without the install variables in its environment.
            launcher = subprocess.run([str(bin_dir / "mforce"), "one", "two"], env=clean_env(root),
                                      capture_output=True, text=True, timeout=8)
            self.assertEqual(launcher.returncode, 0, launcher.stderr)
            self.assertIn(f"offline-ok {destination}", launcher.stdout)
            self.assertIn("args=one two", launcher.stdout)
            second = self.run_installer(cmd, env)
            self.assertNotEqual(second.returncode, 0)
            self.assertTrue((destination / "xrm742.sh").exists())
            self.assertTrue((bin_dir / "mforce").exists())

    def test_launcher_paths_are_absolute_and_safely_quoted(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            package = make_source(root / "unpacked", "packaging/install-local.sh")
            marker = root / "pwned"
            relative = Path("odd dir") / f"mf $(touch {marker}) 'q' \"d\""
            env = clean_env(root, MFORCE_INSTALL_DIR=str(relative), MFORCE_BIN_DIR="bin")
            result = self.run_installer(package / "packaging" / "install-local.sh", env, cwd=root)
            self.assertEqual(result.returncode, 0, result.stderr)
            launcher = root / "bin" / "mforce"
            text = launcher.read_text()
            self.assertNotIn("MFORCE_INSTALL_DIR", text)
            self.assertIn(str(root), text.replace("\\", ""))
            run = subprocess.run([str(launcher)], env=clean_env(root), cwd="/",
                                 capture_output=True, text=True, timeout=8)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertIn(f"offline-ok {root / relative}", run.stdout)
            self.assertFalse(marker.exists(), "install path must not be evaluated")

    def test_force_replaces_only_the_launcher(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            package = make_source(root / "unpacked", "packaging/install-local.sh")
            bin_dir = root / "bin"
            bin_dir.mkdir()
            (bin_dir / "mforce").write_text("#!/bin/sh\necho old\n")
            env = clean_env(root, MFORCE_INSTALL_DIR=str(root / "installed"), MFORCE_BIN_DIR=str(bin_dir))
            refused = self.run_installer(package / "packaging" / "install-local.sh", env)
            self.assertNotEqual(refused.returncode, 0)
            self.assertIn("MFORCE_FORCE=1", refused.stderr)
            self.assertFalse((root / "installed").exists())
            forced = self.run_installer(package / "packaging" / "install-local.sh", {**env, "MFORCE_FORCE": "1"})
            self.assertEqual(forced.returncode, 0, forced.stderr)
            self.assertIn("exec bash", (bin_dir / "mforce").read_text())

    def fake_git(self, root):
        bin_dir = root / "fakebin"
        bin_dir.mkdir()
        log = root / "git.log"
        git = bin_dir / "git"
        git.write_text(
            "#!/usr/bin/env bash\n"
            f'printf "%s\\n" "$*" >> "{log}"\n'
            'if [[ "$1" == clone ]]; then\n'
            '  dest="${!#}"; mkdir -p "$dest/src/data"\n'
            '  printf "#!/usr/bin/env bash\\necho cloned\\n" > "$dest/xrm742.sh"\n'
            'fi\n')
        git.chmod(0o755)
        return bin_dir, log

    def test_install_from_checkout_copies_local_files_instead_of_cloning(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            checkout = make_source(root / "checkout", "install.sh")
            (checkout / "LOCAL_CHANGE").write_text("kept\n")
            bin_dir, log = self.fake_git(root)
            destination = root / "share" / "mforce"
            env = clean_env(root, MFORCE_INSTALL_DIR=str(destination), MFORCE_BIN_DIR=str(root / "bin"),
                            PATH=f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
            result = self.run_installer(checkout / "install.sh", env)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse(log.exists(), "a checkout must not be cloned again")
            self.assertEqual((destination / "LOCAL_CHANGE").read_text(), "kept\n")
            launcher = subprocess.run([str(root / "bin" / "mforce")], env=clean_env(root),
                                      capture_output=True, text=True, timeout=8)
            self.assertEqual(launcher.returncode, 0, launcher.stderr)
            self.assertIn(f"offline-ok {destination}", launcher.stdout)

    def test_install_refuses_existing_launcher_before_copying(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            checkout = make_source(root / "checkout", "install.sh")
            (root / "bin").mkdir()
            (root / "bin" / "mforce").write_text("#!/bin/sh\necho mine\n")
            env = clean_env(root, MFORCE_INSTALL_DIR=str(root / "share" / "mforce"),
                            MFORCE_BIN_DIR=str(root / "bin"))
            result = self.run_installer(checkout / "install.sh", env)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("MFORCE_FORCE=1", result.stderr)
            self.assertEqual((root / "bin" / "mforce").read_text(), "#!/bin/sh\necho mine\n")
            self.assertFalse((root / "share" / "mforce").exists())
            forced = self.run_installer(checkout / "install.sh", {**env, "MFORCE_FORCE": "1"})
            self.assertEqual(forced.returncode, 0, forced.stderr)
            self.assertIn("xrm742.sh", (root / "bin" / "mforce").read_text())

    def test_install_refuses_destination_inside_checkout(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            checkout = make_source(root / "checkout", "install.sh")
            env = clean_env(root, MFORCE_INSTALL_DIR=str(checkout / "nested"), MFORCE_BIN_DIR=str(root / "bin"))
            result = self.run_installer(checkout / "install.sh", env)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse((checkout / "nested").exists())

    def test_streamed_install_clones_official_repository(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            bin_dir, log = self.fake_git(root)
            destination = root / "share" / "mforce"
            env = clean_env(root, MFORCE_INSTALL_DIR=str(destination), MFORCE_BIN_DIR=str(root / "bin"),
                            PATH=f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
            # Equivalent to curl ... | bash: the script arrives on stdin.
            result = self.run_installer(None, env, cwd=root, stdin=(ROOT / "install.sh").read_text())
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("clone --depth 1 https://github.com/GotUrBack-Public/MForce-Enhanced-Framework.git",
                          log.read_text())
            launcher = subprocess.run([str(root / "bin" / "mforce")], env=clean_env(root),
                                      capture_output=True, text=True, timeout=8)
            self.assertIn("cloned", launcher.stdout)


if __name__ == "__main__":
    unittest.main()
