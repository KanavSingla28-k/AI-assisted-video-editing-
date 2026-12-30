"""Anti-slop phase A3: a plan like every other film is refused twice with ways out, then the person decides. Finished films are remembered."""
import copy, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
import card, edit, learn, original
import test_phase_approval as base
import test_phase_card as cards

INK = cards.RED


def dull(n=6, join=5, text='Good times', move=True):
    """A deliberately generic plan: every clip pushes in, every join is the same dissolve, and the line fits any film."""
    clips = [dict(id=f'{i}-v', sceneId=str(i), file='red.png' if i % 2 else 'blue.png', startFrame=i*30, durationFrames=30+(10 if 0 < n-1-i and i < join else 0), keyframes=dict(scale=[dict(frame=0, value=1), dict(frame=29, value=1.05)]) if move else {}) for i in range(n)]
    return dict(project=dict(id='film', width=1080, height=1920, fps=30, durationFrames=n*30),
                decisions=dict(selects=clips, influence=[], listening=[dict(file='x')], board=[dict(id=c['sceneId'], startFrame=c['startFrame'], durationFrames=c['durationFrames']) for c in clips],
                               treatment=[dict(title='Dull', oneLine='A trip told in pretty pictures'), dict(shots=[dict(sceneId=str(i), title=f'Shot {i}', what='A painted wall in evening light', job='Shows it') for i in range(n)])],
                               joins=[dict(sceneId=str(i), type='dissolve', overlapFrames=10) for i in range(1, join+1)], layout=[], motion=[], mix=[],
                               type=[dict(id='t', sceneId='0', text=text, startFrame=0, durationFrames=20, x=100, y=100, width=800, font='heavy', fontSize=90, color=INK)]))


