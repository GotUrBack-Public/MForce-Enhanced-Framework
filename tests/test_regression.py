"""Behavioral regressions for the audit; uses isolated copies, never user config."""
import json
import os
from pathlib import Path
import pty
import re
import select
import shutil
import signal
import stat
import subprocess
import tempfile
import termios
import time
import unittest

SOURCE = Path(__file__).resolve().parents[1]


def base_env(root, **extra):
    """Environment for child processes: never auto-install packages in tests."""
    env = {**os.environ, 'TERM': 'xterm', 'TMPDIR': str(root / 'tmp'),
           'MF_AUTO_INSTALL_DEPENDENCIES': '0'}
    env.pop('MF_DB_ENABLE', None)
    env.update(extra)
    return env


def write_executable(path, content):
    path.write_text(content)
    path.chmod(0o755)
    return path


class Terminal:
    def __init__(self, root, script='xrm742.sh', args=(), env=None, direct=False, umask=-1):
        self.master, self.slave = pty.openpty()
        self.original = termios.tcgetattr(self.slave)
        command = [f'./{script}', *args] if direct else ['bash', script, *args]
        self.process = subprocess.Popen(
            command, cwd=root, env=env or base_env(root), umask=umask,
            stdin=self.slave, stdout=self.slave, stderr=self.slave, start_new_session=True)
        self.buffer = ''

    def expect(self, pattern, timeout=12):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            match = re.search(pattern, self.buffer)
            if match:
                self.buffer = self.buffer[match.end():]
                return match
            ready, _, _ = select.select([self.master], [], [], .1)
            if ready:
                self.buffer += os.read(self.master, 65536).decode(errors='replace')
            elif self.process.poll() is not None:
                break
        raise AssertionError(f'Missing {pattern!r}: {self.buffer[-2000:]}')

    def send(self, data):
        os.write(self.master, data.encode())

    def interrupt(self):
        """Send Ctrl+C through the terminal line discipline, like a user."""
        os.write(self.master, b'\x03')

    def finish(self, expected=0):
        code = self.process.wait(timeout=8)
        assert code == expected, (code, expected)
        assert termios.tcgetattr(self.slave) == self.original, 'Terminal state was not restored'

    def close(self):
        if self.process.poll() is None:
            os.killpg(self.process.pid, signal.SIGKILL)
            self.process.wait()
        os.close(self.master)
        os.close(self.slave)


