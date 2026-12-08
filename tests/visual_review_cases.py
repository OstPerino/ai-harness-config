import copy
import importlib.util
import json
from pathlib import Path
import struct
import socket
import os
import signal
import subprocess
import sys
import tempfile
import unittest
import zlib

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'shared/skills/visual-review/scripts/visual_review.py'
spec=importlib.util.spec_from_file_location('visual_review',SCRIPT)
v=importlib.util.module_from_spec(spec)
spec.loader.exec_module(v)


def png():
    def chunk(kind,data):
        return struct.pack('>I',len(data))+kind+data+struct.pack('>I',zlib.crc32(kind+data))
    return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',2,2,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(b'\x00'+b'\xff'*6+b'\x00'+b'\xff'*6))+chunk(b'IEND',b'')


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name).resolve()
        self.c={**copy.deepcopy(v.DEFAULTS),'base_url':'http://127.0.0.1:8080','routes':[{'id':'home','path':'/','states':[{'id':'default','ready_selector':'main'}]}]}
        (self.root/'shot.png').write_bytes(png())
        self.o={'summary':'Synthetic contract case, not a browser review','coverage':[{'route':'home','state':'default','viewport':vp['id'],'status':'PASSED','viewed':True,'screenshot':'shot.png','notes':'Synthetic fixture'} for vp in self.c['viewports']],'scores':{k:{'score':9,'explanation':'Synthetic case'} for k in v.WEIGHTS},'findings':[],'limitations':[],'information_architecture':'Synthetic test'}

    def finalize(self):
        return v.finalize(self.c,self.o,self.root)

    def finding(self,severity='BLOCKER'):
        return {'id':'VR-001','severity':severity,'route':'home','viewport':'mobile','region':'main','description':'Overflow hides action','impact':'Cannot continue','evidence':['shot.png'],'correction':'Wrap content','acceptance':'No overflow','status':'OPEN'}

    def test_clean_complete_contract_passes(self):
        result=self.finalize()
        self.assertEqual(result['final_status'],'PASSED')
        self.assertEqual(result['overall_score'],9)
        self.assertIn('## Improvement plan',(self.root/'review.md').read_text())

    def test_blocker_cannot_be_hidden_by_score(self):
        self.o['findings']=[self.finding()]
        self.assertEqual(self.finalize()['final_status'],'FAILED')

    def test_critical_flow_fails_without_findings(self):
        self.o['coverage'][0]['critical_flow_failed']=True
        self.assertEqual(self.finalize()['final_status'],'FAILED')

    def test_major_layout_fails_without_findings(self):
        self.o['coverage'][0]['major_layout_defect']=True
        self.assertEqual(self.finalize()['final_status'],'FAILED')

    def test_missing_coverage_blocks_and_removes_scores(self):
        self.o['coverage'].pop()
        result=self.finalize()
        self.assertEqual(result['final_status'],'BLOCKED')
        self.assertIsNone(result['scores'])

    def test_unviewed_screenshot_cannot_pass(self):
        self.o['coverage'][0]['viewed']=False
        self.assertEqual(self.finalize()['final_status'],'BLOCKED')

    def test_missing_screenshot_rejected(self):
        (self.root/'shot.png').unlink()
        with self.assertRaises(OSError): self.finalize()

    def test_path_escape_and_symlink_rejected(self):
        for value in ['../shot.png','/tmp/shot.png']:
            self.o['coverage'][0]['screenshot']=value
            with self.assertRaises(ValueError): self.finalize()
        (self.root/'link.png').symlink_to(self.root/'shot.png')
        self.o['coverage'][0]['screenshot']='link.png'
        with self.assertRaises(ValueError): self.finalize()

    def test_finding_requires_inspected_evidence_from_its_screen(self):
        (self.root/'unrelated.png').write_bytes(png())
        finding=self.finding();finding['evidence']=['unrelated.png']
        self.o['findings']=[finding]
        with self.assertRaises(ValueError): self.finalize()

    def test_schema_is_executable_and_strict(self):
        self.o['scores']['layout']['score']=True
        with self.assertRaises(ValueError): self.finalize()
        with self.assertRaises(ValueError): v.validate({}, {'unknownKeyword':True})

    def test_config_rejects_iteration_expansion_and_missing_viewport(self):
        for field,value in [('max_review_iterations',2),('viewports',self.c['viewports'][:2]),('base_url','https://user:secret@example.com')]:
            c={**self.c,field:value}
            path=self.root/'config.json';path.write_text(json.dumps(c))
            with self.assertRaises(ValueError): v.config(path)

    def test_second_review_rejected(self):
        self.finalize()
        with self.assertRaises(ValueError): self.finalize()

    def test_started_server_is_cleaned_when_capture_fails(self):
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
        self.c['base_url']=f'http://127.0.0.1:{port}'
        self.c['start_command']=[sys.executable,'-m','http.server',str(port),'--bind','127.0.0.1','--directory',str(self.root)]
        self.c['start_timeout_seconds']=5
        config=self.root/'config.json';config.write_text(json.dumps(self.c))
        result=subprocess.run([sys.executable,str(SCRIPT.with_name('run_capture.py')),'--config',str(config),'--artifacts',str(self.root/'artifacts'),'--node','/bin/false','--start'],capture_output=True,timeout=15)
        self.assertNotEqual(result.returncode,0)
        with socket.socket() as sock:
            self.assertNotEqual(sock.connect_ex(('127.0.0.1',port)),0)

    def test_server_cleanup_kills_child_after_leader_exits(self):
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
        pidfile=self.root/'child.pid'
        code="import os,signal,time,http.server; from pathlib import Path\npid=os.fork()\nif pid==0:\n signal.signal(signal.SIGTERM,signal.SIG_IGN)\n Path("+repr(str(pidfile))+").write_text(str(os.getpid()))\n while True: time.sleep(1)\nelse:\n http.server.HTTPServer(('127.0.0.1',"+str(port)+"),http.server.SimpleHTTPRequestHandler).serve_forever()"
        self.c['base_url']=f'http://127.0.0.1:{port}'
        self.c['start_command']=[sys.executable,'-c',code]
        self.c['start_timeout_seconds']=5
        config=self.root/'config.json';config.write_text(json.dumps(self.c))
        try:
            result=subprocess.run([sys.executable,str(SCRIPT.with_name('run_capture.py')),'--config',str(config),'--artifacts',str(self.root/'artifacts'),'--node','/bin/false','--start'],capture_output=True,timeout=15)
            self.assertNotEqual(result.returncode,0)
            pid=int(pidfile.read_text())
            state=subprocess.run(['ps','-o','stat=','-p',str(pid)],capture_output=True,text=True).stdout.strip()
            self.assertTrue(not state or state.startswith('Z'),state)
        finally:
            if pidfile.exists():
                try: os.kill(int(pidfile.read_text()),signal.SIGKILL)
                except ProcessLookupError: pass

    def test_source_unchanged(self):
        source=self.root/'app.html';source.write_text('<main>Example</main>')
        before=source.read_bytes();self.finalize()
        self.assertEqual(source.read_bytes(),before)

    def test_executor_verification_preserves_review_and_ids(self):
        self.o['findings']=[self.finding()]
        review=self.finalize();before=(self.root/'review.json').read_bytes()
        fix={'findings':[{'id':'VR-001','status':'RESOLVED','evidence':['shot.png'],'viewed':True,'notes':'Criterion checked'}],'checks_passed':True,'notes':'Executor only','coverage':[copy.deepcopy(self.o['coverage'][0])]}
        result=v.verify(review,fix,self.root)
        self.assertEqual(result['final_status'],'PASSED')
        self.assertEqual(result['review_iterations'],1)
        self.assertNotIn('scores',result)
        self.assertEqual((self.root/'review.json').read_bytes(),before)

    def test_failed_interaction_requires_matching_executor_coverage(self):
        self.o['coverage'][0]['critical_flow_failed']=True
        review=self.finalize()
        fix={'findings':[],'checks_passed':True,'notes':'Executor verification'}
        with self.assertRaises(ValueError): v.verify(review,fix,self.root)
        row=copy.deepcopy(self.o['coverage'][0]);row['critical_flow_failed']=False
        fix['coverage']=[row]
        self.assertEqual(v.verify(review,fix,self.root)['final_status'],'PASSED')

    def test_low_score_cannot_be_cleared_with_empty_verification(self):
        for score in self.o['scores'].values(): score['score']=2
        review=self.finalize()
        fix={'findings':[],'checks_passed':True,'notes':'Nothing checked'}
        self.assertNotEqual(v.verify(review,fix,self.root)['final_status'],'PASSED')

    def test_resolved_finding_rejects_unrelated_evidence(self):
        self.o['findings']=[self.finding()]
        review=self.finalize()
        (self.root/'unrelated.png').write_bytes(png())
        fix={'findings':[{'id':'VR-001','status':'RESOLVED','evidence':['unrelated.png'],'viewed':True,'notes':'Claim'}],'checks_passed':True,'notes':'Executor'}
        with self.assertRaises(ValueError): v.verify(review,fix,self.root)

    def test_focused_scope_does_not_require_scorecard(self):
        self.c['scope']='focused';self.o.pop('scores')
        result=self.finalize()
        self.assertEqual(result['final_status'],'PASSED')
        self.assertEqual(result['scope'],'focused')
        self.assertIsNone(result['scores'])
        self.assertIsNone(result['overall_score'])

    def test_acceptance_requires_authorization(self):
        self.o['findings']=[self.finding()]
        review=self.finalize()
        fix={'findings':[{'id':'VR-001','status':'ACCEPTED','evidence':['shot.png'],'viewed':True,'notes':'Criterion checked'}],'checks_passed':True,'notes':'Executor only'}
        with self.assertRaises(ValueError): v.verify(review,fix,self.root)
        fix['findings'][0]['authorization']='Owner decision reference'
        self.assertEqual(v.verify(review,fix,self.root)['final_status'],'FAILED')

if __name__=='__main__':
    unittest.main()
