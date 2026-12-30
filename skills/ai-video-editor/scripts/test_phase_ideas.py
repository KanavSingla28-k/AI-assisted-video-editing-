"""Better pipeline phase 1: ideas come from the person, the clips and elsewhere. The library is searched for every film, and nothing is invented for them."""
import unittest
from unittest.mock import patch
import card, creator, directions, edit, ideas, learn, original, references, taste
import test_phase_approval as base
import test_phase_card as cards

BOOK = {str(i): dict(id=i, usable=i != 9, moods=['calm'], requests=['cinematic'], idea=f'Idea {i}', shape=['wall'], look='l', titles='t', needs='n', avoid='a', fits='yes', fitsWhy='w', sure='high') for i in range(1, 10)}


def good():
    c = cards.good()
    with_ = [('it opens like an eye', dict(picture='a round dent in the paint')), ('a window that waits all day', dict(film=5)), ('an echo', dict(said='the wall still smells of paint'))]
    for x, (w, f) in zip(c['ideas'], with_): x.update({'with': w, 'from': f, 'first': 'A plain red wall', 'turn': 'The wall looks back at us', 'feel': 'Even a plain wall was worth looking at', 'camera': 'Rises from the floor to the dent', 'left': 'It needs a second evening'})
    c['ideas'][0].pop('left')
    c.update(limit='One wall', tone={'is': 'playful', 'why': 'They want the walls to talk'}, pairings=[[f'wall {i}', 'a label', 'it mattered'] for i in range(12)],
             library=[dict(film=5, used=True, why='Its waiting suits the blue paint'), dict(film=1, used=False, why='It needs a train, and there is none'), dict(film=2, used=False, why='Too close to the last film')])
    return c