class Original(base.Approval):
    def setUp(self):
        super().setUp()
        self.colours()
        (self.job/'understanding').mkdir(exist_ok=True)
        c = cards.good()
        c['obvious'] = [dict(o, words='Something else', joins='cut') for o in c['obvious']]
        for i, o in enumerate(c['obvious']): o['device'] = f'device number {i}'
        edit.save(self.job/'understanding/card.json', c)
        self.here = self.job.parent.parent/'slop'
        for where, name, value in ((original, 'HERE', self.here), (learn, 'jobs', self.job.parent.parent/'none'), (learn, 'reviews', self.job.parent.parent/'none')):
            p = patch.object(where, name, value)
            p.start()
            self.addCleanup(p.stop)

    def colours(self):
        for n, c in (('red.png', (200, 30, 30)), ('blue.png', (30, 60, 200))): Image.new('RGB', (1080, 1920), c).save(self.job/'assets'/n)
        edit.save(self.job/'media.json', [dict(file=n, kind='still', role='raw', sha256=n, format={}) for n in ('red.png', 'blue.png')])
        edit.save(self.job/'brief.json', dict(edit.load(self.job/'brief.json'), original=True, request='Two walls. Dissolve at every cut please'))
        self.state.update(briefHash=edit.digest(self.job/'brief.json'), manifest=edit.digest(self.job/'media.json'))

    def film(self, *a, **k): edit.save(self.job/'plan.json', dull(*a, **k)); self.go(); return self.status()
    def rounds(self): return original.data(self.job).get('rounds', [])
    def pages(self): return len(list(self.job.glob('storyboard-*.html')))

    def test_a_generic_plan_is_refused_twice_and_then_theirs(self):
        self.assertEqual((self.film(), self.pages()), ('needs_original', 0))
        self.assertLessEqual({'M1', 'M2', 'M3', 'W1', 'R1'}, set(self.rounds()[0]['rules']))
        self.go(); self.go()
        self.assertEqual((self.status(), len(self.rounds())), ('needs_original', 1))                     # the same plan again is no second round
        self.assertEqual((self.film(text='Good vibes'), len(self.rounds())), ('needs_original', 2))
        self.assertEqual(self.film(text='Unforgettable'), 'awaiting_storyboard_approval')
        page = (self.job/'storyboard-1.html').read_text(encoding='utf8')
        for x in ('Still like many other films', 'One drawn join everywhere', 'You decide'): self.assertIn(x, page)
        # They have seen these points. A later small change does not bring them up as a refusal again.
        self.assertEqual(self.film(text='Never forget'), 'awaiting_storyboard_approval')
        self.assertEqual(self.rendered, [])
        self.approve('storyboard', version=2); self.go()
        self.assertEqual(self.status(), 'technical_pass')

    def test_a_changed_plan_passes_once_the_way_is_named(self):
        self.film()
        good = dull(join=0, text='Ask the other wall', move=False)
        for i, n in enumerate((50, 20, 60, 15, 45, 30)):          # shots of different lengths
            at = sum((50, 20, 60, 15, 45, 30)[:i])
            for x in (good['decisions']['selects'][i], good['decisions']['board'][i]): x.update(startFrame=at, durationFrames=n)
        good['project']['durationFrames'] = 220
        good['decisions']['type'].append(dict(good['decisions']['type'][0], id='u', sceneId='2', startFrame=70, durationFrames=50, text='Brick 14'))
        edit.save(self.job/'plan.json', good)
        self.go()
        self.assertEqual((self.status(), len(self.rounds())), ('needs_original', 1))
        for r in self.rounds()[0]['rules']: original.changed(self.job, r, '1')
        self.go()
        self.assertEqual((self.status(), original.section(self.job)), ('awaiting_storyboard_approval', ''))
        self.assertIn('one place where it means', original.data(self.job)['changed']['M1'])

    def test_answers(self):
        self.film()
        with self.assertRaisesRegex(ValueError, "own words"): original.keep(self.job, 'M1', because='the red wall needs it in every shot', thing='red wall', clip='red.png', at=0)
        with self.assertRaisesRegex(ValueError, 'never said'): original.keep(self.job, 'M1', said='make it cinematic')
        with self.assertRaisesRegex(ValueError, 'no clip'): original.keep(self.job, 'M2', because='the red wall comes closer like a question', thing='red wall', clip='x.png', at=0)
        with self.assertRaisesRegex(ValueError, 'name the thing'): original.keep(self.job, 'M2', because='it feels like coming closer to a question', thing='red wall', clip='red.png', at=0)
        with self.assertRaisesRegex(ValueError, 'does not stop'): original.keep(self.job, 'M7', said='Two walls')
        original.keep(self.job, 'M1', said='Dissolve at every cut')
        original.keep(self.job, 'M2', because='the red wall comes closer like a question', thing='red wall', clip='red.png', at=0)
        self.go()
        self.assertEqual({'M1', 'M2'} & {x['rule'] for x in original.data(self.job)['open']}, set())
        self.assertIn('You said: "Dissolve at every cut"', original.section(self.job).replace('&quot;', '"'))
        self.film(n=7)                          # now seven shots push in: the reason was given for six, their own words still hold
        self.assertEqual({'M1', 'M2'} & {x['rule'] for x in original.data(self.job)['open']}, {'M2'})

    def test_older_rough_and_revised_jobs_never_stop(self):
        edit.save(self.job/'brief.json', dict(edit.load(self.job/'brief.json'), original=False))
        self.state['briefHash'] = edit.digest(self.job/'brief.json')
        self.assertEqual(self.film(), 'awaiting_storyboard_approval')
        self.assertFalse(original.store(self.job).exists())
        edit.save(self.job/'brief.json', dict(edit.load(self.job/'brief.json'), original=True))
        edit.save(self.job/'revision.json', {})
        self.assertIsNone(original.waiting(self.job, {}, 'x'))

    def past(self, **k):
        t = dict(scenes=[dict(id=str(i)) for i in range(6)])
        edit.save(self.job/'plan.json', dull())
        return dict(dict(id='old', name='Old film', time='2026-01-01', client=None, clips=['other'], look=dict(lettering='heavy', colours='red', joins='dissolve', movement='push-in', device=None), skeleton=original.skeleton(self.job, t), strip=None, ways=[]), **k)

    def remembered(self, *films):
        self.here.mkdir(exist_ok=True)
        edit.save(self.here/'memory.json', list(films))

    def test_the_last_films(self):
        c = edit.load(self.job/'understanding/card.json')
        self.remembered(self.past())
        self.film()
        self.assertIn('X2', self.rounds()[0]['rules'])
        # The same clips are a version of the same film, another client's film is nobody's business, and other words are another film.
        for change in (dict(clips=['red.png', 'blue.png']), dict(client='Somebody')):
            self.remembered(self.past(**change))
            self.assertEqual(original.recent(self.job), [])
        other = self.past()
        other['skeleton'].update(idea='A dog waits at the station until the last train leaves')
        self.remembered(other)
        self.assertNotIn('X2', [x['rule'] for x in original.findings(self.job, edit.load(self.job/'timeline.json'), original.recent(self.job))])

    def test_a_way_out_can_wear_out(self):
        rule = original.rules()['M1']
        films = [dict(ways=[dict(rule='M1', way=rule['ways'][0])])]*2
        self.assertEqual([w[0] for w in original.ways(rule, films)], [2, 3, 1])
        self.assertIn('becoming a habit', original.advice(dict(rule='M1', says='x', shots=[1]), films))
        self.assertEqual([w[0] for w in original.ways(rule, films[:1])], [1, 2, 3])

    def test_what_they_called_generic_goes_with_the_rule(self):
        original.generic(self.job, 'the same dissolve again and again', 3, 'M1')
        with self.assertRaisesRegex(ValueError, 'no rule'): original.generic(self.job, 'x', rule='Z9')
        with self.assertRaisesRegex(ValueError, 'Quote'): original.generic(self.job, ' ')
        self.assertIn('They once said: "the same dissolve', original.advice(dict(rule='M1', says='x', shots=[1]), [], original.remarks()))
        self.assertEqual(original.remarks('Somebody'), [])

    def test_an_exported_film_is_remembered_once(self):
        self.film()
        edit.save(self.job/'state.json', dict(preview='preview-1.mp4', encoded='a'*64))
        with patch.object(learn, 'exported', lambda: [(self.job, [], '2026-02-01')]):
            f = original.remember()
            self.assertEqual((len(f), f[0]['name'], f[0]['look']['joins'], f[0]['skeleton']['shots']), (1, 'Dull', 'dissolve', 6))
            stamp = (self.here/'memory.json').read_bytes()
            self.assertEqual(original.remember(), f)
            self.assertEqual((self.here/'memory.json').read_bytes(), stamp)
        with patch.object(learn, 'exported', lambda: []): self.assertEqual(len(original.remember()), 1)     # its job may be deleted
        with patch.object(learn, 'exported', lambda: [(self.job, [], '2026-03-01')]): self.assertEqual([x['time'] for x in original.remember()], ['2026-03-01'])


for n in [n for n in dir(base.Approval) if n.startswith('test_')]: setattr(Original, n, None)      # those run in their own file

if __name__ == '__main__':
    unittest.main(defaultTest='Original')
