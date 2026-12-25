import copy,json,sys,tempfile,unittest,subprocess,os
from pathlib import Path
from unittest.mock import patch
import edit
from media_guard import protected

class Workflow(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.job=Path(tmp.name)
        self.assets={'v.mp4':dict(file='v.mp4',kind='video',streams=[dict(codec_type='video',duration=5)],format=dict(duration=5))}
        self.brief=dict(frames=60,mute=False,mode='rough',planOnly=False,raw='public',references=[])
        self.d=edit.rough(self.assets,self.brief)
        self.p=dict(id='test',width=1080,height=1920,fps=30,durationFrames=60)
        (self.job/'assets').mkdir()
        (self.job/'assets/v.mp4').touch()

    def compile(self):
        return edit.compile_edit(self.d,self.p,self.assets,self.job)

    def test_invalid(self):
        base=copy.deepcopy(self.d)
        for change in [dict(file='reference.mp4'),dict(file='../v.mp4'),dict(sourceStartFrame=100),
                       dict(entrance=dict(preset='morph',durationFrames=7)),dict(sceneId='unknown'),
                       dict(keyframes=dict(scale=[dict(frame=20,value=2),dict(frame=10,value=1)]))]:
            with self.subTest(change=change):
                self.d=copy.deepcopy(base)
                self.d['selects'][0].update(change)
                with self.assertRaises((ValueError,edit.jsonschema.ValidationError)):self.compile()
    def test_audio(self):
        self.d['mix']=[dict(self.d['selects'][0],id='sound')]
        with self.assertRaisesRegex(ValueError,'Missing audio'):self.compile()
        self.assets['v.mp4']['streams'].append(dict(codec_type='audio',duration=59/30))
        t,changes=self.compile()
        self.assertEqual(t['tracks'][1]['layers'][0]['durationFrames'],59)
        self.assertEqual(len(changes),1)
        self.assets['v.mp4']['streams'][1]['duration']=1
        with self.assertRaisesRegex(ValueError,'overrun'):self.compile()
    def test_source(self):
        src=self.job/'source.mp4'
        src.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'Source changed'):
            edit.stage(self.job,[dict(file=str(src),sha256='old')])
        self.assertEqual(src.read_bytes(),b'changed')
    def test_hooks(self):
        for f,blocked in [('public/1.mp4',True),('workspace/jobs/x/v001/state.json',True),
                          ('workspace/jobs/x/v001/plan.json',False),('notes.md',False)]:
            event=dict(tool_input=dict(file_path=f))
            a=subprocess.run([sys.executable,'scripts/media_guard.py'],input=json.dumps(event),text=True,capture_output=True)
            self.assertEqual(a.returncode,2 if blocked else 0)
    def test_resume_and_corruption(self):
        j=self.job
        edit.save(j/'brief.json',self.brief)
        edit.save(j/'media.json',[])
        state=dict(briefHash=edit.digest(j/'brief.json'),manifest=edit.digest(j/'media.json'),attempts=0,failures=[])
        def fake(job,t,out):out.write_bytes(b'encoded')
        with patch.object(edit,'check',return_value={}),patch.object(edit,'stage',return_value=self.assets),patch.object(edit,'render',side_effect=fake) as render,patch.object(edit,'inspect',return_value={}):
            edit.advance(j,state)
            edit.advance(j,state)
            self.assertEqual(render.call_count,1)
            (j/'preview-1.mp4').write_bytes(b'damaged')
            edit.advance(j,state)
            self.assertEqual(render.call_count,2)
            (j/'preview-2.mp4').write_bytes(b'damaged')
            with self.assertRaisesRegex(ValueError,'exhausted'):edit.advance(j,state)
            self.assertEqual(render.call_count,2)
    def test_bad_media(self):
        p=self.job/'bad.mp4'
        p.write_bytes(b'bad')
        with self.assertRaises(subprocess.CalledProcessError):edit.inspect(p,dict(project=self.p))
    def test_preflight(self):
        with patch.object(edit,'chrome',self.job/'absent'):
            with self.assertRaisesRegex(ValueError,'Missing'):edit.check()

if __name__=='__main__':unittest.main()
