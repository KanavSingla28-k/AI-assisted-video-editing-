import unittest, subprocess, sys, tempfile, json, os
from pathlib import Path
from unittest.mock import patch
import edit,analyze
from runtime_paths import root

class Release(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.job=Path(tmp.name)
    def test_missing(self):
        for raw,ref in [('nonexistent.mp4',[]),('samples/clips',['missing.mp4'])]:
            with self.assertRaisesRegex(ValueError,'Invalid source'):
                edit.inventory(self.job,dict(raw=str(root/raw),references=ref))
    def test_stills(self):
        items=edit.inventory(self.job,dict(raw=str(root/'samples/stills'),references=[]))
        self.assertEqual([m['kind'] for m in items],['still']*3)
        self.assertTrue(all(m['role']=='raw' for m in items))
        assets=edit.stage(self.job,items)
        d=edit.rough(assets,dict(frames=45,mute=True))
        p=dict(width=1080,height=1920,id='stills',fps=30,durationFrames=135)
        t,_=edit.compile_edit(d,p,assets,self.job)
        self.assertEqual(len(t['tracks']),1)
        d['selects'][0]['sourceStartFrame']=1
        with self.assertRaisesRegex(ValueError,'retime'):edit.compile_edit(d,p,assets,self.job)
    def test_damaged_and_duplicate(self):
        p=root/'samples/stills/coast-0.png'
        seen={}
        analyze.scan(p,'raw',self.job,None,seen)
        self.assertEqual(analyze.scan(p,'reference',self.job,None,seen)['duplicateOf'],str(p))
        bad=self.job/'bad.mov'
        bad.write_bytes(b'broken')
        with self.assertRaises(subprocess.CalledProcessError):analyze.scan(bad,'raw',self.job,None,seen)
    def test_override(self):
        env=dict(os.environ,REEL_MODULES=str(self.job/'missing'))
        result=subprocess.run([sys.executable,'scripts/setup.py'],env=env,capture_output=True,text=True)
        self.assertNotEqual(result.returncode,0)
        self.assertIn('FAIL',result.stdout)
    def test_stop_before_publish(self):
        from review import protect
        with patch('review.fingerprints',side_effect=[[dict(frames=[1],pcm='x')],[dict(frames=[2],pcm='x')],[dict(frames=[3],pcm='x')]]),patch('review.restore'):
            with self.assertRaisesRegex(ValueError,'not published'):
                protect(None,None,None,dict(scenes=[dict(id='a',startFrame=0,durationFrames=1)]),['a'])
if __name__=='__main__':unittest.main()
