"""Better pipeline, Phase 9: the storyboard that moves, and small repairs only where they were allowed."""
import json, unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
from PIL import Image
import edit, revise, storyboard
import test_phase_approval as first


def film(scenes, layers, **more):
    return dict(project=dict(width=1080, height=1920, fps=30, durationFrames=sum(s['durationFrames'] for s in scenes)), scenes=scenes, tracks=[dict(kind=k, layers=ls) for k, ls in layers.items()], **more)


def shots(*lengths, **effects):
    out, at = [], 0
    for i, n in enumerate(lengths):
        out.append(dict(id=f's{i}', startFrame=at, durationFrames=n, **effects.get(f's{i}', {})))
        at += n
    return out


def words(sid, at, **kw): return dict(dict(id=f't{sid}{at}', sceneId=sid, startFrame=at, durationFrames=60, text='a b', reveal=dict(by='word', starts=[0, 10], length=8)), **kw)


class Moving(unittest.TestCase):
    def test_a_still_film_has_no_samples(self):
        self.assertEqual(storyboard.moving(film(shots(60, 60), dict(visual=[dict(id='v', sceneId='s0', startFrame=0, durationFrames=60)]))), ([], 0))

    def test_a_sample_stays_inside_its_section_and_is_short(self):
        t = film(shots(60, 300, 300), dict(text=[words('s1', 62)], graphics=[dict(id='p', sceneId='s2', startFrame=360, durationFrames=300, shape='part', part='wall')]))
        (a, b), more = [x[:2] for x in storyboard.moving(t)[0]], storyboard.moving(t)[1]
        self.assertEqual(more, 0)
        self.assertGreaterEqual(a[0], 60)                   # not over the plain cut at 60
        self.assertEqual((b[0], b[1]-b[0]+1), (360, 120))   # an animation of ten seconds is shown for four

    def test_the_cut_with_an_effect_is_in_the_middle(self):
        t = film(shots(90, 90, s1=dict(cutEffect=dict(type='flash', before=4, after=8))), dict(visual=[]))
        (a, b, why), = storyboard.moving(t)[0]
        self.assertTrue(a < 86 and b > 98)
        self.assertEqual(why, 'a flash')

    def test_never_more_than_a_part_of_the_film(self):
        t = film(shots(*[90]*12), dict(text=[words(f's{i}', 90*i+5) for i in range(12)], graphics=[dict(id=f'd{i}', sceneId=f's{i}', startFrame=90*i+50, durationFrames=40, shape='circle', entrance=dict(preset='draw', durationFrames=20)) for i in range(12)],
                                       visual=[dict(id=f'v{i}', sceneId=f's{i}', startFrame=90*i, durationFrames=90, keyframes=dict(scale=[dict(frame=0, value=1), dict(frame=89, value=1.3)])) for i in range(12)]))
        clips, more = storyboard.moving(t)
        self.assertLessEqual(sum(b-a+1 for a, b, _ in clips), storyboard.SHARE*1080)
        self.assertLessEqual(len(clips), storyboard.MOST)
        self.assertGreater(more, 0)

    def test_the_turn_comes_first(self):
        t = film(shots(*[60]*8), dict(text=[words(f's{i}', 60*i+5) for i in range(8)]))
        plan = dict(decisions=dict(treatment=[dict(holds=dict(turn=dict(sceneId='s6'), questions=[]))]))
        self.assertTrue(any(360 <= a < 420 for a, _, _ in storyboard.moving(t, plan)[0]))
        self.assertFalse(any(360 <= a < 420 for a, _, _ in storyboard.moving(t)[0]))


class Leftovers(unittest.TestCase):
    def test_the_renderers_own_copies_go_with_the_work_folder(self):
        import subprocess, tempfile
        with tempfile.TemporaryDirectory(dir=edit.home/'workspace') as d:
            job, seen = Path(d), []
            (job/'assets').mkdir()
            def run(cmd, env=None, **k):
                seen.append(Path(env['TEMP']))
                (seen[-1]/'remotion-copies').mkdir()
                for x in edit.load(Path(cmd[2]))['pieces']:
                    for f in x['stills']: Image.new('RGB', (54, 96)).save(Path(x['out'])/f'at-{f}.png')
                return subprocess.CompletedProcess(cmd, 0, '', '')
            with patch.object(storyboard.subprocess, 'run', run): got = storyboard.drawn(job, film(shots(30, 30), dict(visual=[])), [3, 40])
            self.assertTrue(got[3].is_file() and got[40].is_file())
            self.assertEqual(sorted(p.name for p in job.iterdir()), ['assets', 'board'])
            self.assertNotEqual(seen[0], job.resolve())


class Job(first.Approval):
    """The approval job of the older tests, for a film that began after this phase."""
    def setUp(self):
        super().setUp()
        edit.save(self.job/'brief.json', dict(edit.load(self.job/'brief.json'), moving=True))
        self.state['briefHash'] = edit.digest(self.job/'brief.json')
        self.asked = []

        def drawn(job, t, frames, clips=()):
            self.asked.append((sorted(set(frames)), list(clips)))
            out = {}
            for k in [*frames, *clips]:
                out[k] = Path(job).resolve()/'board'/(f'{k}.png' if isinstance(k, int) else f'{k[0]}.mp4')
                out[k].parent.mkdir(exist_ok=True)
                Image.new('RGB', (540, 960), 'green').save(out[k]) if isinstance(k, int) else out[k].write_bytes(b'clip')
            return out
        p = patch.object(storyboard, 'drawn', drawn)
        p.start()
        self.addCleanup(p.stop)


# The older tests belong to the older file. Only the job they set up is used here.
for n in [n for n in dir(first.Approval) if n.startswith('test_')]: setattr(Job, n, None)


