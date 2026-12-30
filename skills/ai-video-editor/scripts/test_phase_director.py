"""Better pipeline, Phase 3: the director compares the plan and the film with the idea."""
import json, tempfile, unittest
from pathlib import Path
from unittest import mock
import numpy as np
from PIL import Image
import critique, director

SHADES = [0, 200, 40, 220, 225, 60]      # one flat picture for each shot. Shot 5 hardly differs from shot 4


class Director(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.job = Path(tmp.name)/'job'
        (self.job/'understanding').mkdir(parents=True)
        self.t = dict(project=dict(fps=30, durationFrames=360, width=1080, height=1920), scenes=[dict(id=f's{i+1}', startFrame=i*60, durationFrames=60) for i in range(6)],
                      tracks=[dict(kind='text', layers=[dict(id='w', sceneId='s1', text='This is how we stood', startFrame=0, durationFrames=60)])])
        self.put('timeline', self.t); self.put('brief', dict(request='an energetic film', directed=True)); self.put('state', dict(status='awaiting_storyboard_approval'))
        self.put('plan', dict(decisions=dict(treatment=[dict(title='x', oneLine='y')])))
        self.put('understanding/card', dict(ideas=[dict(idea='Two photos taken 76 seconds apart', chosen=True)], peak=dict(shot=5, what='x')))
        self.still = lambda job, t, f: Image.new('RGB', (270, 480), (SHADES[f//60],)*3)
        for m in (mock.patch.object(director.edit, 'home', Path(tmp.name)), mock.patch.object(director.storyboard, 'still', lambda *a: self.still(*a))): m.start(); self.addCleanup(m.stop)

    def put(self, name, x): (self.job/f'{name}.json').write_text(json.dumps(x), encoding='utf8')
    def reply(self, **k): return dict(judged={a: dict(dict(verdict='works', saw='x', at=[1], fix=''), **k.get(a, {})) for a in director.ASKS})

    def test_a_fact_that_never_reaches_the_viewer(self):
        self.assertEqual(director.unseen('Two photos taken 76 seconds apart', ['This is how we stood']), ['76 seconds'])
        self.assertEqual(director.unseen('Two photos taken 76 seconds apart', ['76 seconds later']), [])
        self.assertEqual(director.unseen('Two photos taken 76 seconds apart', ['since 1976']), ['76 seconds'])
        self.assertEqual(director.unseen('No number', []), [])

    def test_a_small_turn_is_counted_and_one_that_grows_is_not(self):
        out = director.look(self.job)
        found = ' '.join(director.kept(self.job)['stills']['counted'])
        self.assertIn('76 seconds', found)
        self.assertIn('8.0 s: the turn changes 0%', found)
        self.assertTrue((out/'joins-1.jpg').exists())
        self.assertNotIn('"s5"', (out/'film.json').read_text())      # seconds, never the names of shots
        self.still = lambda job, t, f: Image.new('RGB', (270, 480), (20 if f >= 280 and f < 300 else SHADES[f//60],)*3)
        r = director.turned(self.job, self.t, director.meant(self.job), lambda f: np.asarray(self.still(None, None, f)))
        self.assertEqual(r['share'], 1)

    def test_weak_needs_a_fix_and_an_answer_that_names_something(self):
        director.look(self.job)
        self.assertIn('not looked at this yet', director.tell(self.job, 'stills')[0])
        with self.assertRaisesRegex(ValueError, 'has no fix'): director.store(self.job, self.reply(peak=dict(verdict='weak')))
        director.store(self.job, self.reply(peak=dict(verdict='weak', fix='Make it larger')))
        self.assertIn('Make it larger', ' '.join(director.tell(self.job, 'stills')))
        with self.assertRaisesRegex(ValueError, 'names a shot'): director.answer(self.job, [dict(ask='peak', answer='It feels right')])
        with self.assertRaisesRegex(ValueError, 'not a weak place'): director.answer(self.job, [dict(ask='idea', answer='shot 2')])
        director.answer(self.job, [dict(ask='peak', answer='Shot 5 is meant to be quiet, they asked for it')])
        self.assertEqual(director.open_(director.kept(self.job)['stills']), [])

    def test_a_changed_plan_needs_another_look_at_most_twice(self):
        for i, n in enumerate((58, 57)):
            director.look(self.job); director.store(self.job, self.reply())
            self.t['scenes'][0]['durationFrames'] = n; self.put('timeline', self.t)
            with self.assertRaisesRegex(ValueError, 'changed since'): director.store(self.job, self.reply())
        self.assertIn('Show the storyboard now', director.tell(self.job, 'stills')[0])

    def test_a_look_counts_when_its_verdict_is_kept(self):
        for n in (58, 57, 56):
            director.look(self.job)
            self.t['scenes'][0]['durationFrames'] = n; self.put('timeline', self.t)
        self.assertIn('not looked at this yet', director.tell(self.job, 'stills')[0])      # pictures were made three times, and nobody's verdict is here

    def test_a_weak_idea_is_replaced_and_not_decorated(self):
        weak = self.reply(idea=dict(verdict='weak', saw='Nobody sees the likeness', fix='Another idea'))
        for n in (58, 57):
            director.look(self.job); director.store(self.job, weak)
            self.t['scenes'][0]['durationFrames'] = n; self.put('timeline', self.t)
        said = ' '.join(director.tell(self.job, 'stills'))
        self.assertIn('called this idea weak, and it is still the idea', said)
        self.assertIn('Nobody sees the likeness', said)
        director.look(self.job); director.store(self.job, self.reply())
        self.assertIn('called this idea weak', ' '.join(director.tell(self.job, 'stills')))       # one kinder look does not wipe it out
        self.put('understanding/card', dict(ideas=[dict(idea='Who stands beside her changes', chosen=True)], peak=dict(shot=5, what='x')))
        self.assertNotIn('called this idea weak', ' '.join(director.tell(self.job, 'stills')))

    def test_the_preview_is_not_approved_with_an_open_weak(self):
        self.assertIn('has not looked', director.left(self.job, 'h')[0])
        self.put('director', dict(preview=dict(key='h', judged=dict(peak=dict(verdict='weak', saw='x', fix='y')))))
        self.assertIn('peak: weak', director.left(self.job, 'h')[0])
        self.put('director', dict(preview=dict(key='h', judged=dict(peak=dict(verdict='weak', saw='x', fix='y', answer='shot 5')))))
        self.assertEqual(director.left(self.job, 'h'), [])
        review = dict(preview='h', oneLine='x', asked=['hook'], judged=dict(hook=dict(verdict='weak', saw='slow')), points=[])
        self.put('editorial-review', review)
        self.assertIn('calls hook weak', critique.left(self.job, 'h')[0])
        self.put('editorial-review', dict(review, answers=dict(hook='The black second at 0.5 s is wanted')))
        self.assertEqual(critique.left(self.job, 'h'), [])
        self.put('editorial-review', review); self.put('brief', dict(request='x'))       # an older job keeps the older rule
        self.assertEqual(critique.left(self.job, 'h'), [])


if __name__ == '__main__':
    unittest.main()
