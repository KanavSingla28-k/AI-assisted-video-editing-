"""Better pipeline, Phase 4: the technique shelf, their marks, the record of one film, and the two questions about events."""
import copy, json, tempfile, unittest
from pathlib import Path
from unittest import mock
import creator, original, references as r, slop, story, taste


def film(lengths, **tracks):
    scenes, at = [], 0
    for i, n in enumerate(lengths, 1):
        scenes.append(dict(id=f's{i}', startFrame=at, durationFrames=n)); at += n
    visual = [dict(id=f"{s['id']}-v", sceneId=s['id'], file='a.mp4', startFrame=s['startFrame'], durationFrames=s['durationFrames']) for s in scenes]
    return dict(project=dict(id='x', fps=30, durationFrames=at, width=1080, height=1920), scenes=scenes, tracks=[dict(kind='visual', layers=visual), *(dict(kind=k, layers=v) for k, v in tracks.items())])


def held(turn=None, paid=None, **more):
    return dict(questions=[dict(ask='Who is it?', by='a door', sceneId='s1', at=0, big=True, **({'paid': paid} if paid else {}))], **({'turn': turn} if turn else {}), **more)


class Shelf(unittest.TestCase):
    def test_cards_are_complete_and_were_seen(self):
        cards = r.shelf()
        self.assertGreaterEqual(len(cards), 24)
        public = not any('own' in s for c in cards.values() for s in c['seen'])      # the public copy leaves their films out
        for c in cards.values():
            for k in ('name', 'says', 'serves', 'needs', 'make', 'not'): self.assertTrue(c[k].strip(), (c['id'], k))
            self.assertTrue(c['for'] and set(c['for']) <= set(r.moments()), c['id'])
            self.assertTrue((c['seen'] or public) and all(('film' in s) != ('own' in s) and s['at'] >= 0 for s in c['seen']), c['id'])
            self.assertIn(c['state'], ('now', '7', '8'))

    def ids(self, *a, **k): return [c['id'] for c, _, _ in r.choose(*a, **k)[0]]

    def test_the_story_asks_first(self):
        self.assertNotIn('melt', self.ids(['turn'], dict(melt=dict(mark='love'))))        # loved, and not what a turn needs
        self.assertNotEqual(self.ids(['turn', 'payoff'])[:5], self.ids(['time', 'place'])[:5])
        with self.assertRaises(ValueError): r.choose(['drama'])

    def test_clips_decide_by_measurement(self):
        self.assertIn('word-behind', self.ids(['speech'], have={'voice'}))
        self.assertNotIn('word-behind', self.ids(['speech'], have=set()))
        self.assertIn('word-behind', self.ids(['speech']))           # nothing was measured, so nothing is claimed

    def test_their_marks(self):
        self.assertEqual(self.ids(['turn'], {'lights-out': dict(mark='love')})[0], 'lights-out')
        yes, no = r.choose(['turn'], {'flash': dict(mark='never')})
        self.assertNotIn('flash', [c['id'] for c, _, _ in yes])
        self.assertIn(('flash', 'they marked it never'), [(c['id'], why) for c, why in no])
        self.assertEqual(self.ids(['turn'], {'flash': dict(mark='never', guess=True)})[-1], 'flash')       # a guess orders, and keeps nothing away
        both = {'flash': dict(mark='love', guess=True), 'lights-out': dict(mark='love')}
        self.assertEqual(self.ids(['turn'], both)[:2], ['lights-out', 'flash'])

    def test_variety(self):
        self.assertEqual(self.ids(['turn'], {'flash': dict(mark='love')}, past=[{'flash'}])[-1], 'flash')
        self.assertEqual(self.ids(['turn'], {'flash': dict(mark='love')}, past=[{'flash'}], keep=('joins',))[0], 'flash')

    def test_what_a_film_says_about_them(self):
        good = [dict(id='flash', shot=2, why='the hit'), dict(id='melt', refused='too soft for this')]
        self.assertEqual(r.wrong(good, 3), [])
        for bad in ([dict(id='nothing', shot=1, why='x')], [dict(id='flash', shot=9, why='x')], [dict(id='flash', shot=1)], [dict(id='flash', refused=' ')], [dict(id='breaks-and-becomes', shot=1, why='x')], good[:1]*2, 'flash'):
            self.assertTrue(r.wrong(bad, 3), bad)

    def test_the_record_is_checked_and_never_refused(self):
        with tempfile.TemporaryDirectory() as d:
            job = Path(d)
            (job/'brief.json').write_text(json.dumps(dict(profile=dict(techniques=dict(melt=dict(mark='never', words='no'))))))
            (job/'shelf.json').write_text(json.dumps(dict(offered=['flash', 'whip'])))
            t = film([60, 60, 60]); t['scenes'][1]['transitionIn'] = dict(type='dissolve')
            plan = lambda x: dict(decisions=dict(treatment=[dict(shots=[dict(sceneId=s['id']) for s in t['scenes']]), dict(techniques=x)]))
            self.assertIn('does not say what came of it', r.notes(job, dict(decisions=dict(treatment=[])), t)[0])
            says = ' '.join(r.notes(job, plan([dict(id='flash', sceneId='s2', why='the hit')]), t))
            for x in ('nothing in the timeline shows it', 'they marked it never', 'Turn the head to look there'): self.assertIn(x, says)
            line = r.told(plan([dict(id='flash', sceneId='s2', why='the <hit>'), dict(id='whip', refused='nobody turns')]))
            for x in ('in shot 2 (the &lt;hit&gt;)', 'Looked at and left out: Turn the head to look there (nobody turns)'): self.assertIn(x, line)
            self.assertIn('plain cuts carry this film', r.told(plan([dict(id='whip', refused='nobody turns')])))
            self.assertEqual(r.told(dict(decisions=dict(treatment=[]))), '')

    def test_timeline_shows_them(self):
        t = film([60, 60], text=[dict(id='a', sceneId='s2', text='Hi', behind=True, startFrame=60, durationFrames=60)])
        t['scenes'][1]['cutEffect'] = dict(type='flash')
        t['tracks'][0]['layers'][1]['keyframes'] = dict(brightness=[dict(frame=0, value=1), dict(frame=30, value=.1)])
        self.assertEqual(r.shows(t), {'flash': ['s2'], 'word-behind': ['s2'], 'lights-out': ['s2']})


