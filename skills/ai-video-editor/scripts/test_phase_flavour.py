"""Their flavour: a change touches only what was named, their reference outranks the library, and nothing is saved without their words."""
import copy, unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
import directions, edit, flavour, preferences, story
import test_phase_directions as given
from test_phase_directions import set_of

CARD = dict(id='mine.png', usable=True, moods=['calm'], requests=['cinematic'], idea='i', shape=['a'], look='l', titles='t', needs='n', avoid='a', fits='yes', fitsWhy='w', sure='high')
TAKE = dict(part='colour', file='mine.png', at=0, saw='Pale colour', take='Hold colour back', set=dict(grade=dict(saturate=.5), say='Pale, like your picture'))


class Flavour(unittest.TestCase):
    base = given.Directions.setUp
    put = given.Directions.put

    def setUp(self):
        self.base()
        edit.save(self.job/'brief.json', dict(mode='guided', review=True, planOnly=False, references=[], preferences={}, raw=str(self.job/'raw'), source=str(self.job/'raw')))
        edit.save(self.job/'media.json', [])
        self.put(set_of())
        directions.offer(self.job)
        directions.choose(self.job, 1, 'The first')

    def now(self): return directions.read(self.job/'direction.json')

    def bring(self):
        im = self.job.parent/'mine.png'
        Image.new('RGB', (90, 160), '#99aabb').save(im)
        state = dict(briefHash=edit.digest(self.job/'brief.json'), manifest=edit.digest(self.job/'media.json'))
        edit.add_references(self.job, state, [im], 'Like this picture')
        self.assertEqual(state['briefHash'], edit.digest(self.job/'brief.json'))
        return state, im

    def adjust(self, words='Their words', **change): return flavour.adjust(self.job, change, words)

    def test_only_the_named_part_changes(self):
        for part in ('colour', 'pace', 'words', 'joins', 'sound'):
            old = self.now()['chosen']
            self.assertEqual(self.adjust(parts={part: 2})['changed'], [part])
            new = self.now()['chosen']
            same = lambda x: {k: v for k, v in x.items() if k not in (part, 'parts', 'films')}
            self.assertEqual(same(old), same(new), part)
            self.assertEqual({k for k in new['parts'] if new['parts'][k] != old['parts'][k]}, {part})
        self.assertEqual(self.now()['chosen']['recipe'], 'one-warm-light')

    def test_ending_and_story(self):
        old = self.now()['chosen']
        with self.assertRaisesRegex(ValueError, 'told anew'): self.adjust(parts=dict(ending=3))
        self.adjust(parts=dict(ending=3), set=dict(story=dict(idea='New')))
        new = self.now()['chosen']
        self.assertEqual((new['board'][:-1], new['board'][-1]['moment'], new['colour']), (old['board'][:-1], 'red', old['colour']))
        self.assertEqual(flavour.mixed(new['parts']), ['story from direction 1, changed by your words', 'ending from direction 3'])
        self.adjust(parts=dict(story=2))
        self.assertEqual((self.now()['chosen']['recipe'], self.now()['chosen']['colour']), ('three-lines', old['colour']))

    def test_push(self):
        with self.assertRaisesRegex(ValueError, 'Say it anew'): self.adjust(push=dict(brightness=-.1))
        old = self.now()['chosen']
        self.assertEqual(self.adjust(push=dict(brightness=-.1), set=dict(colour=dict(say='Darker')))['changed'], ['colour'])
        new = self.now()['chosen']
        self.assertAlmostEqual(new['colour']['grade']['brightness'], old['colour']['grade']['brightness']-.1)
        self.assertEqual(new['pace'], old['pace'])
        self.assertIn('limit', self.adjust(push=dict(pacing=-9), set=dict(pace=dict(say='Slow')))['limits'][0])
        with self.assertRaisesRegex(ValueError, 'already at its limit'): self.adjust(push=dict(pacing=-1), set=dict(pace=dict(say='Slow')))
        with self.assertRaisesRegex(ValueError, 'Cannot push'): self.adjust(push=dict(temperature=1))
        with self.assertRaisesRegex(ValueError, 'no such join'): self.adjust(set=dict(joins=dict(use=['explode'])))

    def test_refused_changes_leave_the_job_alone(self):
        old = (self.job/'direction.json').read_bytes()
        for words, change in ((' ', dict(parts=dict(colour=2))), ('x', {}), ('x', dict(parts=dict(colour=9))), ('No text', dict(insist=[dict(kind='noText', said='never any words')])), ('x', dict(look=['colour']))):
            with self.assertRaises(ValueError): flavour.adjust(self.job, change, words)
        self.assertEqual(old, (self.job/'direction.json').read_bytes())
        edit.save(self.job/'approvals.json', dict(storyboard={}))
        with self.assertRaisesRegex(ValueError, 'already approved'): self.adjust(parts=dict(colour=2))

    def plan(self, order=('room', 'night'), **k):
        d = self.now()
        return dict(project=dict(fps=30, durationFrames=60*len(order)), decisions=dict(dict(selects=[dict(sceneId=f's{i}', file=f'{n}.mp4', startFrame=60*i, durationFrames=60, sourceStartFrame=0) for i, n in enumerate(order)],
                    treatment=[dict(direction=dict(recipe=d['chosen']['recipe'], version=d['version']))], type=[], motion=[], joins=[], mix=[]), **k))

    def test_fixed_choices_bind_the_plan(self):
        said = 'The room must open, no text, straight cuts, leave out the wall, under 4 seconds, no music'
        self.adjust(said, set=dict(story=dict(idea='New')), insist=[dict(kind='open', moment='room', said='the room must open'), dict(kind='noText', said='no text'), dict(kind='straightCuts', said='straight cuts'), dict(kind='leave', moment='wall', said='leave out the wall'),
                                  dict(kind='atMost', seconds=4, said='under 4 seconds'), dict(kind='noMusic', said='no music')])
        d = self.now()['chosen']
        self.assertEqual((d['board'][0]['moment'], d['words']['style'], d['joins']['use']), ('room', 'none', ['cut']))
        flavour.kept(self.job, self.plan())
        for part, plan in (('does not open', self.plan(('night', 'room'))), ('has words', self.plan(type=[{}])), ('has words', self.plan(motion=[dict(strokes=[])])), ('has effects', self.plan(joins=[{}])),
                           ('wall is in', self.plan(('room', 'wall'))), ('lasts 6.0', self.plan(('room', 'night', 'red'))), ('has a song', self.plan(mix=[dict(id='song', file='a.mp3')]))):
            with self.assertRaisesRegex(ValueError, part): flavour.kept(self.job, plan)
        with self.assertRaisesRegex(ValueError, 'fixed by their words'): self.adjust(parts=dict(words=2))
        with self.assertRaisesRegex(ValueError, 'both open'): self.adjust('red opens', insist=[dict(kind='open', moment='night', said='red opens'), dict(kind='open', moment='room', said='red opens')])
        with self.assertRaisesRegex(ValueError, 'wanted and left out'): self.adjust('wall', insist=[dict(kind='use', moment='wall', said='wall')])
        old = self.now()['version']
        directions.choose(self.job, 3, 'No, the third')       # what they fixed stays
        self.assertEqual((self.now()['chosen']['board'][0]['moment'], self.now()['chosen']['words']['style'], self.now()['version']), ('room', 'none', old+1))
        self.adjust('Text is fine', lift=['noText'], parts=dict(words=2))
        self.assertEqual(self.now()['chosen']['words']['style'], 'lines')

    def test_the_directions_own_colour_is_no_departure(self):
        chosen = dict(recipe='r', title='t', idea='i', colour=dict(grade=dict(contrast=1.2)), joins=dict(use=['cut']), pace=dict(dials={}), words=dict(style='lines'), parts={}, board=[dict(moment='auto', grade={}), dict(moment='face')])
        shots = [dict(moment='auto', grade={}), dict(moment='face', grade={}), dict(moment='auto', grade=dict(contrast=1.1))]
        made = dict(decisions=dict(treatment=[], type=[], motion=[]))
        with patch.object(flavour, 'mixed', lambda p: []): flavour.carry(dict(chosen=chosen), dict(shots=shots, dials={}), made)
        self.assertEqual(made['decisions']['treatment'][0]['direction']['away'], ['shot 2 has a colour of its own', 'shot 3 has a colour of its own'])

    def test_older_plan_is_refused(self):
        plan = self.plan()
        flavour.kept(self.job, plan)
        self.adjust(parts=dict(colour=2))
        with self.assertRaisesRegex(ValueError, 'changed after'): flavour.kept(self.job, plan)

    def test_their_reference_outranks_the_library(self):
        clips = copy.deepcopy(directions.read(self.job/'media.json'))
        state, im = self.bring()
        self.assertEqual(directions.read(self.job/'media.json')[:len(clips)], clips)
        with self.assertRaisesRegex(ValueError, 'Say what was taken'): flavour.kept(self.job, self.plan())
        with self.assertRaisesRegex(ValueError, 'write its card'): self.adjust(theirs=[TAKE])
        edit.save(self.job/'understanding/reference-cards.json', [CARD])
        with self.assertRaisesRegex(ValueError, 'at must be'): self.adjust(theirs=[dict(TAKE, at=4)])
        self.adjust(theirs=[TAKE])
        self.assertEqual((self.now()['chosen']['colour']['grade']['saturate'], self.now()['chosen']['parts']['colour']), (.5, 'your reference mine.png'))
        with self.assertRaisesRegex(ValueError, 'outranks the library'): self.adjust(parts=dict(colour=2))
        self.adjust('but darker', push=dict(brightness=-.1), set=dict(colour=dict(say='Darker')))
        self.assertEqual((len(self.now()['theirs']), self.now()['chosen']['parts']['colour']), (1, 'your reference mine.png, changed by your words'))
        directions.choose(self.job, 2, 'The second then')
        self.assertEqual(self.now()['chosen']['colour']['grade']['saturate'], .5)
        self.assertEqual(flavour.influence(self.job)[0]['reference'], 'mine.png')
        flavour.kept(self.job, self.plan())
        self.adjust('Use the colour of 2 after all', parts=dict(colour=2), over=['colour'], unused={'mine.png': 'They took it back'})
        self.assertEqual((self.now()['theirs'], self.now()['chosen']['parts']['colour']), ([], 'direction 2'))
        with self.assertRaisesRegex(ValueError, 'name of its own'): edit.add_references(self.job, state, [im], 'again')
        edit.save(self.job/'approvals.json', dict(storyboard={}))
        with self.assertRaisesRegex(ValueError, 'already approved'): edit.add_references(self.job, state, [im], 'x')

    def test_a_reference_before_the_choice_must_be_used(self):
        self.bring()
        edit.save(self.job/'understanding/reference-cards.json', [CARD])
        data = set_of()
        self.assertIn('Say what was taken', ' '.join(directions.check(data, self.job, self.m, self.s)[0]))
        data['directions'][1]['theirs'] = [TAKE]
        self.assertEqual(directions.check(data, self.job, self.m, self.s)[0], [])
        self.put(data)
        self.assertIn('From your reference', (self.job/directions.offer(self.job)['file']).read_text(encoding='utf8'))

    def test_new_ones_answer_the_complaint(self):
        directions.none(self.job, 'All too gloomy')
        data = set_of()
        self.assertIn('Say in avoids', ' '.join(directions.check(data, self.job, self.m, self.s)[0]))

    def test_nothing_is_saved_without_their_words(self):
        file = self.job/'preferences.json'
        with patch.object(preferences, 'file', file):
            for words in ('', 'I love this look', 'Perfect, approved'):
                with self.assertRaisesRegex(ValueError, 'clear words'): flavour.keep(self.job, ['colour'], words)
            with self.assertRaisesRegex(ValueError, 'belongs to its clips'): flavour.keep(self.job, ['story'], 'Remember this')
            self.assertFalse(file.exists())
            b = directions.read(self.job/'brief.json')
            edit.save(self.job/'brief.json', dict(b, client='Shop A'))
            flavour.keep(self.job, ['colour'], 'Remember this look')
            self.assertEqual((preferences.preferences(), preferences.preferences('Shop A')['flavour']['source']['said']), ({}, 'Remember this look'))
            edit.save(self.job/'brief.json', dict(b, preferences=preferences.preferences('Shop A')))
            directions.choose(self.job, 2, 'Two')
            self.adjust('With my look', look=['colour'])
            self.assertEqual(self.now()['chosen']['parts']['colour'], 'your saved look')
            preferences.remember('flavour', None, True, 'Shop A')
            self.assertEqual(preferences.preferences('Shop A'), {})
            preferences.apply_defaults(dict(type=[{}], mix=[]), b['preferences'])


if __name__ == '__main__':
    unittest.main()
