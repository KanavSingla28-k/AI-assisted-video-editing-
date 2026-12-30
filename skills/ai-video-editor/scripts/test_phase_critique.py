"""Upgrade Phase 5: the independent story review must be complete, about this film, and answered."""
import copy, json, tempfile, unittest
from pathlib import Path
from unittest import mock
from PIL import Image
import critique

GOOD = dict(preview='h', asked=list(critique.ASKS), oneLine='x', judged={k: dict(verdict='works', saw='x', at=[1]) for k in critique.ASKS}, best='x', generic=dict(time=1, what='x', why='x'),
            points=[dict(time=1, severity='serious', what='w', why='y', suggestion='s'), dict(time=2, severity='minor', what='w', why='y', suggestion='s')])


class Critique(unittest.TestCase):
    def test_a_reviewer_may_send_the_whole_form_back(self):
        inner = dict(oneLine='x')
        self.assertEqual(critique.unwrap(inner, 'abc'), inner)
        self.assertEqual(critique.unwrap(dict(preview='abc', questions={}, reply=inner), 'abc'), inner)
        with self.assertRaisesRegex(ValueError, 'different preview'): critique.unwrap(dict(preview='old', reply=inner), 'abc')

    def test_complete(self):
        self.assertEqual(critique.problems(GOOD, 'h'), [])

    def test_refusals(self):
        def wrong(f):
            r = copy.deepcopy(GOOD)
            f(r)
            return ' '.join(critique.problems(r, 'h'))
        self.assertIn('missing', critique.problems(None, 'h')[0])
        self.assertIn('different preview', critique.problems(GOOD, 'other')[0])
        self.assertIn('Not judged: hook', wrong(lambda r: r['judged'].pop('hook')))
        self.assertIn('Not judged: story', wrong(lambda r: r['judged']['story'].update(verdict='good')))
        self.assertIn('Not judged: own', wrong(lambda r: r['judged'].pop('own')))
        self.assertNotIn('own', wrong(lambda r: (r.pop('asked'), r['judged'].pop('own'))))   # an older review
        self.assertIn('Point 1 needs', wrong(lambda r: r['points'][0].update(why='')))
        self.assertIn('no serious point', wrong(lambda r: (r['judged']['story'].update(verdict='fails'), r['points'].pop(0))))

    def test_the_swap_test(self):
        r = copy.deepcopy(GOOD)
        r['points'] = []
        r['judged']['own']['verdict'] = 'weak'
        self.assertIn('swap test', critique.unanswered(r)[0])
        self.assertEqual(critique.unanswered(dict(r, ownAnswer='The order follows the real evening')), [])
        old = dict(r, asked=[k for k in r['asked'] if k not in ('moves', 'before')])          # a review from before this question needs no new answer
        old.pop('generic')
        self.assertEqual((critique.unanswered(old), critique.problems(old, 'h')), ([], []))
        r.pop('generic')
        self.assertIn('most generic moment', critique.problems(r, 'h')[0])

    def test_serious_points_need_an_answer(self):
        r = copy.deepcopy(GOOD)
        self.assertEqual(len(critique.unanswered(r)), 1)
        r['points'][0]['answer'] = 'The creator chose this'
        self.assertEqual(critique.unanswered(r), [])