class Marks(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)/'me'
        with creator.alone(self.base): creator.start(self.base, 'yes, make it')

    def p(self): return creator.load(self.base)

    def test_guess_then_their_own_answer(self):
        creator.technique(self.base, self.p(), [('melt', 'sometimes', 'like dissolving'), ('flash', 'love', 'more jolts')], True)
        md = self.base/'voice.md'
        self.assertIn('**Sometimes (a guess):** One picture melts into the next', md.read_text(encoding='utf8'))
        v = self.p()['version']; self.assertEqual(self.p()['version'], v)          # reading it back changes nothing
        creator.answer(self.base, self.p(), 'My answers on the profile\ntechnique melt: never - too soft\ntechnique flash: love')
        self.assertEqual(self.p()['techniques'], dict(melt=dict(mark='never', words='too soft'), flash=dict(mark='love', words='more jolts')))
        with self.assertRaises(ValueError): creator.technique(self.base, self.p(), [('melt', 'love', 'x')], True)
        for bad in ('technique melt: always', 'technique nothing: love'):
            with self.assertRaises(ValueError): creator.answer(self.base, self.p(), bad)
        creator.undo(self.base, self.p(), None, 'go back')
        self.assertTrue(self.p()['techniques']['melt']['guess'])

    def test_their_edit_of_voice_md(self):
        creator.technique(self.base, self.p(), [('melt', 'sometimes', 'like dissolving'), ('flash', 'love', 'more jolts')], True)
        md = self.base/'voice.md'
        md.write_text(md.read_text(encoding='utf8').replace('**Sometimes (a guess):** One', '**Never:** One').replace('- **Love (a guess):** A flash, and it is another moment <!--flash-->\n  From: "more jolts"\n', ''), encoding='utf8')
        self.assertEqual({k: (m['mark'], 'guess' in m) for k, m in self.p()['techniques'].items()}, {'melt': ('never', False)})

    def test_a_new_film_takes_them_along(self):
        p = self.p(); p['traits'] = [dict(id='t1', area='story', text='Small true moments', kind='like', level='habit', when=[], seen=[], said=['x'])]
        creator.technique(self.base, p, [('flash', 'love', 'more jolts')], True)
        with mock.patch.object(creator, 'folder', lambda c=None: self.base): self.assertEqual(taste.take()['techniques']['flash']['mark'], 'love')


