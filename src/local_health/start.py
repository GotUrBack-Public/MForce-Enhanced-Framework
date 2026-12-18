"""MForce Local – single-user dashboard for local application health checks."""
import argparse
import asyncio
import contextlib
import datetime
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import secrets
import sqlite3
import stat
import sys
import time

import uvicorn
from starlette.applications import Starlette
from starlette.responses import Response, JSONResponse, StreamingResponse
from starlette.routing import Route

ROOT = Path(__file__).resolve().parent
LIMIT = 100
FILES = ('open.sh', 'start.py', 'index.html', 'app.js', 'requirements.txt')


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='milliseconds')


def integrity():
    expected = json.loads((ROOT / 'manifest.json').read_text())
    changed = [name for name in FILES if hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != expected[name]]
    if changed:
        return False, 'Abweichung vom Lieferstand bei ' + ', '.join(changed) + '. Änderungen mit dem Originalpaket abgleichen.'
    return True, f'Alle {len(FILES)} Programmdateien stimmen mit dem lokalen SHA-256-Manifest überein.'


def packages():
    versions = []
    matches = True
    for line in (ROOT / 'requirements.txt').read_text().splitlines():
        name, wanted = line.split('==')
        try:
            actual = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            actual = 'fehlt'
        matches &= actual == wanted
        versions.append(name + ' ' + actual + ('' if actual == wanted else ' (erwartet ' + wanted + ')'))
    return matches, ' · '.join(versions)