class Cold(unittest.TestCase):
    """Better pipeline, Phase 2: a stranger sees the film in steps."""
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.job = Path(tmp.name)/'job'
        self.job.mkdir()
        scenes = [dict(id='a', startFrame=0, durationFrames=150), dict(id='b', startFrame=150, durationFrames=150)]
        self.t = dict(project=dict(fps=30, durationFrames=300, width=1080, height=1920), scenes=scenes, tracks=[dict(kind='audio', layers=[dict(id='x', file='v.mp4', startFrame=30, durationFrames=60, sourceStartFrame=0)])])
        holds = dict(questions=[dict(ask='Who is it?', sceneId='a', at=0, by='x', paid=dict(sceneId='b', at=0, by='x'))], quiet='x')
        self.put('timeline', self.t); self.put('state', dict(status='awaiting_storyboard_approval')); self.put('plan', dict(decisions=dict(treatment=[dict(holds=holds)])))
        for m in (mock.patch.object(critique.edit, 'home', Path(tmp.name)), mock.patch.object(critique.storyboard, 'still', lambda *a: Image.new('RGB', (270, 480)))): m.start(); self.addCleanup(m.stop)

    def put(self, name, x): (self.job/f'{name}.json').write_text(json.dumps(x), encoding='utf8')

    def test_steps_never_show_the_ending(self):
        self.assertEqual(critique.steps(15), [2, 5, 10])
        self.assertEqual(critique.steps(6), [2, 4])
        self.assertEqual(critique.steps(2), [1])

    def test_later_pictures_do_not_exist_yet(self):
        out = critique.cold(self.job)
        self.assertEqual(json.loads((out/'step.json').read_text())['seconds'], [0, 2])
        self.assertEqual([x.name for x in out.parent.iterdir()], ['step-1'])
        with self.assertRaisesRegex(ValueError, 'answers both'): critique.told(self.job, dict(waitingFor='x'))
        for i in range(3): out = critique.told(self.job, dict(waitingFor='Who that is' if not i else 'Nothing really', next='A face'))
        self.assertIsNone(out)
        self.assertEqual([x['open'] for x in critique.beside(self.job)], [['Who is it?'], ['Who is it?'], []])
        self.assertIn('Nobody who knows nothing', critique.tell(self.job, 'stills')[0])
        with self.assertRaisesRegex(ValueError, 'Do not read a question'): critique.match(self.job, [dict(match='same', why='x')]*3)
        self.put('plan', dict(decisions=dict(treatment=[dict(holds=dict(questions=[dict(ask='Who is it?', sceneId='a', at=0, by='x')]))])))
        critique.match(self.job, [dict(match='same', why='x'), dict(match='nothing', why='x'), dict(match='nothing', why='x', ending=True)])
        found = ' | '.join(critique.weak(self.job, 'stills'))
        self.assertNotIn('The opening', found)
        self.assertIn('2 to 3.33 s is weak', found)
        self.assertIn('guesses the ending', found)
        self.t['scenes'][0]['durationFrames'] = 140; self.put('timeline', self.t)       # other pictures need another look
        self.assertIsNone(critique.weak(self.job, 'stills'))

    def test_a_calm_film_is_a_question_to_the_person(self):
        def seen(quiet):
            plan = json.loads((self.job/'plan.json').read_text())
            plan['decisions']['treatment'][0]['holds'].update(quiet=quiet); self.put('plan', plan)
            return ' '.join(critique.weak(self.job, 'stills')), critique.strangers(self.job, 'stills')
        critique.cold(self.job)
        for i in range(3): critique.told(self.job, dict(waitingFor='Nothing' if i < 2 else 'Who he is', next='x'))
        critique.match(self.job, [dict(match='nothing', why='x')]*2+[dict(match='other', why='x')])
        found, note = seen('A calm memory')
        self.assertNotIn('waiting for nothing', found)
        self.assertIn('something else', found)           # only nothing is forgiven
        self.assertIn('0 to 2 s, 2 to 3.33 s', note)
        self.assertIn('not a fault', ' '.join(critique.tell(self.job, 'stills')))
        found, note = seen('')
        self.assertIn('The opening is weak', found)
        self.assertIsNone(note)

    def test_new_sounds_need_no_new_look(self):
        key = critique.look(self.t)
        self.t['tracks'][0]['layers'].append(dict(id='y'))
        self.assertEqual(critique.look(self.t), key)

    def test_words_that_are_heard(self):
        (self.job/'understanding').mkdir()
        self.put('understanding/speech', dict(clips={'v.mp4': dict(words=[dict(text='hello', start=.5, end=.8, sure=.9), dict(text='late', start=2.5, end=2.8, sure=.9), dict(text='mumble', start=.6, end=.8, sure=.1)])}))
        self.assertEqual(critique.spoken(self.job, self.t, 0, 2), ['hello'])
        self.assertEqual(critique.spoken(self.job, self.t, 2, 4), [])

    def test_nothing(self):
        for words, yes in (('Nothing.', True), ("I'm waiting for nothing", True), ('Nothing much, maybe who he is', True), ('Whether anyone comes', False), ('Not much, but who is he', False)):
            with self.subTest(words): self.assertEqual(critique.nothing(words), yes)


if __name__ == '__main__':
    unittest.main()
