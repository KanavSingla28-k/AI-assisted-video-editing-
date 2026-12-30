"""Anti-slop phase A2: a film is told apart from the obvious one before it is planned, with things that are really in the clips."""
import unittest
from PIL import Image
import card, edit
import test_phase_approval as base

RED, BLUE = '#c02020', '#2040c0'


def good():
    odd = lambda c, w='Good times': dict(chance=c, opening='the red wall', ending='the blue wall', words=w, device='slow zoom', joins='dissolve')
    return dict(obvious=[odd(.4), odd(.2, 'Forever'), odd(.1, ''), odd(.1, 'What a day'), odd(.05, 'Two walls')],
                ideas=[dict(idea='The red wall asks and nobody answers', thing='red wall', clip='red.png', at=0, chosen=True), dict(idea='The blue paint runs into the next picture', thing='blue paint', clip='blue.png', at=0),
                       dict(idea='The corner turns one room into two', thing='corner', clip='red.png', at=0)],
                made=dict(what='A brick drawn loose from the wall', thing='red wall', clip='red.png', at=0, shots=[1], rests='The second wall has to stay whole'),
                sources=dict(colours={RED: dict(thing='red wall', clip='red.png', at=0)}, fonts=dict(heavy=dict(subject='Painted like the numbers on a building')), place=dict(subject='On the wall, where a sign would hang')),
                movement=dict(way='One brick slides out', means='The wall gives way'), peak=dict(shot=1, what='the brick falls'), ends='It opens on a wall that asks and ends on a wall that answers')


