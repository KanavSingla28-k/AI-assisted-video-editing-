"""Better pipeline, Phase 8: openings and suggested joins."""
import json, subprocess, tempfile, unittest
from pathlib import Path
import numpy as np
from PIL import Image
import edit, effects, intake, seams, slop
import test_phase_masks as base
from runtime_paths import ff
from test_phase_masks import P, decisions


class Joins(base.Folder):
    def ask(self, **kw): return dict(dict(sceneId='b', type='open', reason='it turns', seconds=.5), **kw)

    def test_an_opening_moves_no_cut(self):
        d, made = effects.opened(decisions(joins=[self.ask()]), self.assets, self.job/'assets', P)
        l = d['layout'][0]
        self.assertEqual((l['file'], l['sourceStartFrame'], l['startFrame'], l['durationFrames'], made, d['joins']), ('red.mp4', 30, 30, 15, {}, []))
        self.assertEqual(self.film(d)['project']['durationFrames'], 60)
        self.assertEqual(slop.joins(self.film(d)), ['open'])

    def test_the_last_frame_is_held_when_the_clip_is_over(self):
        d = decisions(joins=[self.ask(way='edge')])
        d['selects'][0]['sourceStartFrame'] = 28
        d, made = effects.opened(d, self.assets, self.job/'assets', P)
        self.assertEqual(d['layout'][0]['file'], next(iter(made)))
        self.assertGreater(np.asarray(Image.open(self.job/'assets'/next(iter(made))).convert('RGB'))[..., 0].mean(), 200)
        self.assets.update(made)
        self.film(d)

    def test_refused_openings(self):
        for kw, words in ((dict(way='star'), 'way'), (dict(at=[2, 0]), 'at'), (dict(seconds=1), 'too short'), (dict(reason=''), 'why'), (dict(sceneId='a'), 'first shot'), (dict(colour=1), 'colour')):
            with self.assertRaisesRegex(ValueError, words): effects.opened(decisions(joins=[self.ask(**kw)]), self.assets, self.job/'assets', P)

    def test_a_clip_that_runs_on_has_nothing_to_open(self):
        d = decisions(joins=[self.ask()])
        d['selects'][1].update(file='red.mp4', sourceStartFrame=30)
        with self.assertRaisesRegex(ValueError, 'runs on'): effects.opened(d, self.assets, self.job/'assets', P)

    def test_a_circle_needs_a_thing_to_open_from(self):
        t = self.film(decisions())
        kinds = lambda at: [w[0] for w in seams.variants(t, dict(decisions=dict(treatment=[])), 'b', dict(self.assets), self.job/'assets', at)[0]]
        self.assertNotIn('circle', kinds(None))
        self.assertIn('circle', kinds([.3, .4]))

    def test_the_plain_cut_is_always_among_them(self):
        t = self.film(decisions())
        t['scenes'][1]['cutEffect'] = dict(type='fade', before=8, after=8)
        for film in (self.film(decisions()), t):
            ways, no = seams.variants(film, dict(decisions=dict(treatment=[])), 'b', dict(self.assets), self.job/'assets')
            self.assertEqual(ways[0][0], 'cut')
            self.assertNotIn('cutEffect', ways[0][1]['board'][1])
            self.assertLessEqual(len(ways), 4)
            self.assertTrue(any(x.startswith('whip') for x in no))       # two still pictures give a whip pan nothing to follow
        self.assertEqual(ways[1][0], 'now')
        t['scenes'][1]['transitionIn'] = dict(type='dissolve', overlapFrames=8)
        with self.assertRaisesRegex(ValueError, 'over both shots'): seams.variants(t, dict(decisions={}), 'b', {}, None)

    def test_where_the_story_turns(self):
        scenes = [dict(id=x) for x in 'abcde']
        q = lambda s: dict(ask='who?', sceneId='a', at=0, paid=dict(sceneId=s, at=0))
        self.assertEqual(seams.turns(dict(questions=[q('d'), q('a'), q('e')], turn=dict(sceneId='c', at=0)), scenes)[0], 'c')
        self.assertLessEqual(len(seams.turns(dict(questions=[q(x) for x in 'bcde']), scenes)), 3)
        self.assertEqual(seams.turns(None, scenes), [])

    def test_samples_of_a_whole_film(self):
        """One video for the cut, with every letter in turn and the sound of the preview."""
        subprocess.run([str(ff), '-v', 'error', '-y', '-f', 'lavfi', '-i', 'color=red:s=540x960:r=30:d=2', '-f', 'lavfi', '-i', 'sine=d=2', '-pix_fmt', 'yuv420p', str(self.job/'preview-1.mp4')], check=True)
        edit.save(self.job/'timeline.json', self.film(decisions())); edit.save(self.job/'plan.json', dict(decisions=dict(treatment=[])))
        edit.save(self.job/'media.json', list(self.assets.values())); edit.save(self.job/'sources.json', {n: m['file'] for n, m in self.assets.items()})
        before = intake.digest(self.job/'timeline.json')
        x = seams.show(self.job, ['b'])[0]
        self.assertEqual([o['letter'] for o in x['options']], list('ABCD'[:len(x['options'])]))
        info = json.loads(intake.ffprobe(self.job/'seams/b.mp4', '-show_streams', '-of', 'json'))['streams']
        self.assertEqual({s['codec_type'] for s in info}, {'video', 'audio'})
        self.assertAlmostEqual(float(info[0]['duration']), 2*len(x['options']), delta=.2)
        self.assertEqual(intake.digest(self.job/'timeline.json'), before)

    def test_a_choice_is_written_in_their_words(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d)/'seams').mkdir()
            edit.save(Path(d)/'seams/seams.json', dict(cuts=[dict(cut='b', options=[dict(letter='A', kind='cut', effect=None), dict(letter='B', kind='circle', effect=dict(type='open', way='circle'))])]))
            self.assertIn('plain cut', seams.choose(Path(d), 'b', 'a', 'keep it simple'))
            self.assertIn('"way": "circle"', seams.choose(Path(d), 'b', 'B', 'this one'))
            self.assertEqual(edit.load(Path(d)/'seams/seams.json')['cuts'][0]['chosen']['words'], 'this one')
            with self.assertRaisesRegex(ValueError, 'No such'): seams.choose(Path(d), 'b', 'D', 'x')
            with self.assertRaisesRegex(ValueError, 'own words'): seams.choose(Path(d), 'b', 'A', ' ')


if __name__ == '__main__': unittest.main()