class Page(Job):
    def test_every_picture_comes_from_the_engine(self):
        self.put()
        with patch.object(storyboard, 'moving', lambda t, plan: ([(3, 40, 'a flash')], 2)): self.go()
        text = (self.job/'storyboard-1.html').read_text(encoding='utf8')
        self.assertEqual(len(self.asked), 1)            # the renderer starts once
        self.assertEqual((text.count('<img'), text.count('<video')), (6, 1))
        for part in ('drawn by the film engine, with 1 short moving sample.', '2 more places move too', 'Here a flash', 'id="repair"', 'at most twice'): self.assertIn(part, text)
        self.assertNotIn('no video has been rendered', text)
        self.assertEqual(edit.load(self.job/'storyboards.json')[0]['clips'][0]['why'], 'a flash')
        self.assertEqual(self.rendered, [])

    def test_an_older_job_keeps_its_page(self):
        edit.save(self.job/'brief.json', {k: v for k, v in edit.load(self.job/'brief.json').items() if k != 'moving'})
        self.state['briefHash'] = edit.digest(self.job/'brief.json')
        self.put()
        self.go()
        text = (self.job/'storyboard-1.html').read_text(encoding='utf8')
        self.assertNotIn('id="repair"', text)
        self.assertNotIn('<video', text)
        self.assertEqual(self.asked, [([], [])])


class Repairs(Job):
    def ready(self, allowed=True):
        self.put()
        self.go()
        edit.approve(self.job, self.state, 'storyboard', 'Approved', 1, allowed)
        self.go()
        self.assertEqual(self.status(), 'technical_pass')

    def fix(self, shot='a', why='the blink is gone', **trim):
        told = revise.repair(self.job, [dict(shot=shot, trim=trim or dict(tail=3), why=why)])
        self.state = edit.load(self.job/'state.json')
        return told

    def test_only_when_allowed(self):
        self.ready(False)
        with self.assertRaisesRegex(ValueError, 'not allowed'): self.fix()
        with self.assertRaisesRegex(ValueError, 'together with a storyboard'): edit.approve(self.job, self.state, 'preview', 'Yes', None, True)

    def test_twice_and_listed_and_no_new_page(self):
        self.ready()
        approved = edit.approvals(self.job)['storyboard']
        with patch.object(revise, 'compare', lambda *a: [dict(shot='b', same=True)]):
            self.fix()
            self.go()
            self.assertEqual((self.status(), self.rendered[-1][0], len(edit.load(self.job/'storyboards.json'))), ('technical_pass', 'preview-2.mp4', 1))
            self.assertEqual(edit.load(self.job/'timeline.json')['project']['durationFrames'], 87)
            self.go()                                      # asking again renders nothing new
            self.assertEqual(len(self.rendered), 2)
            self.fix('b', head=2)
            self.go()
            said = '\n'.join(revise.repairs(self.job))
        self.assertIn('Repair 1: shot 1, Red, now ends 3 frames earlier in its clip. Why: the blink is gone.', said)
        self.assertIn('Repair 2: shot 2, Blue, now starts 2 frames later in its clip.', said)
        now = edit.approvals(self.job)['storyboard']
        self.assertEqual((now['words'], now['key']), (approved['words'], approved['key']))      # what they saw and said stays on record
        self.assertTrue((self.job/'before-repair-1/plan.json').exists())
        with self.assertRaisesRegex(ValueError, 'made already'): self.fix()

    def test_only_a_few_frames(self):
        self.ready()
        for ops, why in (([dict(shot='a', trim=dict(tail=6), why='x')], 'at most 5'), ([dict(shot='a', trim=dict(tail=0), why='x')], 'at most 5'), ([dict(shot='a', trim=dict(tail=2), why=' ')], 'with why'),
                         ([dict(shot='a', remove=True, why='x')], 'trim of a shot'), ([dict(shot='a', volume=.5, why='x')], 'trim of a shot'), ([dict(shot='z', trim=dict(tail=2), why='x')], 'Unknown shot'),
                         ([], 'One change'), ([dict(shot='a', trim=dict(tail=1), why='x')]*2, 'One change'), ([dict(shot=n, trim=dict(tail=1), why='x') for n in 'abcd'], 'One change')):
            with self.assertRaisesRegex(ValueError, why): revise.repair(self.job, ops)
        self.assertEqual(edit.approvals(self.job)['storyboard']['repairs'], [])
        self.assertFalse((self.job/'before-repair-1').exists())

    def test_the_permission_covers_only_the_repair(self):
        self.ready()
        self.fix()
        self.put(20, 60)            # somebody changes more by hand after the repair
        with self.assertRaisesRegex(ValueError, 'Reopen'): self.go()

    def test_a_reopened_film_asks_again(self):
        self.ready()
        self.fix()
        with patch.object(revise, 'compare', lambda *a: []): self.go()
        edit.reopen(self.job, self.state, 'Another order please')
        self.assertEqual(len(edit.load(self.job/'approvals-past.json')[-1]['storyboard']['repairs']), 1)
        self.go()
        self.assertEqual(self.status(), 'awaiting_storyboard_approval')
        edit.approve(self.job, self.state, 'storyboard', 'Approved', 2)
        self.go()
        with self.assertRaisesRegex(ValueError, 'not allowed'): self.fix()

    def test_an_approved_preview_is_left_alone(self):
        self.ready()
        edit.approve(self.job, self.state, 'preview', 'Yes', None)
        with self.assertRaisesRegex(ValueError, 'approved'): self.fix()


del Job     # so that it is not run on its own


if __name__ == '__main__': unittest.main()