class Card(base.Approval):
    def setUp(self):
        super().setUp()
        for n, c in (('red.png', (200, 30, 30)), ('blue.png', (30, 60, 200))): Image.new('RGB', (108, 192), c).save(self.job/'assets'/n)
        edit.save(self.job/'media.json', [dict(file=n, kind='still', format={}) for n in ('red.png', 'blue.png')])
        edit.save(self.job/'brief.json', dict(edit.load(self.job/'brief.json'), original=True, request='Two walls, make them talk'))
        self.state.update(briefHash=edit.digest(self.job/'brief.json'), manifest=edit.digest(self.job/'media.json'))

    def film(self, **k):
        p = base.plan()
        p['decisions']['type'] = [dict(dict(id='t', sceneId='a', text='Hello', startFrame=0, durationFrames=20, x=100, y=100, width=800, font='heavy', fontSize=90, color=RED), **k)]
        return p

    def write(self, c=None, plan=None):
        (self.job/'understanding').mkdir(exist_ok=True)
        edit.save(self.job/'understanding/card.json', c or good())
        edit.save(self.job/'plan.json', plan or self.film())

    def bad(self, c=None, plan=None):
        self.write(c, plan)
        return '; '.join(card.problems(self.job, plan or self.film()))

    def test_no_storyboard_without_a_card(self):
        self.write()
        (self.job/'understanding/card.json').unlink()
        with self.assertRaisesRegex(ValueError, 'film card'): self.go()
        self.assertEqual(list(self.job.glob('storyboard-*')), [])
        self.write()
        self.go()
        self.assertEqual(self.status(), 'awaiting_storyboard_approval')
        page = (self.job/'storyboard-1.html').read_text(encoding='utf8')
        for x in ('What makes this one yours', 'A brick drawn loose', 'The film anybody would get', 'The wall gives way'): self.assertIn(x, page)
        self.go()
        self.assertEqual(len(edit.load(self.job/'storyboards.json')), 1)
        # What the person reads changed, so they get a new page.
        c = good(); c['movement']['means'] = 'The wall opens like a drawer'
        self.write(c); self.go()
        self.assertEqual(len(edit.load(self.job/'storyboards.json')), 2)
        self.approve('storyboard', version=2); self.go()
        self.assertEqual(self.status(), 'technical_pass')

    def test_older_jobs_and_revisions_are_left_alone(self):
        self.write(dict(nonsense=1))
        with self.assertRaises(ValueError): card.kept(self.job, self.film())
        edit.save(self.job/'revision.json', {})
        card.kept(self.job, self.film())
        edit.save(self.job/'brief.json', dict(mode='guided'))
        self.assertEqual(card.section(self.job, self.film()), '')
        card.kept(self.job, self.film())

    def test_good_card(self): self.assertEqual(self.bad(), '')

    def test_things_must_be_real(self):
        for change, says in ((lambda c: c['ideas'][0].update(clip='green.png'), 'no clip green.png'), (lambda c: c['ideas'][0].update(idea='A feeling grows'), 'must name the thing'), (lambda c: c['ideas'].pop(), 'three ideas'),
                             (lambda c: c['ideas'][1].update(chosen=True), 'one idea'), (lambda c: c['obvious'].pop(), 'five films'), (lambda c: c['obvious'].__setitem__(1, c['obvious'][0]), 'are the same'),
                             (lambda c: c['made'].update(shots=[]), 'shots lists'), (lambda c: c.__setitem__('made', dict(none='It looks cinematic')), 'real reason'), (lambda c: c.update(extra=1), 'only')):
            c = good(); change(c)
            self.assertIn(says, self.bad(c))
        edit.save(self.job/'media.json', [dict(file='red.png', kind='video', format=dict(duration='4')), dict(file='blue.png', kind='still', format={})])
        c = good(); c['ideas'][0]['at'] = 9
        self.assertIn('no second 9', self.bad(c))

    def test_sources(self):
        c = good(); c['sources']['colours'][RED] = dict(thing='blue paint', clip='blue.png', at=0)
        self.assertIn('not in blue.png', self.bad(c))
        c = good(); c['sources']['fonts']['heavy'] = dict(subject='It looks cinematic and modern')
        self.assertIn('is praise', self.bad(c))
        c = good(); c['sources']['fonts']['heavy'] = dict(said='make them talk')
        self.assertEqual(self.bad(c), '')
        c['sources']['fonts']['heavy'] = dict(said='use a bold font')
        self.assertIn('never said', self.bad(c))

    def test_the_plan_keeps_to_the_card(self):
        self.assertIn('no source', self.bad(plan=self.film(color='#ffffff')))
        self.assertIn('typeface serif', self.bad(plan=self.film(font='serif')))
        p = self.film(); del p['decisions']['type'][0]['font'], p['decisions']['type'][0]['color']
        self.assertIn('the program would choose', self.bad(plan=p))
        self.assertIn('only a plain clip', self.bad(plan=base.plan()))
        c = good(); c['made']['shots'] = [1, 3]
        self.assertIn('has 2 shots', self.bad(c))
        c = good(); c['peak']['shot'] = 9
        self.assertIn('no shot 9', self.bad(c))

    def test_the_same_thing_in_every_shot(self):
        clips = [dict(id=f'{i}-v', sceneId=str(i), file='red.png', startFrame=i*30, durationFrames=30) for i in range(5)]
        p = dict(project=dict(width=1080), decisions=dict(board=[dict(id=c['sceneId'], startFrame=c['startFrame'], durationFrames=30) for c in clips], selects=clips, joins=[], motion=[], type=self.film(durationFrames=150)['decisions']['type']))
        c = good(); c['made']['shots'] = [1, 2, 3, 4]
        self.assertIn('nothing new', self.bad(c, p))
        c['made']['shots'] = [1, 3, 5]
        self.assertEqual(card.against(c, p, self.job), [])

    def test_the_obvious_film(self):
        p = self.film(text='Good times')
        p['decisions']['board'][0]['id'], p['decisions']['board'][1]['id'] = 's1-red', 's2-blue'
        c = good(); c['obvious'][0].update(opening='red', ending='blue')
        self.assertEqual(card.shares(c['obvious'][0], p, c, self.job), ['opening', 'ending', 'words'])
        self.assertIn('the obvious film 1', '; '.join(card.against(c, p, self.job)))
        p['decisions']['type'][0]['text'] = 'Ask the other wall'
        self.assertNotIn('obvious', '; '.join(card.against(c, p, self.job)))
        c['obvious'][0]['joins'] = 'cut'                          # straight cuts are never held against a film
        self.assertNotIn('joins', card.shares(c['obvious'][0], p, c, self.job))

    def test_colours_in_a_frame(self):
        got = card.frame(self.job/'assets/red.png', 0, True)
        self.assertTrue(card.there('#e05050', got)); self.assertFalse(card.there(BLUE, got)); self.assertFalse(card.there('#ffffff', got))
        self.assertEqual(len(card.colours(got)), 1)


for n in [n for n in dir(base.Approval) if n.startswith('test_')]: setattr(Card, n, None)      # those run in their own file

if __name__ == '__main__':
    unittest.main(defaultTest='Card')