class AuditRegression(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=SOURCE.parent)
        self.root = Path(self.temp.name) / 'repo'
        shutil.copytree(SOURCE, self.root, ignore=shutil.ignore_patterns('.git', '__pycache__', 'logo.png', 'tmp*'))
        (self.root / 'tmp').mkdir()
        self.terminals = []

    def tearDown(self):
        for terminal in self.terminals:
            terminal.close()
        self.temp.cleanup()

    def terminal(self, script='xrm742.sh', args=(), env=None, direct=False, umask=-1):
        terminal = Terminal(self.root, script, args, env=env, direct=direct, umask=umask)
        self.terminals.append(terminal)
        return terminal

    def fake_bin(self):
        """A PATH directory with logging fakes for package managers and nmap."""
        directory = self.root / 'fakebin'
        if directory.exists():
            return directory
        directory.mkdir()
        log = self.root / 'fake.log'
        logger = f'#!/bin/sh\nprintf "%s %s\\n" "${{0##*/}}" "$*" >> "{log}"\n'
        for name in ('apt-get', 'dnf', 'zypper', 'pacman', 'apk', 'pkg', 'rpm'):
            write_executable(directory / name, logger)
        write_executable(directory / 'dpkg-query', '#!/bin/sh\nexit 1\n')
        write_executable(directory / 'sudo', logger + 'exec "$@"\n')
        write_executable(directory / 'nmap', logger + 'printf "FAKE-NMAP started\\n"\nexec sleep 30\n')
        return directory

    def fake_env(self, **extra):
        directory = self.fake_bin()
        return base_env(self.root, PATH=f'{directory}{os.pathsep}{os.environ["PATH"]}', PREFIX='', **extra)

    def fake_log(self):
        log = self.root / 'fake.log'
        return log.read_text() if log.exists() else ''

    def open_tool_manager(self, env=None):
        self.config(enabled=False)
        term = self.terminal(env=env or self.fake_env())
        term.expect('TOOL MANAGER')
        term.expect('Exit MForce')
        return term

    def config(self, **values):
        path = self.root / 'src/auth/ath.json'
        data = json.loads(path.read_text())
        data.update(values)
        path.write_text(json.dumps(data))

    def run_bash(self, code, input='', env=None):
        process = subprocess.Popen(['bash', '-c', code], cwd=self.root, stdin=subprocess.PIPE,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                   start_new_session=True, env=env or base_env(self.root))
        try:
            stdout, stderr = process.communicate(input, timeout=10)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            stdout, stderr = process.communicate()
            self.fail(f'Timed out: {code}: {stderr[-1000:]} {stdout[-1000:]}')
        return subprocess.CompletedProcess(code, process.returncode, stdout, stderr)

    def test_syntax_json_and_modes(self):
        for path in self.root.rglob('*'):
            if path.suffix in ('.sh', '.lib'):
                result = subprocess.run(['bash', '-n', str(path)], capture_output=True)
                self.assertEqual(result.returncode, 0, str(path))
            if path.suffix == '.sh':
                # Sourced-only libraries are not standalone entry points.
                # All other shell scripts, including install.sh, must be executable.
                if path.relative_to(self.root).as_posix() != 'src/core/mariadb.sh':
                    self.assertTrue(path.stat().st_mode & stat.S_IXUSR, str(path))
            if path.suffix == '.json':
                json.loads(path.read_text())

    def test_registry_and_metadata(self):
        categories = json.loads((self.root / 'src/data/cats.json').read_text())['categories']
        functions = json.loads((self.root / 'src/data/funcs.json').read_text())['functions']
        for item in functions:
            self.assertIn(item['category'], [c['id'] for c in categories])
            if item['enabled']:
                self.assertTrue((self.root / 'src/functions' / item['entry']).is_file())
                lib = item.get('library', item['id'])
                meta = json.loads((self.root / f'src/lib/{lib}/{lib}.json').read_text())
                self.assertEqual(item['entry'], meta['entry'])
        for kind, file in [('auth', 'src/auth/ath.json'), ('categories', 'src/data/cats.json'),
                           ('functions', 'src/data/funcs.json'), ('colors', 'src/colors/clrs.json')]:
            self.assertEqual(self.run_bash(f'source src/core/runtime.sh; mf_require_json {file} {kind}').returncode, 0)

    def test_invalid_auth_fails_closed(self):
        path = self.root / 'src/auth/ath.json'
        for content in ['{broken', '', '{} {}', '{"enabled":"yes"}', '{"max_attempts":0}',
                        '{"max_attempts":"3"}', '{"delay_on_failure":-1}', '{"code_length":65}',
                        '{"case_sensitive":null}']:
            path.write_text(content)
            result = self.run_bash('bash src/auth/lgn.sh')
            self.assertNotEqual(result.returncode, 0, content)
            self.assertNotIn('SESSION READY', result.stdout)
            self.assertEqual(list((self.root / 'tmp').iterdir()), [])

    def test_disabled_verification_and_eof(self):
        self.config(enabled=False)
        result = self.run_bash('bash xrm742.sh')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn('STARTUP VERIFICATION', result.stdout)
        self.assertIn('TOOL MANAGER', result.stdout)
        self.assertEqual(list((self.root / 'tmp').iterdir()), [])

    def test_key_handling(self):
        for data, expected in [('', 'EOF'), ('\n', 'ENTER'), ('q', 'BACK'), ('\x1b[A', 'UP'), ('\x1b', 'IGNORE')]:
            result = self.run_bash('source src/core/runtime.sh; mf_read_key; printf \'%s\n\' "$MF_KEY"', data)
            self.assertEqual(result.stdout.strip(), expected)

    def test_startup_tool_manager_keyboard_navigation(self):
        term = self.terminal()
        term.expect('STARTUP VERIFICATION')
        code = term.expect(r'([A-Z2-9]{3}-[A-Z2-9]{3})').group(1)
        term.send(code.lower() + '\n')
        term.expect('TOOL MANAGER')
        term.expect('Nmap')
        # Move past Nmap, the workspaces, refresh and dependencies to the keyboard guide.
        term.send('\x1b[B' * 4 + '\n')
        term.expect('KEYBOARD GUIDE')
        term.send('q')
        term.expect('TOOL MANAGER')
        # End selects Exit MForce.
        term.send('\x1b[F\n')
        term.finish()
        self.assertEqual(list((self.root / 'tmp').iterdir()), [])

    def test_configurable_code_and_case(self):
        self.config(code_length=9, case_sensitive=True, delay_on_failure=0)
        term = self.terminal('src/auth/lgn.sh')
        code = term.expect(r'([A-Z2-9]{3}-[A-Z2-9]{6})').group(1)
        term.send('wrong\n')
        term.expect('Invalid verification code')
        code = term.expect(r'([A-Z2-9]{3}-[A-Z2-9]{6})').group(1)
        term.send(code + '\n')
        term.expect('TOOL MANAGER'); term.send('q'); term.finish()
        # Deterministically exercise lowercase against an uppercase code.
        script = (self.root / 'src/auth/lgn.sh').read_text()
        definitions = script[:script.rfind('\nmain')]
        path = self.root / 'src/auth/probe.sh'
        path.write_text(definitions + '\ngenerate_code() { echo ABC-DEF; }\nmain\n')
        self.config(max_attempts=1)
        result = self.run_bash('bash src/auth/probe.sh', 'abc-def\n')
        self.assertEqual(result.returncode, 1)
        self.assertNotIn('SESSION READY', result.stdout)

    def test_session_is_private_even_with_permissive_umask(self):
        term = self.terminal('src/auth/sns.sh', umask=0)
        term.expect('TOOL MANAGER')
        directory, = (self.root / 'tmp').glob('mforce-enhanced.*')
        session = directory / 'session.json'
        self.assertEqual(stat.S_IMODE(directory.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(session.stat().st_mode), 0o600)
        self.assertEqual(json.loads(session.read_text())['session_id'], directory.name)
        term.send('q')
        term.finish()
        self.assertFalse(directory.exists())

    def test_session_isolation_and_signal_cleanup(self):
        self.config(enabled=False)
        first = self.terminal('src/auth/lgn.sh'); first.expect('TOOL MANAGER')
        second = self.terminal('src/auth/lgn.sh'); second.expect('TOOL MANAGER')
        dirs = list((self.root / 'tmp').iterdir())
        self.assertEqual(len(dirs), 2)
        for directory in dirs:
            self.assertEqual(stat.S_IMODE(directory.stat().st_mode), 0o700)
            self.assertEqual(stat.S_IMODE((directory / 'session.json').stat().st_mode), 0o600)
        first.process.send_signal(signal.SIGTERM); first.finish(143)
        self.assertEqual(len(list((self.root / 'tmp').iterdir())), 1)
        second.send('q'); second.finish()
        self.assertEqual(list((self.root / 'tmp').iterdir()), [])

    def test_module_help_and_disabled_config(self):
        for wrapper, lib in [('lar386.sh', 'frc386'), ('vkn193.sh', 'sys193')]:
            result = self.run_bash(f'bash src/functions/{wrapper} --help')
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('Usage:', result.stdout)
            path = self.root / f'src/lib/{lib}/{lib}.conf'
            path.write_text(path.read_text().replace('enabled=true', 'enabled=false'))
            result = self.run_bash(f'bash src/functions/{wrapper}')
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('Module disabled', result.stderr)

    def test_bad_data_and_unknown_entries(self):
        result = self.run_bash('bash src/ui/fp.sh net Network bogus ../../xrm742.sh Bogus')
        self.assertNotEqual(result.returncode, 0)
        for file, script in [('src/data/cats.json', 'src/ui/cs.sh'),
                             ('src/data/funcs.json', 'src/ui/fs.sh net Network'),
                             ('src/colors/clrs.json', 'src/ui/ap.sh')]:
            path = self.root / file; original = path.read_text()
            path.write_text('{}')
            result = self.run_bash('bash ' + script)
            self.assertNotEqual(result.returncode, 0, file)
            path.write_text(original)


    def tracked_files(self, *patterns):
        result = subprocess.run(['git', 'ls-files', '-z', '--', *patterns], cwd=SOURCE,
                                capture_output=True)
        if result.returncode != 0:
            self.skipTest('git ls-files is unavailable')
        return [name for name in result.stdout.decode().split('\0') if name]

    def test_tracked_shell_scripts_use_env_bash_and_are_executable(self):
        # A Termux-only interpreter path breaks direct execution on desktop Linux;
        # /usr/bin/env bash works on both (termux-exec rewrites /usr/bin/env).
        scripts = self.tracked_files('*.sh')
        self.assertTrue(scripts)
        for name in scripts:
            path = SOURCE / name
            if not path.exists():
                continue
            with self.subTest(script=name):
                first = path.read_text(encoding='utf-8').splitlines()[0]
                self.assertEqual(first, '#!/usr/bin/env bash')
                self.assertTrue(path.stat().st_mode & stat.S_IXUSR, 'not executable')
        for name in self.tracked_files('*.lib'):
            with self.subTest(library=name):
                first = (SOURCE / name).read_text(encoding='utf-8').splitlines()[0]
                self.assertEqual(first, '#!/usr/bin/env bash')

    def test_direct_execution_of_launcher_and_wrappers(self):
        self.config(enabled=False)
        result = subprocess.run(['./xrm742.sh'], cwd=self.root, input='', text=True,
                                capture_output=True, timeout=20, env=base_env(self.root))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('TOOL MANAGER', result.stdout)
        for wrapper in ('lar386.sh', 'vkn193.sh'):
            result = subprocess.run([f'./src/functions/{wrapper}', '--help'], cwd=self.root,
                                    text=True, capture_output=True, timeout=10, env=base_env(self.root))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('Usage:', result.stdout)

    def test_startup_never_runs_package_managers_by_default(self):
        self.config(enabled=False)
        result = self.run_bash('bash xrm742.sh', env=self.fake_env())
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('TOOL MANAGER', result.stdout)
        self.assertEqual(self.fake_log(), '')
        self.assertNotIn('jq: parse error', result.stderr + result.stdout)

    def test_auto_install_opt_in_restores_startup_sync(self):
        self.config(enabled=False)
        result = self.run_bash('bash xrm742.sh', env=self.fake_env(MF_AUTO_INSTALL_DEPENDENCIES='1'))
        self.assertEqual(result.returncode, 0, result.stderr)
        log = self.fake_log()
        self.assertIn('apt-get update', log)
        self.assertIn('apt-get install -y nmap', log)
        self.assertNotIn('jq: parse error', result.stderr + result.stdout)

    def test_dependency_menu_asks_before_running_package_commands(self):
        term = self.open_tool_manager()
        term.send('4\n')
        term.expect('apt-get update')
        term.expect(r'Run these commands now\? \[y/N\]')
        term.send('\n')
        term.expect('Cancelled. No package command was run.')
        self.assertEqual(self.fake_log(), '')
        term.send('\n')
        term.expect('TOOL MANAGER')
        term.send('\n')
        term.expect(r'\[y/N\]')
        term.send('y\n')
        term.expect('Dependency update finished')
        log = self.fake_log()
        self.assertIn('apt-get update', log)
        self.assertIn('apt-get install -y nmap', log)
        term.send('\n')
        term.expect('TOOL MANAGER')
        term.send('q')
        term.finish()

    def start_fake_scan(self, term, target):
        term.send('1\n')
        term.expect('SCAN PROFILE')
        term.send('\n')
        term.expect('Target:')
        term.send(target + '\n')
        term.expect('AUTHORIZED USE ONLY')
        term.send('\n')
        term.expect('FAKE-NMAP started')

    def test_ctrl_c_during_scan_returns_to_tool_manager(self):
        term = self.open_tool_manager()
        self.start_fake_scan(term, '127.0.0.1')
        term.interrupt()
        term.expect(r'Nmap scan was interrupted \(Ctrl\+C\)')
        term.expect('Press Enter to return to MForce')
        term.send('\n')
        term.expect('TOOL MANAGER')
        self.assertIn('nmap -sn -T3 --reason --host-timeout 2m 127.0.0.1', self.fake_log())
        # The session survived: quitting now ends it cleanly.
        term.send('q')
        term.finish()
        self.assertEqual(list((self.root / 'tmp').iterdir()), [])

    def test_ctrl_c_at_target_prompt_returns_to_tool_manager(self):
        term = self.open_tool_manager()
        term.send('1\n')
        term.expect('SCAN PROFILE')
        term.send('\n')
        term.expect('Target:')
        term.interrupt()
        term.expect('TOOL MANAGER')
        term.expect('Exit MForce')
        term.send('q')
        term.finish()

    def test_ipv6_scan_passes_family_flag(self):
        term = self.open_tool_manager()
        self.start_fake_scan(term, '::1')
        term.interrupt()
        term.expect('Press Enter to return to MForce')
        self.assertIn('nmap -6 -sn', self.fake_log())
        term.send('\n')
        term.expect('TOOL MANAGER')
        term.send('q')
        term.finish()

    def test_numeric_shorthand_target_is_rejected_in_ui(self):
        term = self.open_tool_manager()
        term.send('1\n')
        term.expect('SCAN PROFILE')
        term.send('\n')
        term.expect('Target:')
        term.send('127.1\n')
        term.expect('Invalid target')
        term.send('\n')
        term.expect('TOOL MANAGER')
        self.assertNotIn('nmap', self.fake_log())
        term.send('q')
        term.finish()

    def test_module_workspaces_are_reachable_and_return(self):
        term = self.open_tool_manager()
        term.send('2\n')
        term.expect('MODULE WORKSPACES')
        term.expect('Network')
        term.send('\n')
        term.expect('CATEGORY INFO')
        term.send('\n')
        term.expect('FUNCTION SELECT')
        term.send('q')
        term.expect('MODULE WORKSPACES')
        term.send('q')
        term.expect('TOOL MANAGER')
        term.expect('Exit MForce')
        term.send('q')
        term.finish()

    def module_terminal(self, body, **env):
        # Replace the System Information wrapper with a controlled module.
        write_executable(self.root / 'src/functions/vkn193.sh', '#!/usr/bin/env bash\n' + body)
        term = self.terminal('src/ui/fp.sh', ('sys', 'System', 'sys193', 'vkn193.sh', 'System Info'),
                             env=self.fake_env(**env))
        term.expect('FUNCTION PREVIEW')
        term.expect('ENTER  R')
        term.send('\n')
        return term

    def test_failing_module_returns_to_module_list_and_is_recorded(self):
        sql = self.root / 'record.sql'
        write_executable(self.fake_bin() / 'mariadb', f'#!/bin/sh\ncat >> "{sql}"\n')
        import socket as sockets
        server = sockets.socket(sockets.AF_UNIX)
        server.bind(str(self.root / 'tmp/db.sock'))
        try:
            term = self.module_terminal('echo MODULE-RAN; exit 3\n', MF_DB_READY='1',
                                        MF_DB_SOCKET=str(self.root / 'tmp/db.sock'))
            term.expect('MODULE-RAN')
            term.expect('exited with status 3')
            term.expect('Press Enter to return to the module list')
            term.send('\n')
            term.expect('FUNCTION SELECT')
            term.expect('Last run: sys193 exited with status 3')
            self.assertEqual(sql.read_text().strip(),
                             "INSERT INTO mforce_logs.module_runs (module_id,exit_code,output) "
                             "VALUES ('sys193',3,NULL);")
            self.assertNotIn('MODULE-RAN', sql.read_text())
        finally:
            server.close()

    def test_ctrl_c_in_module_returns_to_module_list(self):
        term = self.module_terminal('echo MODULE-WAITING; exec sleep 30\n')
        term.expect('MODULE-WAITING')
        term.interrupt()
        term.expect('was interrupted')
        term.send('\n')
        term.expect('FUNCTION SELECT')
        term.expect('Last run: sys193 was interrupted')

    def test_successful_module_returns_without_extra_prompt(self):
        term = self.module_terminal('echo MODULE-OK\n')
        term.expect('MODULE-OK')
        term.expect('FUNCTION SELECT')
        term.expect('Last run: sys193 completed')

    def test_module_scripts_do_not_replace_the_menu_process(self):
        for path in sorted((self.root / 'src/lib').glob('*/*.sh')):
            with self.subTest(module=path.parent.name):
                text = path.read_text(encoding='utf-8')
                self.assertNotIn('src/ui/', text)
        # Without a terminal, interactive-only prompts are skipped.
        result = self.run_bash('bash src/functions/vkn193.sh', '')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn('FUNCTION SELECT', result.stdout)

    def test_confirmation_code_input_is_echoed(self):
        term = self.terminal('src/auth/lgn.sh')
        term.expect('CODE')
        term.expect(r'([A-Z2-9]{3}-[A-Z2-9]{3})')
        term.expect('CODE')
        term.send('zq9')
        term.expect('zq9')
        attributes = termios.tcgetattr(term.slave)
        self.assertTrue(attributes[3] & termios.ECHO)

    def test_shellcheck_covers_bash_libraries(self):
        # Run the CI script with a fake shellcheck that records its arguments.
        log = self.root / 'shellcheck.log'
        directory = self.fake_bin()
        write_executable(directory / 'shellcheck', f'#!/bin/sh\nprintf "%s\\n" "$*" >> "{log}"\n')
        script = SOURCE / '.github/scripts/check-shell.sh'
        result = subprocess.run(['bash', str(script)], cwd=self.root, capture_output=True, text=True,
                                timeout=60, env=self.fake_env())
        self.assertEqual(result.returncode, 0, result.stderr)
        calls = log.read_text().splitlines()
        for library in ('./src/ui/tool_manager.lib', './src/core/tool_manager.lib', './src/tools/nmap.lib',
                        './src/ui/theme.lib', './src/ui/process.lib', './classes1.lib'):
            with self.subTest(library=library):
                matching = [call for call in calls if call.endswith(' ' + library)]
                self.assertEqual(len(matching), 1, calls)
                self.assertIn('--shell=bash', matching[0])
        self.assertTrue(any(call.endswith(' ./xrm742.sh') for call in calls))

    def test_tool_run_records_metadata_only(self):
        sql = self.root / 'record.sql'
        write_executable(self.fake_bin() / 'mariadb', f'#!/bin/sh\ncat >> "{sql}"\n')
        import socket as sockets
        server = sockets.socket(sockets.AF_UNIX)
        server.bind(str(self.root / 'tmp/db.sock'))
        try:
            # xrm742.sh resets MF_DB_READY unless it starts the database itself, so
            # start the tool manager directly with a database that is "ready".
            term = self.terminal('src/ui/tool_manager.lib', env=self.fake_env(
                MF_DB_READY='1', MF_DB_SOCKET=str(self.root / 'tmp/db.sock')))
            term.expect('Exit MForce')
            self.start_fake_scan(term, '192.0.2.44')
            term.interrupt()
            term.expect('Press Enter to return to MForce')
            term.send('\n')
            term.expect('TOOL MANAGER')
            term.send('q')
            term.finish()
            recorded = sql.read_text()
            self.assertEqual(recorded.strip(), "INSERT INTO mforce_logs.module_runs (module_id,exit_code,output) "
                                               "VALUES ('nmap',130,NULL);")
            self.assertNotIn('192.0.2.44', recorded)
        finally:
            server.close()

if __name__ == '__main__':
    unittest.main(verbosity=2)
