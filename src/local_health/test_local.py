import os,sys,subprocess,tempfile,time,json,urllib.request,urllib.error,socket
from pathlib import Path
from contextlib import contextmanager

@contextmanager
def server(home):
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        port=sock.getsockname()[1]
    proc=subprocess.Popen([sys.executable,'start.py','--port',str(port)],env=dict(os.environ,HOME=home),stdout=subprocess.PIPE,text=True)
    try:
        link=proc.stdout.readline().strip().split()[-1]
        url,key=link.split('#')
        for _ in range(60):
            try:
                urllib.request.urlopen(url,timeout=1).read()
                break
            except OSError:
                time.sleep(.05)
        def request(path='state',code=200,**extra):
            headers={'Authorization':'Bearer '+key,**extra}
            req=urllib.request.Request(url+path,headers=headers,method='POST' if path.startswith('audit') else 'GET')
            try:
                with urllib.request.urlopen(req,timeout=3) as r:
                    assert r.status==code
                    return r.read()
            except urllib.error.HTTPError as e:
                assert e.code==code,(e.code,code)
        yield request
    finally:
        proc.terminate()
        proc.wait(timeout=5)

with tempfile.TemporaryDirectory() as home:
    with server(home) as request:
        assert json.loads(request())['reports']==[]
        request(code=403,Authorization='wrong')
        request(code=403,Origin='https://example.org')
        request(code=403,Host='example.org')
        request('audit?checks=11',400)
        request('audit?checks=4',400)
        assert b'getElementById' in request('app.js')
        events=list(map(json.loads,request('audit?checks=0123').splitlines()))
        assert len(events)==9 and events[-1]['action']=='saved'
        print(events[-1])
        assert all(r['ok'] for r in events[-1]['report']['results'])
        for _ in range(100):
            request('audit?checks=2')
    with server(home) as request:
        reports=json.loads(request())['reports']
        assert len(reports)==100 and reports[-1]['id']==2
        assert os.stat(Path(home)/'.mforce-local/reports.sqlite3').st_mode & 0o777==0o600
print('PASS')