class Ideas(base.Approval):
    def setUp(self):
        super().setUp()
        for n, c in (('red.png', (200, 30, 30)), ('blue.png', (30, 60, 200))): cards.Image.new('RGB', (1080, 1920), c).save(self.job/'assets'/n)
        edit.save(self.job/'media.json', [dict(file=n, kind='still', role='raw', sha256=n, format={}) for n in ('red.png', 'blue.png')])
        self.brief(ideas=True, original=True, request='Two walls, make them talk')
        for where, name, value in ((references, 'cards', lambda: BOOK), (original, 'waiting', lambda *a: None)):
            p = patch.object(where, name, value)
            p.start()
            self.addCleanup(p.stop)
        (self.job/'understanding').mkdir(exist_ok=True)

    def brief(self, **k):
        edit.save(self.job/'brief.json', dict(edit.load(self.job/'brief.json'), **k))
        self.state.update(briefHash=edit.digest(self.job/'brief.json'), manifest=edit.digest(self.job/'media.json'))

    def film(self): return cards.Card.film(self)

    def ready(self, c=None):
        """A job in which they were asked, answered once, and the library was searched."""
        if not ideas.asked(self.job):
            ideas.ask(self.job, ['What is not in the clips?', 'Who should see this?'])
            ideas.answer(self.job, 1, 'The wall still smells of paint')
        ideas.look(self.job, 'calm wall')
        edit.save(card.path(self.job), c or good())
        edit.save(self.job/'plan.json', self.film())

    def bad(self, change=lambda c: None):
        c = good(); change(c)
        self.ready(c)
        return '; '.join(card.problems(self.job, self.film()))

    def test_good(self): self.assertEqual(self.bad(), '')

    def test_questions(self):
        for q in ([], ['a', 'b', 'c', 'd'], ['a', 'a'], ['x'*161]):
            with self.assertRaises(ValueError): ideas.ask(self.job, q)
        ideas.look(self.job, 'calm'); edit.save(card.path(self.job), good())
        self.assertIn('up to three short questions', '; '.join(card.problems(self.job)))
        ideas.ask(self.job, ['What is not in the clips?'])
        with self.assertRaisesRegex(ValueError, 'once'): ideas.ask(self.job, ['And what else?'])
        with self.assertRaisesRegex(ValueError, 'Quote'): ideas.answer(self.job, 1, ' ')
        # An unanswered question never stops a film. The person is told, and nothing is made up for them.
        ideas.alone(self.job, 'They skipped the question')
        self.assertIn('never said', '; '.join(card.problems(self.job)))
        c = good(); c['ideas'][2]['from'] = dict(picture='an empty corner')
        self.ready(c)
        self.assertEqual(card.problems(self.job, self.film()), [])
        self.assertIn('No answer from you is in this film. They skipped', card.section(self.job, self.film()))
        ideas.answer(self.job, 1, 'Paint smell')
        self.assertIn('paint smell', taste.spoken(self.job))
        self.assertIn('Paint smell', [w for w, _ in learn.words(self.job)])

    def test_what_is_missing_or_untrue(self):
        for change, says in ((lambda c: c['pairings'].pop(), 'write 12'), (lambda c: c['pairings'].__setitem__(1, c['pairings'][0]), 'two are the same'), (lambda c: c.pop('limit'), 'limit'), (lambda c: c.pop('tone'), 'sincere, playful or funny'), (lambda c: c['tone'].update({'is': 'cinematic'}), 'sincere, playful or funny'), (lambda c: c['ideas'][1].pop('camera'), 'what the camera does'),
                             (lambda c: c['ideas'][0].pop('with'), 'what happens to the thing'), (lambda c: c['ideas'][0].update(feel='It looks cinematic and beautiful'), 'we feel at the end'), (lambda c: c['ideas'][0].pop('turn'), 'what changes'), (lambda c: c['ideas'][0].update({'from': dict(form='a news report')}), 'asked to be funny'), (lambda c: c['ideas'][0].update({'from': dict(form='a news report', funny='make it a joke')}), 'asked to be funny'),
                             (lambda c: c['ideas'][0].update({'from': dict(said='I love walls')}), 'never said'), (lambda c: c['ideas'][0].update({'from': dict(note='n4')}), 'no n4'), (lambda c: c['ideas'][0].update({'from': {}}), 'from is one of'),
                             (lambda c: c['ideas'][1].pop('left'), 'say in left'), (lambda c: c.update(brought='make them sing'), 'never said'), (lambda c: c['ideas'][0].update(clip='green.png'), 'no clip green.png')):
            self.assertIn(says, self.bad(change))

    def test_a_sincere_film_starts_from_people_and_not_from_pairings(self):
        def calm(c, keep=()):
            c['tone'] = {'is': 'sincere', 'why': 'They said goodbye to their sister'}
            for k in {'pairings', 'limit'}-set(keep): c.pop(k)
        self.assertEqual(self.bad(calm), '')
        self.assertNotIn('The one limit', card.section(self.job, self.film()))
        self.assertIn('about somebody', ideas.advice(card.read(card.path(self.job)))[0])
        self.assertIn('write 12', self.bad(lambda c: (calm(c, ['pairings']), c['pairings'].pop())))      # what is written has to be whole
        self.assertIn('limit', self.bad(lambda c: (calm(c), c.update(limit=''))))
        self.assertIn('write 12', self.bad(lambda c: c.pop('pairings')))                                 # a playful film still needs them

    def test_the_library_is_for_every_film(self):
        self.brief(profile=dict(version=1, traits=[], moods={}, love=[7, 9], no=[1]))
        found, love = ideas.look(self.job, 'calm wall')
        self.assertEqual((found[0]['id'], love), (7, {7, 9}))                    # loved first, a card that cannot be used never
        self.assertFalse({1, 9} & {c['id'] for c in found})
        self.assertNotIn(1, edit.load(self.job/'understanding/library.json')['shown'])
        self.brief(profile=None)
        self.assertIn('was not looked at', self.bad(lambda c: c['library'][1].update(film=99)))
        self.assertIn('at least 3', self.bad(lambda c: c['library'].pop()))
        self.assertIn('must be the ones the ideas name', self.bad(lambda c: c['library'][0].update(used=False)))
        self.assertIn('and why', self.bad(lambda c: c['library'][1].update(why='no')))
        (self.job/'understanding/library.json').unlink()
        self.assertIn('search the library', '; '.join(ideas.problems(self.job, good())))
        # Refusing every card is a real answer.
        def none(c):
            c['library'][0]['used'] = False
            c['ideas'][1]['from'] = dict(form='a waiting room', funny='make them talk')
        self.assertEqual(self.bad(none), '')

    def test_older_jobs_keep_the_older_card(self):
        self.brief(ideas=False)
        edit.save(card.path(self.job), cards.good())
        self.assertEqual(card.problems(self.job, self.film()), [])
        edit.save(card.path(self.job), good())
        self.assertIn('may hold only', '; '.join(card.problems(self.job)))
        self.assertEqual(ideas.turned_down(self.job, 'no'), [])

    def test_an_idea_is_judged_by_meaning(self):
        self.brief(directions=True)
        self.assertEqual(directions.waiting(self.job, True), 'offer')
        c = good(); edit.save(card.path(self.job), c)
        self.assertEqual(directions.waiting(self.job, True), 'offer')
        edit.save(card.path(self.job), dict(c, brought='make them talk'))
        self.assertIsNone(directions.waiting(self.job, True))
        edit.save(card.path(self.job), dict(c, brought='a wall that sings'))      # words they never said open no door
        self.assertEqual(directions.waiting(self.job, True), 'offer')

    def test_whole_path_and_the_notebook(self):
        with self.assertRaisesRegex(ValueError, 'film card'):
            edit.save(self.job/'plan.json', self.film()); self.go()
        self.ready(); self.go()
        self.assertEqual((self.status(), self.rendered), ('awaiting_storyboard_approval', []))
        page = (self.job/'storyboard-1.html').read_text(encoding='utf8')
        for x in ('Where it comes from', 'opens like an eye', 'First: A plain red wall', 'The camera: Rises from the floor', 'Even a plain wall', 'One wall', 'The wall still smells of paint', '8 ideas looked at'): self.assertIn(x, page)
        self.assertEqual(ideas.notes(creator.folder()), [])
        self.approve('storyboard', version=1)
        kept = ideas.unused(creator.folder())
        self.assertEqual([(x['kind'], x['why']) for x in kept], [('idea', 'It needs a second evening')]*2)
        ideas.away(self.job)                                     # a second approval writes nothing twice
        self.assertEqual(len(ideas.notes(creator.folder())), 2)

    def test_a_thought_becomes_an_idea(self):
        n = ideas.note(creator.folder(), 'My father winds his watch twice')
        self.assertEqual(ideas.note(creator.folder(), 'my father winds his watch twice.'), n)
        self.assertEqual(self.bad(lambda c: c['ideas'][0].update({'from': dict(note=n)})), '')
        ideas.away(self.job)
        self.assertNotIn(n, [x['id'] for x in ideas.unused(creator.folder())])
        self.assertEqual(ideas.notes(creator.folder('Somebody')), [])

    def test_the_page_shows_the_three_ideas(self):
        m = dict(moments=[dict(id=k, file=k+'.png', start=0, end=2, peak=1, what=k) for k in ('red', 'blue')])
        s = dict(clips=[dict(file=k+'.png', seconds=3) for k in ('red', 'blue')])
        look = directions.look(cards.Image.new('RGB', (90, 160), 'red'))
        b = lambda *ms: [dict(moment=x, at=i*.3, beat='b', see='s') for i, x in enumerate(ms)]
        three = [('one-warm-light', b('red', 'blue', 'red')), ('three-lines', b('blue', 'red', 'blue')), ('song-poster', b('red', 'blue', 'red', 'blue'))]
        data = dict(directions=[dict(card=i, recipe=r, title=f'Way {i}', idea='i', why='w', onlyHere=f'h{i}', board=x) for i, (r, x) in enumerate(three, 1)])
        data['directions'][1]['surprise'] = True
        self.ready()
        with patch.object(directions, 'measure', lambda *a: {}), patch.object(directions, 'folder', lambda job: (m, s)), patch.object(directions, 'draw', lambda *a: 'data:,'), patch.object(directions, 'sources', lambda i: []), patch.object(directions, 'unlike', lambda *a: ['colour', 'pace', 'words']):
            # What a recipe asks of the clips does not matter here. It lends a form, and the idea is on the card.
            self.assertEqual(directions.check(data, self.job, m, s)[0], [])
            data['directions'][2]['card'] = 1
            self.assertIn('names another idea', ' '.join(directions.check(data, self.job, m, s)[0]))
            data['directions'][2]['card'] = 3
            p = self.job/'understanding/directions.json'
            edit.save(p, data)
            page = (self.job/directions.offer(self.job)['file']).read_text(encoding='utf8')
            for x in ('What it grows from', 'opens like an eye', 'an idea from the reference library'): self.assertIn(x, page)
            directions.choose(self.job, 2, 'The second one')
            self.assertEqual([bool(x.get('chosen')) for x in edit.load(card.path(self.job))['ideas']], [False, True, False])
            self.assertEqual(ideas.problems(self.job, edit.load(card.path(self.job)), True), [])
            c = edit.load(card.path(self.job)); c['ideas'][0]['chosen'] = True; del c['ideas'][1]['chosen']
            self.assertIn('they chose idea 2', '; '.join(ideas.problems(self.job, c, True)))
            directions.none(self.job, 'All too gloomy')
        self.assertIn('turned this one down', '; '.join(ideas.problems(self.job, good())))
        self.assertEqual({x['why'] for x in ideas.unused(creator.folder())}, {'They said: "All too gloomy"'})

    def test_the_signature_is_theirs(self):
        at = creator.folder(); at.mkdir(parents=True)
        creator.start(at, 'Yes, make my profile')
        p = lambda: creator.load(at)
        with self.assertRaises(ValueError): creator.sign(at, p(), 'Small things', ['music'])
        creator.commit(at, p(), 'First')
        creator.sign(at, p(), 'Small things get a grand entrance', ['lettering'])
        self.assertEqual(p()['version'], 2)
        md = (at/'voice.md').read_text(encoding='utf8')
        self.assertIn('## Your signature\n\n- Small things get a grand entrance *(may stay the same: lettering)*', md)
        (at/'voice.md').write_text(md.replace('grand', 'solemn'), encoding='utf8', newline='\n')
        self.assertEqual(p()['signature'], dict(words='Small things get a solemn entrance', keep=['lettering']))
        self.assertEqual(p()['traits'], [])                     # it never turns into a habit
        creator.undo(at, p(), 1, 'Go back')
        self.assertIsNone(p().get('signature'))

    def test_the_signature_is_no_likeness(self):
        a = dict(idea='Small things get a grand entrance at the door', opening='a wall in rain', ending='x', shots=5, things=['a', 'b'])
        b = dict(idea='Small things get a grand entrance by boat', opening='one lamp alone', ending='y', shots=9, things=['c', 'd'])
        self.assertEqual(original.alike(a, b), ['idea'])
        self.assertEqual(original.alike(a, b, 'Small things get a grand entrance'), [])

    def test_a_funny_film_is_asked_for_a_form(self):
        c = good(); c['tone'] = {'is': 'funny', 'why': 'They want people to laugh'}
        self.ready(c)
        self.assertEqual(card.problems(self.job, self.film()), [])          # it asks and never refuses
        self.assertIn('gives every clip a job', ideas.advice(c)[0])
        c['ideas'][0]['from'] = dict(form='a safety talk', funny='make them talk')
        self.ready(c)
        self.assertEqual((ideas.advice(c), card.problems(self.job, self.film())), ([], []))
        self.assertEqual(ideas.advice(good()), [])                          # playful and sincere films are left alone


for n in [n for n in dir(base.Approval) if n.startswith('test_')]: setattr(Ideas, n, None)      # those run in their own file

if __name__ == '__main__':
    unittest.main(defaultTest='Ideas')