class Events(unittest.TestCase):
    def rules(self, *a, **k): return [x['rule'] for x in slop.told(*a, **k)]

    def test_a_turn_with_nothing(self):
        t = film([60, 60, 60, 60, 60])
        self.assertIn('E1', self.rules(held(dict(sceneId='s3', at=1)), t))
        self.assertNotIn('E1', self.rules(held(dict(sceneId='s3', at=0)), t))                       # a plain cut is an event
        self.assertNotIn('E1', self.rules(held(dict(sceneId='s3', at=1, by='she laughs')), t))      # so is what the clip does
        t = film([60]*5, audio=[dict(id='sfx-1', sceneId='s3', file='hit.wav', startFrame=150, durationFrames=20)])
        self.assertNotIn('E1', self.rules(held(dict(sceneId='s3', at=1)), t))

    def test_a_peak_like_the_rest(self):
        turn = dict(sceneId='s4', at=0)
        self.assertEqual(self.rules(held(turn), film([60, 60, 60, 60, 60])), ['E2'])
        self.assertEqual(self.rules(held(turn), film([60, 60, 60, 90, 60])), [])                  # held longer
        self.assertEqual(self.rules(held(turn, quiet='a calm memory'), film([60]*5)), [])          # calm on purpose
        word = lambda i: dict(id=f'w{i}', sceneId=f's{i}', text='Now', startFrame=60*(i-1), durationFrames=60)
        self.assertEqual(self.rules(held(turn), film([60]*5, text=[word(4)])), [])                 # one word, only here
        self.assertEqual(self.rules(held(turn), film([60]*5, text=[word(i) for i in range(1, 6)])), ['E2'])      # more effects are not strength

    def test_sound_alone_is_said(self):
        t = film([60]*5, audio=[dict(id='sfx-1', sceneId='s4', file='hit.wav', startFrame=180, durationFrames=20)])
        self.assertIn('Only the sound marks it', slop.told(held(dict(sceneId='s4', at=0)), t)[0]['says'])

    def test_the_film_card_names_the_peak(self):
        t = film([60, 60, 60, 60, 90])
        self.assertEqual(self.rules(held(dict(sceneId='s2', at=0)), t), ['E2'])
        self.assertEqual(self.rules(held(dict(sceneId='s2', at=0)), t, peak='s5'), [])

    def test_they_ask_and_hold_nothing_back(self):
        t = film([60]*5)
        self.assertEqual({x['strength'] for x in slop.rules() if x['id'] in ('E1', 'E2')}, {'ask'})
        self.assertFalse({'E1', 'E2'} & {x['rule'] for x in slop.judge(t)})
        with tempfile.TemporaryDirectory() as d:
            self.assertFalse({'E1', 'E2'} & {x['rule'] for x in original.findings(Path(d), t, [])})
        self.assertIn('For example', slop.advised(held(dict(sceneId='s4', at=0)), t)[0])


if __name__ == '__main__': unittest.main()
