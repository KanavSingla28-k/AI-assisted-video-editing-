import copy, json, tempfile, unittest, subprocess, sys, shutil
from pathlib import Path
from unittest.mock import patch
import review as r
import preferences as pref

class Tests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.p=Path(tmp.name)
        self.t=r.load(r.root/'examples/phase5-plan.json')
        d=self.t.pop('decisions')
        self.t.update(version=1,scenes=d['board'],tracks=[dict(id=k,kind=kind,layers=d[k]) for k,kind in [('selects','visual'),('motion','graphics'),('type','text'),('mix','audio')]])
    def test_brief(self):
        t=self.t
        t['scenes'][1]['transitionIn']=dict(type='wipe',overlapFrames=10)
        t['scenes'][0]['durationFrames']+=10
        t['tracks'][0]['layers'][0]['durationFrames']+=10
        for n,f in enumerate([45,65]):
            t['tracks'][1]['layers'].append(dict(id='pop'+str(n),sceneId='s1',startFrame=f,durationFrames=18,shape='card',entrance=dict(preset='pop',durationFrames=8)))
        ops,locks=r.feedback(t,'Change the font, remove the second pop-up, make the transition smoother and keep the ending exactly the same.')
        new=r.revise(t,ops,locks)
        self.assertEqual(locks,['s2'])
        self.assertIn('pop0',r.layers(new))
        self.assertNotIn('pop1',r.layers(new))
        self.assertEqual(new['scenes'][1]['transitionIn']['type'],'dissolve')
        self.assertEqual(r.layers(new)['heading'][1]['font'],'sans')
        self.assertEqual(r.layers(t)['heading'][1]['font'],'serif')
        self.assertEqual(r.layers(t)['vid2'],r.layers(new)['vid2'])
        self.assertEqual(t['tracks'][-1],new['tracks'][-1])
        with self.assertRaises(ValueError):r.revise(t,ops,['s0'])
    def test_conflicts(self):
        for op in [dict(id='heading',set={'startFrame':20}),dict(id='score',set={'volume':.2}),dict(id='tick',remove=True),dict(id='vid0',remove=True),dict(id='missing',remove=True)]:
            with self.assertRaises(ValueError):r.revise(self.t,[op],['s0','s2'])
        with self.assertRaises(ValueError):r.feedback(self.t,'make it more interesting')
    def test_preferences(self):
        store=self.p/'prefs.json'
        with patch.object(pref,'file',store):
            with self.assertRaises(ValueError):pref.remember('font','serif',False)
            self.assertFalse(store.exists())
            for k,v in [('font','serif'),('fontSize',78),('musicVolume',.22)]:pref.remember(k,v,True)
            code="import preferences as p;from pathlib import Path;import json,sys;p.file=Path(sys.argv[1]);print(json.dumps(p.preferences()))"
            snapshot=json.loads(subprocess.check_output([sys.executable,'-c',code,str(store)],cwd=r.root/'scripts'))
            self.assertEqual(snapshot,pref.preferences())
            new=dict(type=[{},dict(font='sans')],mix=[dict(file='song.mp3'),dict(file='pop.wav')])
            pref.apply_defaults(new,snapshot)
            self.assertEqual(new['type'],[dict(font='serif',fontSize=78),dict(font='sans',fontSize=78)])
            self.assertEqual(new['mix'][0]['volume'],.22)
            self.assertNotIn('volume',new['mix'][1])
            pref.remember('font',None,True)
            self.assertNotIn('font',pref.preferences())
            self.assertEqual(snapshot['font'],'serif')
            with self.assertRaises(ValueError):pref.remember('font','unknown',True)
    def test_clients_are_kept_apart(self):
        with patch.object(pref,'file',self.p/'c.json'):
            pref.remember('font','serif',True)
            with self.assertRaises(ValueError):pref.remember('font','sans',False,'Shop A')
            pref.remember('font','sans',True,'Shop A');pref.remember('fontSize',70,True,' shop  a ');pref.remember('font','hindi',True,'Shop B')
            self.assertEqual(pref.preferences('Shop A'),{'font':'sans','fontSize':70})
            self.assertEqual((pref.preferences(),pref.preferences('Shop B'),pref.preferences('nobody')),({'font':'serif'},{'font':'hindi'},{}))
            pref.remember('font','serif',True,'Shop A')
            self.assertEqual(pref.preferences('Shop A')['font'],'serif')
            pref.remember(None,None,True,'Shop A')
            self.assertEqual((pref.preferences('Shop A'),pref.preferences()),({},{'font':'serif'}))
            pref.remember(None,None,True)
            self.assertEqual((pref.preferences(),pref.preferences('Shop B')),({},{'font':'hindi'}))
            with self.assertRaises(ValueError):pref.remember('font','sans',True,'../x')
    def test_audio(self):
        ops,_=r.feedback(self.t,'Make the music 30% quieter and set tick volume to 0.35')
        new=r.revise(self.t,ops,[])
        self.assertAlmostEqual(r.layers(new)['score'][1]['volume'],.182)
        self.assertEqual(r.layers(new)['tick'][1]['volume'],.35)
        self.assertEqual(new['tracks'][:-1],self.t['tracks'][:-1])
    def test_new_job_snapshot(self):
        import creator, edit
        # The person's own profile never takes part in a test.
        with patch.object(creator,'store',self.p/'creators'),patch.object(edit,'jobs',self.p),patch.object(pref,'file',self.p/'preferences.json'),patch.object(edit,'advance'):
            pref.remember('font','sans',True)
            with patch.object(sys,'argv',['edit.py','--brief','A fresh diary']):
                edit.main()
            b=r.load(next(self.p.glob('*/v001/brief.json')))
            pref.remember('font','serif',True)
            self.assertEqual(b['preferences'],{'font':'sans'})
            self.assertEqual(pref.preferences(),{'font':'serif'})
    def test_history(self):
        p=self.p/'v001';p.mkdir()
        r.save(p/'timeline.json',self.t)
        (p/'preview.mp4').write_bytes(b'original')
        h=dict(versions=dict(v001=dict(locks=['s2'],timeline=r.digest(p/'timeline.json'),preview=r.digest(p/'preview.mp4'))),assets={})
        def render(job,t,dst,*args):dst.write_bytes(json.dumps(t).encode())
        def protect(parent,candidate,out,*args):
            shutil.copyfile(candidate,out)
            return dict(output=r.digest(out))
        with patch.object(r,'validate'),patch.object(r.edit,'render',side_effect=render),patch.object(r,'protect',side_effect=protect),patch.object(r.edit,'inspect',return_value={}):
            r.change(self.p,h,'v001','remove rule',None)
            r.change(self.p,h,'v001','change the font',None)
            self.assertEqual(h['versions']['v003']['parent'],'v001')
            self.assertNotIn('rule',r.layers(r.version(self.p,h,'v002')))
            self.assertIn('rule',r.layers(r.version(self.p,h,'v003')))
            self.assertEqual(h['versions']['v003']['locks'],['s2'])
            self.assertEqual((p/'preview.mp4').read_bytes(),b'original')
            with patch.object(r.edit,'inspect',side_effect=ValueError('bad output')):
                with self.assertRaises(ValueError):r.change(self.p,h,'v003','remove rule',None)
            self.assertEqual(len(h['versions']),3)
            (p/'preview.mp4').write_bytes(b'corrupt')
            with self.assertRaises(ValueError):r.version(self.p,h,'v001')

if __name__=='__main__':unittest.main()
