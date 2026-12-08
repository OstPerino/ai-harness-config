import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
CAPTURE=ROOT/'shared/skills/visual-review/scripts/capture.mjs'
NODE=os.environ.get('VISUAL_REVIEW_NODE',shutil.which('node'))

class CaptureTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name).resolve()
        self.art=self.root/'artifacts';(self.art/'screenshots').mkdir(parents=True)
        self.config=self.root/'config.json'
        self.config.write_text(json.dumps({'base_url':'http://127.0.0.1:8080','routes':[{'id':'private','path':'/private','states':[{'id':'default','ready_selector':'main'}]}]}))
        self.module=self.root/'playwright.cjs'
        self.module.write_text("""const fs=require('node:fs'); let url;
const locator={waitFor:async()=>{},click:async()=>{url='http://127.0.0.1:8080/next'},hover:async()=>{},press:async()=>{}};
const page={setDefaultTimeout(){},goto:async(u)=>{url=process.env.MOCK_REDIRECT?'http://127.0.0.1:8080/login?token=secret':u;return {ok:()=>true}},url:()=>url,locator:()=>locator,evaluate:async()=>({scrollWidth:375}),screenshot:async(o)=>{const b=Buffer.from('screenshot');if(o.path)fs.writeFileSync(o.path,b);return b}};
module.exports={chromium:{launch:async()=>({newContext:async()=>({newPage:async()=>page,close:async()=>{}}),close:async()=>{}})}};
""")

    def capture(self,redirect=False):
        env={**os.environ,'PLAYWRIGHT_MODULE':str(self.module)}
        if redirect: env['MOCK_REDIRECT']='1'
        return subprocess.run([NODE,str(CAPTURE),'--config',str(self.config),'--artifacts',str(self.art)],env=env,capture_output=True,timeout=20)

    def test_dangling_screenshot_symlink_cannot_write_outside(self):
        outside=self.root/'outside.png'
        (self.art/'screenshots/private-default-mobile.png').symlink_to(outside)
        result=self.capture()
        self.assertNotEqual(result.returncode,0)
        self.assertFalse(outside.exists())

    def test_click_to_declared_destination_keeps_screenshot(self):
        config = json.loads(self.config.read_text())
        config['routes'].append({'id':'next','path':'/next','states':[{'id':'loaded','ready_selector':'main'}]})
        config['routes'][0]['states'][0].update(final_route='next', actions=[{'type':'click','selector':'a','safe':True}])
        self.config.write_text(json.dumps(config))
        result = self.capture()
        self.assertEqual(result.returncode, 0)
        rows = json.loads((self.art/'capture.json').read_text())['coverage']
        self.assertTrue(all(row['final_path']=='/next' and row['screenshot'] for row in rows))

    def test_login_redirect_cannot_cover_requested_page(self):
        result=self.capture(True)
        self.assertEqual(result.returncode,2)
        capture=json.loads((self.art/'capture.json').read_text())
        self.assertTrue(all(r['status']=='BLOCKED' for r in capture['coverage']))
        self.assertNotIn('secret',json.dumps(capture))

if __name__=='__main__': unittest.main()