def create_app(folder, port, token):
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    db = folder / 'reports.sqlite3'
    host = '127.0.0.1:' + str(port)
    origin = 'http://' + host
    busy = asyncio.Lock()

    def permissions():
        for path in (folder, db):
            info = path.lstat()
            kind = stat.S_ISDIR if path == folder else stat.S_ISREG
            if (not kind(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077
                    or (path == db and info.st_nlink != 1)):
                return False, 'Berichtsablage prüfen. Eigentümer oder Zugriffsrechte weichen ab.'
        return True, 'Ordner und Datenbank gehören dem aktuellen Benutzer. Gruppe und andere haben keine Zugriffsrechte.'

    if folder.is_symlink() or folder.stat().st_uid != os.getuid() or folder.stat().st_mode & 0o077:
        raise SystemExit('Privater Datenordner erforderlich (0700).')
    if not os.path.lexists(db):
        db.touch(mode=0o600, exist_ok=False)
    if not permissions()[0]:
        raise SystemExit('Unsichere Datenbankberechtigungen. Start abgebrochen.')

    @contextlib.contextmanager
    def connection():
        if not permissions()[0]:
            raise PermissionError('Ablage nicht privat')
        with contextlib.closing(sqlite3.connect(db, timeout=3)) as con, con:
            yield con

    with connection() as con:
        con.execute('CREATE TABLE IF NOT EXISTS reports (id INTEGER PRIMARY KEY AUTOINCREMENT, data TEXT NOT NULL)')

    def database():
        with connection() as con:
            ok = con.execute('PRAGMA quick_check(1)').fetchone() == ('ok',)
        return ok, 'SQLite quick_check erfolgreich.' if ok else 'Datenbankprüfung fehlgeschlagen. Sicherung kontrollieren.'

    checks = [('Dateiintegrität', 'SHA-256-Abgleich mit dem Lieferstand', integrity),
              ('Paketversionen', 'Installierte Python-Pakete und Sollversionen', packages),
              ('Zugriffsrechte', 'Eigentümer und Modus der lokalen Berichtsablage', permissions),
              ('Datenbank', 'Konsistenz der lokalen SQLite-Datei', database)]

    def save(report):
        with connection() as con:
            report['id'] = con.execute('INSERT INTO reports(data) VALUES (?)', (json.dumps(report),)).lastrowid
            con.execute('DELETE FROM reports WHERE id NOT IN (SELECT id FROM reports ORDER BY id DESC LIMIT ?)', (LIMIT,))

    async def state(request):
        with connection() as con:
            rows = [dict(json.loads(data), id=i) for i, data in con.execute('SELECT id,data FROM reports ORDER BY id DESC LIMIT ?', (LIMIT,))]
        return JSONResponse(dict(reports=rows, checks=[c[:2] for c in checks], port=port, limit=LIMIT))

    async def audit(request):
        selected = request.query_params.get('checks', '')
        if not selected or len(selected)>4 or len(set(selected))!=len(selected) or not set(selected)<=set('0123'):
            return Response(status_code=400)
        if busy.locked():
            return Response(status_code=409)
        await busy.acquire()

        async def events():
            def emit(**fields):
                return json.dumps(dict(at=now(), **fields)) + '\n'
            started = time.monotonic()
            report = dict(start=now(), results=[])
            try:
                for i in selected:
                    name, _, check = checks[int(i)]
                    yield emit(action='begin', name=name)
                    try:
                        ok, detail = await asyncio.to_thread(check)
                    except Exception:
                        yield emit(action='error', message=name+' konnte nicht geprüft werden. Kein Bericht erstellt.')
                        return
                    result = dict(name=name, ok=ok, detail=detail)
                    report['results'].append(result)
                    yield emit(action='checked', result=result)
                report.update(end=now(), ms=round((time.monotonic()-started)*1000))
                save(report)
                yield emit(action='saved', report=report)
            except (OSError, sqlite3.Error):
                yield emit(action='error', message='Speichern fehlgeschlagen. Rechte und Speicherplatz prüfen.')

        class Stream(StreamingResponse):
            async def __call__(self, scope, receive, send):
                try:
                    await super().__call__(scope, receive, send)
                finally:
                    busy.release()
        return Stream(events(), media_type='application/x-ndjson')

    async def asset(request):
        name = 'app.js' if request.url.path == '/app.js' else 'index.html'
        return Response((ROOT/name).read_bytes(), media_type='text/javascript' if name.endswith('.js') else 'text/html')

    app = Starlette(routes=[Route('/',asset),Route('/app.js',asset),Route('/state',state),Route('/audit',audit,methods=['POST'])])

    async def guarded(scope, receive, send):
        headers = dict(scope['headers'])
        async def secure(message):
            if message['type']=='http.response.start':
                message['headers'].extend([(b'cache-control',b'no-store'),(b'referrer-policy',b'no-referrer'),
                    (b'x-content-type-options',b'nosniff'),(b'content-security-policy',
                     b"default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")])
            await send(message)
        bad = headers.get(b'host')!=host.encode() or headers.get(b'origin',origin.encode())!=origin.encode()
        if scope['path'] not in ('/', '/app.js'):
            bad |= not secrets.compare_digest(headers.get(b'authorization',b''), ('Bearer '+token).encode())
        if bad:
            return await Response(status_code=403)(scope,receive,secure)
        await app(scope,receive,secure)
    return guarded


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--menu', action='store_true')
    parser.add_argument('--port', type=int, default=8080)
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535:
        parser.error('Port zwischen 1024 und 65535 wählen.')
    if os.getuid()==0:
        sys.exit('Bitte ohne root starten.')
    os.umask(0o077)
    key = secrets.token_urlsafe(32)
    import socket
    import shutil
    import subprocess

    class DashboardServer(uvicorn.Server):
        async def startup(self, sockets=None):
            await super().startup(sockets=sockets)
            if not self.started:
                return
            print(f'Privater Startlink (nicht weitergeben): {link}', flush=True)
            if not args.menu:
                return
            print('Enter beendet den Server und öffnet wieder das Menü.', flush=True)
            loop = asyncio.get_running_loop()
            fd = sys.stdin.fileno()

            def stop():
                loop.remove_reader(fd)
                os.read(fd, 4096)
                self.should_exit = True

            loop.add_reader(fd, stop)
            opener = shutil.which('termux-open-url') or shutil.which('xdg-open') or shutil.which('open')
            if opener:
                with contextlib.suppress(OSError):
                    await asyncio.create_subprocess_exec(
                        opener, link, stdin=subprocess.DEVNULL,
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0 if args.menu else args.port))
        port = sock.getsockname()[1]
        application = create_app(Path.home()/'.mforce-local', port, key)
        link = f'http://127.0.0.1:{port}/#{key}'
        config = uvicorn.Config(application, lifespan='off', interface='asgi3', http='h11', ws='none',
                                proxy_headers=False, access_log=False, limit_concurrency=20, server_header=False)
        DashboardServer(config).run(sockets=[sock])
