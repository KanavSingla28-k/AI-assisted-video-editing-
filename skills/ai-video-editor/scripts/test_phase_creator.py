"""The creator's profile: guesses stay guesses, every line has evidence, their own edits win, and any change can be undone."""
import json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
import creator, deliver, edit, media_guard
import test_phase_approval as approval

CARD = dict(id='r1', usable=True, moods=['calm'], requests=['cinematic'], idea='i', shape=['a'], look='l', titles='t', needs='n', avoid='a', fits='yes', fitsWhy='w', sure='high')
SEEN = dict(area='pace', text='Lets a gesture finish', seen=[dict(ref='r1', at=0, saw='A still wall')])
SAID = dict(area='joins', text='Flashes', kind='avoid', said=['no flashes'])


class Creator(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=edit.home/'workspace')
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        p = patch.object(creator, 'store', self.tmp/'creators')
        p.start()
        self.addCleanup(p.stop)
        self.base = creator.folder()
        self.base.mkdir(parents=True)
        self.pic = self.tmp/'wall.png'
        Image.new('RGB', (90, 160), '#99aabb').save(self.pic)
        creator.start(self.base, 'Yes, make my profile', automatic=True)
        creator.add(self.base, self.p(), [self.pic], 'I love how still it is, and no flashes')

    def p(self): return creator.load(self.base)
    def level(self): return {t['text']: t['level'] for t in self.p()['traits']}
    def md(self): return (self.base/'voice.md').read_text(encoding='utf8')

    def draft(self, *traits, **more):
        edit.save(self.base/'draft.json', dict(dict(cards=[CARD], traits=list(traits)), **more))
        return creator.draft(self.base, self.p())

    def refuse(self, words, *traits, **more):
        with self.assertRaisesRegex(ValueError, words): self.draft(*traits, **more)

    def test_a_draft_is_only_guesses(self):
        out = self.draft(SEEN, SAID, ideas=[dict(film=453, why='Also still')])
        self.assertEqual(set(self.level().values()), {'hint'})
        self.assertIn('no flashes', out.read_text(encoding='utf8'))
        self.assertIn('data-id=\'idea 453\'', out.read_text(encoding='utf8'))
        self.assertLess(self.md().index('Still learning'), self.md().index('Lets a gesture finish'))
        self.assertFalse((self.base/'draft.json').exists())

    def test_every_claim_needs_evidence(self):
        self.refuse('needs something seen', dict(area='pace', text='Slow'))
        self.refuse('never said', dict(SAID, said=['I hate dissolves']))
        self.refuse('never said', dict(SAID, said=['no flash']))      # part of a word is not a quote
        self.refuse('runs from 0', dict(SEEN, seen=[dict(ref='r1', at=9, saw='x')]))
        self.refuse('no reference called', dict(SEEN, seen=[dict(ref='r7', at=0, saw='x')]))
        self.refuse('outside what the editor', dict(SEEN, part='colour', set=dict(grade=dict(contrast=4))))
        self.refuse('has no card', SEEN, cards=[])
        self.refuse('no usable card', SEEN, ideas=[dict(film=999999, why='x')])
        self.assertEqual(self.p()['version'], 0)

    def test_answers(self):
        self.draft(SEEN, SAID, dict(SEEN, text='Pale colour', area='colour', part='colour', set=dict(grade=dict(saturate=.6))), ideas=[dict(film=453, why='x')])
        before = self.p()
        for bad in ('t1: maybe', 't9: always', 'hello', 't1: always\nt1: not me', '', 'idea 12: love'):
            with self.assertRaises(ValueError): creator.answer(self.base, self.p(), bad)
        self.assertEqual(self.p(), before)
        creator.answer(self.base, self.p(), 'My answers on the profile\nt1: always - Let every gesture finish\nt2: always\nt3: not me\nidea 453: love\nadd never: Stock music')
        self.assertEqual(self.level(), {'Let every gesture finish': 'rule', 'Flashes': 'rule', 'Stock music': 'rule'})
        self.assertEqual(self.p()['ideas']['love'], [453])
        self.assertIn('- **Never:** Flashes', self.md())
        self.refuse('already said this is not them', dict(SEEN, text='pale colour'))
        self.refuse('only evidence', dict(SEEN, id='t1'))
        self.draft(dict(id='t1', said=['how still it is']))
        self.assertEqual(self.p()['traits'][0]['said'], ['how still it is'])
        self.assertEqual(self.level()['Flashes'], 'rule')       # a new draft leaves answered traits alone

    def test_long_answers_become_clear_traits(self):
        long = 'Holding still is good, but '+'what I really want is that every picture says something, '*3+'and add a click'
        self.draft(SEEN, SAID)
        creator.answer(self.base, self.p(), f't1: usually - {long}\nt2: not me - Flashes are fine, and I want swooshes under them')
        self.refuse('only evidence', dict(id='t1', text='x'*200))
        self.refuse('is not in their answer', dict(area='sound', text='Clicks', said=['I want swooshes'], **{'from': 't1'}))
        self.refuse('from needs', dict(area='sound', text='Clicks', said=['add a click'], **{'from': 't7'}))
        out = self.draft(dict(id='t1', text='Every picture says something', area='story'), dict(area='sound', text='Swooshes under a flash', said=['I want swooshes under them'], **{'from': 't2'}))
        self.assertEqual(out.name, 'voice.md')      # nothing is left to ask
        self.assertEqual(self.level(), {'Every picture says something': 'habit', 'Swooshes under a flash': 'habit'})
        self.assertEqual(self.p()['traits'][0]['said'], [long])
        self.refuse('only evidence', dict(id='t1', text='Something else'))

    def test_a_new_draft_replaces_only_unanswered_guesses(self):
        self.draft(SEEN, SAID)
        creator.answer(self.base, self.p(), 't2: usually')
        self.draft(dict(SEEN, text='Holds on faces'))
        self.assertEqual(self.level(), {'Flashes': 'habit', 'Holds on faces': 'hint'})

    def test_their_own_edit_wins(self):
        self.draft(SEEN, SAID)
        text = self.md().replace('**Maybe:** Lets a gesture finish', '**Always:** Lets a smile finish').replace('## Learned from', '- Black bars\n\n## Learned from').replace('## Your own notes', '## Your own notes\n\nAsk me about the sea.\n')
        text = '\n'.join(x for x in text.split('\n') if 'Flashes' not in x)
        (self.base/'voice.md').write_text('\ufeff'+text, encoding='utf8', newline='\r\n')       # as Notepad may save it
        p = self.p()
        self.assertEqual({t['text']: t['level'] for t in p['traits']}, {'Lets a smile finish': 'rule', 'Black bars': 'hint'})
        self.assertEqual([x['text'] for x in p['dropped']], ['Flashes'])
        self.assertIn('Ask me about the sea.', self.md())
        self.assertEqual(p['version'], self.p()['version'])      # taken once
        creator.undo(self.base, p, None, 'Undo that')
        self.assertEqual(self.level(), {'Lets a gesture finish': 'hint', 'Flashes': 'hint'})
        self.assertEqual([x['kind'] for x in creator.told(self.base)][-2:], ['edited voice.md', 'undone'])

    def test_reading_back_changes_nothing(self):
        self.draft(SEEN, dict(SAID, when=['travel']), dict(SAID, text='Zooms'), cannot=[dict(text='Warmer', why='no such control')], ideas=[dict(film=453, why='x')])
        creator.answer(self.base, self.p(), 't2: usually\nt3: always\nidea 453: love\nadd: End quietly')
        p = self.p()
        was = json.dumps(p, sort_keys=True)
        lines = self.md().splitlines()
        self.assertEqual(creator.take(p, lines, lines), [])
        self.assertEqual(json.dumps(p, sort_keys=True), was)

    def test_people_are_kept_apart(self):
        a, b = creator.folder('Shop A'), creator.folder('Shop. A')
        self.assertEqual((a == creator.folder('shop  a'), a == b, a == self.base), (True, False, False))
        a.mkdir(parents=True)
        creator.start(a, 'Yes', 'Shop A')
        self.assertEqual((creator.load(a)['references'], creator.load(a)['automatic']), ([], False))
        with self.assertRaisesRegex(ValueError, 'exists already'): creator.start(a, 'Again')

    def test_the_same_file_twice(self):
        creator.add(self.base, self.p(), [self.pic], 'And the blue')
        self.assertEqual([len(r['words']) for r in self.p()['references']], [2])
        with self.assertRaisesRegex(ValueError, 'not a video'): creator.add(self.base, self.p(), [self.tmp/'none.mp4'], 'x')

    def test_guard(self):
        with patch.object(media_guard, 'root', self.tmp):
            at = lambda n: media_guard.owned(self.tmp/'workspace/creators/me'/n)
            self.assertEqual((at('voice.md'), at('profile.json'), at('draft.json')), (True, True, False))


class Notes(unittest.TestCase):
    """Their words between two storyboards are kept."""
    setUp, put, go = approval.Approval.setUp, approval.Approval.put, approval.Approval.go

    def test_words_between_storyboards(self):
        self.put()
        self.go()
        edit.note(self.job, self.state, 'Slower please')
        self.put(first=45)
        self.go()
        edit.note(self.job, self.state, 'Better')
        self.assertEqual([(n['storyboard'], n['words']) for n in edit.notes(self.job)], [(1, 'Slower please'), (2, 'Better')])
        edit.save(self.job/'brief.json', dict(edit.load(self.job/'brief.json'), request='A film'))
        self.assertIn('  Note on storyboard 1: "Slower please"', deliver.history(self.job, None, None))
        with self.assertRaisesRegex(ValueError, 'own words'): edit.note(self.job, self.state, ' ')
        with self.assertRaisesRegex(ValueError, 'no storyboard'): edit.note(self.job, self.state, 'x', 9)


if __name__ == '__main__':
    unittest.main()
