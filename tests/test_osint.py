"""MForce OSINT offline regression tests: no internet access or target scanning."""
import contextlib
import http.server
import importlib.util
import io
import json
from pathlib import Path
import re
import subprocess
import sys
import threading
import unittest
from unittest import mock

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('mf_osint',ROOT/'src/osint/osint_inspect.py')
mf=importlib.util.module_from_spec(spec)
spec.loader.exec_module(mf)

class OsintTests(unittest.TestCase):
    def capture(self, function, *args):
        buffer=io.StringIO()
        with contextlib.redirect_stdout(buffer): function(*args)
        return buffer.getvalue()

    def test_rate_statuses_are_evidence_not_guarantees(self):
        template={'url':'https://example.org','code':200,'headers':{},'body':b'', 'elapsed':.1}
        self.assertIn('UNKNOWN',self.capture(mf.rate,template))
        template['code']=429
        self.assertIn('OBSERVED',self.capture(mf.rate,template))
        template['code']=200
        template['headers']={'ratelimit-remaining':'2'}
        self.assertIn('ENFORCEMENT UNVERIFIED',self.capture(mf.rate,template))

    def test_dom_sinks_are_identified_as_heuristics(self):
        response={'url':'https://example.org','code':200,'headers':{},'body':b'', 'elapsed':.1}
        parsed=mf.HTML()
        parsed.feed('<script>node.innerHTML = location.hash;other.insertAdjacentHTML("beforeend",text);</script>')
        report=self.capture(mf.js_check,response,parsed)
        self.assertIn('innerHTML',report)
        self.assertIn('insertAdjacentHTML',report)
        self.assertIn('NOT proof of XSS',report)

    def test_html_public_metadata(self):
        page=mf.HTML()
        page.feed('<html><head><title>Public Page</title></head><body><form method="POST" action="/send?secret=test"></form><script src="/app.js"></script></body></html>')
        self.assertEqual(page.title,'Public Page')
        self.assertEqual(page.forms,[('POST','/send')])
        self.assertEqual(page.scripts,['/app.js'])

    def test_api_response_values_remain_hidden(self):
        resp={'url':'https://example.org','code':200,'headers':{'content-type':'application/json'},
              'body':b'{"access_token":"DO_NOT_PRINT_TOKEN","count":42}','elapsed':.1}
        report=self.capture(mf.api,resp)
        self.assertIn('access_token',report)
        self.assertNotIn('DO_NOT_PRINT_TOKEN',report)

    def test_reject_private_targets(self):
        for bad in ('file:///etc/passwd','http://localhost','https://user:secret@example.org','https://example.org/?api_key=secret'):
            with self.subTest(bad=bad),self.assertRaises(mf.Error): mf.url(bad)
        addr=[(2,1,6,'',('127.0.0.1',443))]
        with mock.patch.object(mf.socket,'getaddrinfo',return_value=addr):
            with self.assertRaises(mf.Error): mf.public('example.org',443)

    def test_no_additional_request_after_429(self):
        response={'url':'https://example.org','code':429,'headers':{},'body':b'', 'elapsed':.1}
        page=mf.HTML();page.scripts=['/app.js']
        with mock.patch.object(mf,'request') as fetch:
            self.capture(mf.js_check,response,page)
            fetch.assert_not_called()

    def test_external_js_bounded_to_three_requests(self):
        response={'url':'https://example.org','code':200,'headers':{},'body':b'', 'elapsed':.1}
        page=mf.HTML();page.scripts=['/src'+str(x)+'.js' for x in range(40)]
        script={'url':'https://example.org/app.js','code':200,'headers':{'content-type':'application/javascript'},'body':b'node.innerHTML = x;', 'elapsed':.1}
        with mock.patch.object(mf,'request',return_value=script) as fetch:
            report=self.capture(mf.js_check,response,page)
        self.assertEqual(fetch.call_count,3)
        self.assertIn('innerHTML',report)

    def test_registry_and_assets(self):
        registry=json.loads((ROOT/'src/data/funcs.json').read_text())['functions']
        ids={item['id'] for item in registry if item['enabled']}
        for id in ('dns211','ipa212','tls213','hdr214','web311','api312','rat313','jsn314','rob315','rdp316'):
            self.assertIn(id,ids)
            self.assertTrue((ROOT/'src/functions'/f'{id}.sh').exists())
            metadata=json.loads((ROOT/'src/lib'/id/f'{id}.json').read_text())
            self.assertEqual(metadata['entry'],id+'.sh')
            self.assertEqual(metadata['library'],id)
        html=(ROOT/'web/html/main.html').read_text()
        self.assertIn('wiki.html',html)
        self.assertIn('Responsible use',html)
        self.assertRegex(html, r'site\.css\?v=\d+')
        self.assertRegex(html, r'site\.js\?v=\d+')
        self.assertIn('mf_ui_logo', (ROOT/'src/ui/theme.lib').read_text())

    def test_overlong_label_is_clean_error_not_traceback(self):
        name='a'*64+'.example'
        with self.assertRaises(mf.Error): mf.url('https://'+name+'/')
        with self.assertRaises(mf.Error): mf.host(name)
        with mock.patch.object(mf.socket,'getaddrinfo',side_effect=UnicodeError('label too long')):
            with self.assertRaises(mf.Error): mf.public('example.org',443)
        for mode,target in (('headers','https://'+name+'/'),('dns',name),('tls',name),('ip',name)):
            with self.subTest(mode=mode):
                p=subprocess.run([sys.executable,str(ROOT/'src/osint/osint_inspect.py'),mode,target],capture_output=True,text=True,timeout=10)
                self.assertEqual(p.returncode,2,p.stderr)
                self.assertIn('[NOTICE]',p.stderr)
                self.assertNotIn('Traceback',p.stderr)

    def test_public_returns_validated_addresses_for_pinning(self):
        addr=[(2,1,6,'',('93.184.216.34',443)),(10,1,6,'',('2606:2800:220:1::1',443,0,0))]
        with mock.patch.object(mf.socket,'getaddrinfo',return_value=addr):
            self.assertEqual(mf.public('example.org',443),['93.184.216.34','2606:2800:220:1::1'])
        for bad in ('169.254.169.254','100.64.0.1','10.0.0.1','::1'):
            with self.subTest(bad=bad),mock.patch.object(mf.socket,'getaddrinfo',return_value=[(2,1,6,'',(bad,443))]):
                with self.assertRaises(mf.Error): mf.public('example.org',443)

    def test_request_connects_to_validated_address(self):
        calls=[]
        def fake_fetch(target,address,limit):
            calls.append((target,address));return 200,{'content-type':'text/plain'},b'ok'
        with mock.patch.object(mf,'public',return_value=['93.184.216.34']),mock.patch.object(mf,'fetch_once',side_effect=fake_fetch):
            result=mf.request('https://example.org/')
        self.assertEqual(calls,[('https://example.org/','93.184.216.34')])
        self.assertEqual(result['body'],b'ok')

    def test_script_fetch_refuses_cross_origin_redirect(self):
        hops={'https://example.org/app.js':(302,{'location':'https://cdn.other.example/app.js'},b''),
              'https://cdn.other.example/app.js':(200,{'content-type':'application/javascript'},b'eval(x)')}
        def fake_fetch(target,address,limit): return hops[target]
        with mock.patch.object(mf,'public',return_value=['93.184.216.34']),mock.patch.object(mf,'fetch_once',side_effect=fake_fetch):
            with self.assertRaisesRegex(mf.Error,'Cross-origin'):
                mf.request('https://example.org/app.js',1024,same_origin=True)
            self.assertEqual(mf.request('https://example.org/app.js',1024)['code'],200)
            page=mf.HTML();page.scripts=['/app.js']
            report=self.capture(mf.js_check,{'url':'https://example.org/','code':200,'headers':{},'body':b'','elapsed':.1},page)
        self.assertRegex(report,r'Sources reviewed\s+0\b')
        self.assertIn('No listed patterns',report)

    def test_same_origin_redirect_is_followed_for_scripts(self):
        hops={'https://example.org/a.js':(301,{'location':'/b.js'},b''),
              'https://example.org/b.js':(200,{'content-type':'application/javascript'},b'x')}
        with mock.patch.object(mf,'public',return_value=['93.184.216.34']),mock.patch.object(mf,'fetch_once',side_effect=lambda t,a,l:hops[t]):
            self.assertEqual(mf.request('https://example.org/a.js',1024,same_origin=True)['url'],'https://example.org/b.js')

    def test_fetch_once_uses_pinned_address_and_original_host(self):
        seen=[]
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def do_GET(self):
                seen.append((self.path,self.headers.get('Host')))
                self.send_response(200);self.send_header('Content-Type','text/plain');self.send_header('Content-Length','2');self.end_headers();self.wfile.write(b'ok')
        server=http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            port=server.server_port
            code,headers,body=mf.fetch_once(f'http://pinned.invalid:{port}/p?q=1','127.0.0.1',1024)
        finally:
            server.shutdown();server.server_close();thread.join(timeout=3)
        self.assertEqual((code,body),(200,b'ok'))
        self.assertEqual(headers['content-type'],'text/plain')
        self.assertEqual(seen,[('/p?q=1',f'pinned.invalid:{port}')])

    def test_no_scope_flags_for_passive_modules(self):
        p=subprocess.run([sys.executable,str(ROOT/'src/osint/osint_inspect.py'),'--help'],capture_output=True,text=True,timeout=10)
        self.assertEqual(p.returncode,0)
        self.assertNotIn('--authorized',p.stdout)
        doc=(ROOT/'docs/OSINT.md').read_text(encoding='utf-8')
        self.assertIn('no `--authorized`',doc)

    def test_sanitized_output(self):
        self.assertNotIn('\x1b',mf.safe('hello\x1b[31m'))
        self.assertNotIn('\n',mf.safe('a\nb'))

if __name__=='__main__':unittest.main(verbosity=2)
