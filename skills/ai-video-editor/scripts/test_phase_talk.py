"""Talking to camera: takes, pauses and the cut list. Everything is made up here, no creator footage is used."""
import copy, json, tempfile, unittest
from pathlib import Path
from unittest import mock
import numpy as np
import overlays, speech, story, storyboard, talk, voice


def unit(text, start, end, file='a.mp4'):
    return dict(file=file, start=start, end=end, text=text, tokens=talk.tokens(text), words=[], sure=.9, keep=True, why='')


def run(*rows):
    us = [unit(*r) for r in rows]
    return us, talk.choose(us)


def kept(us): return [u['text'] for u in us if u['keep']]


class Takes(unittest.TestCase):
    def test_last_whole_take_is_kept(self):
        for first in ('Today I want to show you a trick', 'Today I want', 'Today I want to sho-'):
            us, ask = run((first, 0, 1), ('Today I want to show you a trick', 2, 4), ('It is simple', 5, 6))
            self.assertEqual((kept(us), ask), (['Today I want to show you a trick', 'It is simple'], []), first)

    def test_three_takes_and_takes_of_two_lines(self):
        us, _ = run(('We start here now', 0, 1), ('We start here now', 2, 3), ('We start here now', 4, 5))
        self.assertEqual([u['keep'] for u in us], [False, False, True])
        us, _ = run(('We start here now', 0, 1), ('then we go home', 1.5, 2), ('We start here now', 4, 5), ('then we go home', 5.5, 6))
        self.assertEqual([u['keep'] for u in us], [False, False, True, True])

    def test_takes_in_separate_files(self):
        us, _ = run(('This is the whole line today', 0, 2, 'take-1.mp4'), ('This is the whole line today', 0, 2, 'take-2.mp4'))
        self.assertEqual([u['keep'] for u in us], [False, True])
        self.assertEqual(sorted(['take-10.mp4', 'take-2.mp4'], key=talk.natural), ['take-2.mp4', 'take-10.mp4'])

    def test_unfinished_last_take_loses(self):
        us, _ = run(('Follow me to see the next one', 0, 2), ('Follow me to see', 3, 4))
        self.assertEqual(kept(us), ['Follow me to see the next one'])

    def test_a_change_of_meaning_is_asked(self):
        for a, b in (('I tested it on three clips last week', 'I tested it on five clips last week'), ('You should do this every single day', 'You should not do this every single day'), ('It costs 20 rupees for every month', 'It costs 30 rupees for every month'), ("I can do this every single day", "I can't do this every single day")):
            us, ask = run((a, 0, 2), (b, 3, 5))
            self.assertEqual((len(kept(us)), len(ask)), (2, 1), a)

    def test_lines_with_the_same_opening_both_stay(self):
        us, _ = run(('I love the beach', 0, 1), ('I love the food', 2, 3))
        self.assertEqual(len(kept(us)), 2)

    def test_fillers_and_sounds_without_words(self):
        us, _ = run(('Um.', 0, .3), ('', 1, 1.2), ('We begin', 2, 3), ('अं', 4, 4.2))
        self.assertEqual(kept(us), ['We begin'])

    def test_hindi_keeps_its_vowel_signs(self):
        self.assertEqual(talk.tokens('मैं नहीं जाऊँगा।'), ['मैं', 'नहीं', 'जाऊँगा'])


class Sound(unittest.TestCase):
    def level(self, *loud, n=600, quiet=-60):
        x = np.full(n, float(quiet))
        for a, b in loud: x[a:b] = -20
        return x

    def test_islands(self):
        self.assertEqual(talk.islands(self.level((100, 200), (208, 300), (400, 402), (450, 500))), [(1.0, 3.0), (4.5, 5.0)])
        self.assertIsNone(talk.islands(self.level((100, 300), quiet=-28)))   # music underneath
        self.assertIsNone(talk.islands(np.zeros(0)))

    def test_a_word_stretched_into_the_pause_stays_with_its_line(self):
        w = lambda t, a, b, **k: dict(text=t, start=a, end=b, sure=.9, **k)
        for words in ([w('last', 1, 1.5), w('week.', 2.6, 3.9), w('Now', 3.95, 4.4)], [w('last', 1, 1.5, exact=1.2), w('week.', 3.9, 4.1, exact=1.8), w('Now', 4.2, 4.4, exact=4.1)]):
            self.assertEqual([u['text'] for u in talk.units('a', dict(words=words), [(1, 2), (4, 5)])], ['last week.', 'Now'])


class Cuts(unittest.TestCase):
    found = [(1, 2), (2.2, 3), (4, 5), (5.2, 6), (8, 9)]

    def setUp(self):
        line = lambda i, a, b, keep=True: dict(id=f'l{i}', file='a.mp4', start=a, end=b, text=f'Line {i}', sure=.9, keep=keep, why='' if keep else 'x')
        self.data = dict(title='T', oneLine='o', lines=[line(1, 1, 2), line(2, 2.2, 3), line(3, 4, 5), line(4, 5.2, 6, False), line(5, 8, 9)], maybe=['Which one?'])

    def pieces(self): return talk.pieces(self.data, {'a.mp4': self.found}, {'a.mp4': 10})

    def plan(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            for n, d in (('talk', self.data), ('signals', dict(clips=[dict(file='a.mp4', seconds=10, size=[1080, 1920], sound=dict(x=1))])), ('speech', dict(clips={'a.mp4': dict(words=[])}))):
                (t/f'{n}.json').write_text(json.dumps(d), encoding='utf8')
            with mock.patch('talk.loudness'), mock.patch('talk.islands', return_value=self.found): return talk.plan(t, t)

    def test_cuts_fall_in_quiet_and_never_overlap(self):
        cut = self.pieces()
        self.assertEqual([len(p['lines']) for p in cut], [2, 1, 1])   # a short pause is no cut
        for p in cut:
            for f in (p['first'], p['last']): self.assertFalse(any(a+.001 < f/30 < b-.001 for a, b in self.found))
            self.assertLessEqual(p['first']/30, p['sound'][0]); self.assertGreaterEqual(p['last']/30, p['sound'][1])
        self.assertTrue(all(p['last'] <= q['first'] for p, q in zip(cut, cut[1:])))

    def test_a_pause_can_be_held(self):
        self.data['lines'][1]['holdAfter'] = 3
        self.assertEqual([len(p['lines']) for p in self.pieces()], [3, 1])   # the whole pause, so there is no cut
        self.data['lines'][1]['holdAfter'] = .5
        p, q, _ = self.pieces()
        self.assertEqual((p['last'], q['first'] >= p['last']), (105, True))

    def test_impossible_edits_are_refused(self):
        for i, change, words in ((0, dict(end=1.5), 'sound starts and ends'), (0, dict(holdAfter=9), 'holdAfter'), (2, dict(start=1, end=2), 'used twice')):
            keep = copy.deepcopy(self.data)
            self.data['lines'][i].update(change)
            with self.assertRaisesRegex(ValueError, words): self.pieces()
            self.data = keep
        for change, words in ((dict(title=''), 'title'), (dict(lines=[dict(self.data['lines'][3], why='')]), 'left out'), (dict(lines=[dict(self.data['lines'][0], colour=1)]), 'colour'), (dict(lines=[self.data['lines'][3]]), 'No line')):
            keep = self.data
            self.data = dict(keep, **change)
            with self.assertRaisesRegex(ValueError, words): self.plan()
            self.data = keep

    def test_plan_keeps_every_word_audible(self):
        d = self.plan()['decisions']
        self.assertEqual((len(d['board']), len(d['selects']), len(d['mix'])), (3, 3, 3))
        for v, a in zip(d['selects'], d['mix']):
            self.assertEqual([v[k] for k in ('startFrame', 'durationFrames', 'sourceStartFrame')], [a[k] for k in ('startFrame', 'durationFrames', 'sourceStartFrame')])   # lips and voice together
            first, last = a['sourceStartFrame'], a['sourceStartFrame']+a['durationFrames']
            s = next(p['sound'] for p in self.pieces() if p['first'] == first)
            self.assertLessEqual((first+a['entrance']['durationFrames'])/30, s[0]+.001)
            self.assertGreaterEqual((last-a['exit']['durationFrames'])/30, s[1]-.001)

    def test_default_captions_and_voice_reach_the_plan(self):
        w = lambda t, e: dict(text=t, start=e, end=e, sure=.9, exact=e)
        self.data.update(captions={}, loudness=-14)
        with mock.patch('talk.units', side_effect=lambda f, c, found: [dict(start=a, end=b, words=[w('Line', a+.3), w(str(i), a+.6)]) for i, (a, b) in enumerate(found, 1)]): p = self.plan()
        self.assertEqual([l['text'] for l in p['decisions']['type']], ['Line 1', 'Line 2', 'Line 3', 'Line 5'])
        self.assertEqual({l['file'] for l in p['decisions']['mix']}, {p['voice'][0]['name']})

    def test_storyboard_shows_what_is_left_out(self):
        cuts = next(x['cutList'] for x in self.plan()['decisions']['treatment'] if 'cutList' in x)
        page = storyboard.cut_list([dict(n=1, file='a.mp4', source=[1, 2], what='Says <this>', frames=30)], cuts, 30)
        for words in ('Line 4', 'Which one?', 'Says &lt;this&gt;', 'Left out', 'cut to 1.0 s'): self.assertIn(words, page)
        self.assertEqual(storyboard.cut_list([], None, 30), '')


class Captions(unittest.TestCase):
    def setUp(self):
        w = lambda t, e: dict(text=t, start=0, end=0, sure=.9, exact=e)
        self.clips = {'a.mp4': dict(words=[w('This', 1.3), w('is', 1.5), w('good.', 1.9), w('Go', 4.3), w('now.', 4.9)])}
        self.sounds = {'a.mp4': [(1, 2), (4, 5)]}
        line = lambda i, a, b, t, **k: dict(id=i, file='a.mp4', start=a, end=b, text=t, sure=.9, **k)
        self.cuts = [dict(file='a.mp4', first=27, last=64, lines=[line('l1', 1, 2, 'This is good.')]), dict(file='a.mp4', first=117, last=154, lines=[line('l2', 4, 5, 'Go now.')])]
        self.board = [dict(id='s1', startFrame=0, durationFrames=37), dict(id='s2', startFrame=37, durationFrames=37)]

    def made(self, **style): return talk.caption(style, self.cuts, self.board, self.clips, self.sounds)

    def test_phrases_follow_the_voice(self):
        self.cuts[0]['lines'][0]['show'] = 'This is | *good*'
        out = self.made()
        self.assertEqual([(l['text'], l['color']) for l in out], [('This is', '#ffffff'), ('good', '#ffd84a'), ('Go now', '#ffffff')])
        self.assertEqual([l['startFrame'] for l in out], [2, 17, 39])      # 1.0, 1.5 and 4.0 s of the clip, one frame early
        for l, b in zip(out, [self.board[0], self.board[0], self.board[1]]):
            self.assertTrue(b['startFrame'] <= l['startFrame'] and l['startFrame']+l['durationFrames'] <= b['startFrame']+b['durationFrames'])
        self.assertLessEqual(out[0]['startFrame']+out[0]['durationFrames'], out[1]['startFrame'])

    def test_phrases_do_not_end_on_a_small_word(self):
        cut = lambda t: [' '.join(w) for w, _ in talk.phrases(dict(text=t), 3)]
        self.assertEqual(cut('I went to the shop today'), ['I went', 'to the shop', 'today'])
        self.assertEqual(cut('Stop. Then go'), ['Stop.', 'Then go'])

    def test_confirmed_wording_of_another_length_is_spread(self):
        self.cuts[1]['lines'][0]['said'] = 'Go right now please'
        at = talk.onsets(self.cuts[1]['lines'][0], talk.units('a.mp4', self.clips['a.mp4'], self.sounds['a.mp4']))
        self.assertEqual((len(at), at[0]), (4, 4)); self.assertTrue(at == sorted(at) and at[-1] < 5)

    def test_refusals(self):
        l = self.cuts[0]['lines'][0]
        for change, words in ((dict(show='This was | good'), 'same words'), (dict(sure=.2), 'not sure'), (dict(said='Internationalisation misunderstandings', show='Internationalisation misunderstandings'), 'wide')):
            keep = dict(l); l.update(change)
            with self.assertRaisesRegex(ValueError, words): self.made()
            l.clear(); l.update(keep)
        with self.assertRaisesRegex(ValueError, 'colour'): self.made(colour='x')

    def test_outline_is_drawn_on_the_storyboard(self):
        dark = lambda **k: (np.asarray(storyboard.tile(dict(text='Hi', fontSize=84, color='#fff', **k), 'text', 1, 1, None)[0])[..., :] [..., [0, 3]].astype(int) @ [-1, 1] > 250).sum()
        self.assertGreater(dark(outline=8), dark()+500)


class Behind(Captions):
    def made(self, **style): return talk.behind(dict(style, place='behind'), self.cuts, self.board, self.clips, self.sounds)

    def test_phrases_follow_the_voice(self):
        self.cuts[0]['lines'][0]['show'] = 'This is / *good*'
        a, b, c = self.made()
        self.assertEqual([(l['text'], l['color']) for l in (a, b, c)], [('This is', '#2b1d14'), ('good', '#9c2417'), ('Go now', '#2b1d14')])
        self.assertLess(a['startFrame'], b['startFrame'])                                               # each line when it is said
        self.assertEqual(a['startFrame']+a['durationFrames'], b['startFrame']+b['durationFrames'])      # and out together
        self.assertLess(a['y'], b['y'])
        for l in (a, b, c):
            self.assertEqual((l['behind'], l['entrance']['preset'], l['exit']['preset']), (True, 'swish', 'swish'))
            self.assertLessEqual(overlays.room(dict(l, width=None), l['fontSize'])[0], .955*960)      # spare room, so it cannot wrap
        t = dict(tracks=[dict(kind='text', layers=[a, b, c])])
        seen = storyboard.moments(t, dict(start=0, frames=self.board[0]['durationFrames']))
        self.assertIn(b['startFrame']+b['durationFrames']-talk.OUT-2, seen)      # every phrase is drawn complete and at rest

    def test_refusals(self):
        l = self.cuts[0]['lines'][0]
        for change, words in ((dict(show='This was / good'), 'same words'), (dict(sure=.2), 'not sure'), (dict(show='This / is / good'), 'top of the picture'), (dict(show='This | is good'), 'too short')):
            keep = dict(l); l.update(change)
            with self.assertRaisesRegex(ValueError, words): self.made()
            l.clear(); l.update(keep)
        with self.assertRaisesRegex(ValueError, 'colour'): self.made(colour='x')

    def test_signs_in_show(self):
        l = self.cuts[0]['lines'][0]
        l['show'] = '_This_ + ~is good~'
        a, b, _ = self.made()
        self.assertEqual((a['text'], a['font'], b['text'], b['font'], b['fontSize']), ('This', 'sans', 'is good', 'script', 115))
        self.assertEqual(a['startFrame'], b['startFrame'])          # + arrives together
        l['show'] = 'This is < / good'
        a, b, _ = self.made()
        self.assertEqual((a['text'], a['startFrame']+a['durationFrames']), ('This is', b['startFrame']))     # < makes room for the last line
        l['show'] = 'This is + / good'
        with self.assertRaisesRegex(ValueError, 'both sides'): self.made()
        self.assertEqual(talk.re.sub(talk.MARKS, ' ', 'C++ course').split(), ['C++', 'course'])

    def test_swish_comes_from_the_left_and_leaves_to_the_right(self):
        a = dict(preset='swish', durationFrames=6)
        self.assertEqual([storyboard.arrive(a, f, 40)[:2] for f in (0, 6)], [(0, -420), (1, 0)])
        self.assertEqual([storyboard.arrive(a, f, 40, True)[:2] for f in (33, 39)], [(1, 0), (0, 420)])


class Voice(unittest.TestCase):
    def test_quiet_voice_reaches_the_target_without_distortion(self):
        rng, t = np.random.default_rng(1), np.arange(voice.HZ*5)/voice.HZ
        x = .05*np.sin(2*np.pi*220*t)*(np.sin(2*np.pi*3*t) > -.3)+.0003*rng.standard_normal(len(t))
        x[voice.HZ] = .5                                             # one knock
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            with voice.wave.open(str(d/'a.wav'), 'wb') as w:
                w.setparams((1, 2, voice.HZ, 0, 'NONE', 'NONE')); w.writeframes((x*32767).astype('<i2').tobytes())
            e, before = voice.entry('a.wav', [(0, 2), (3, 5)]), (d/'a.wav').read_bytes()
            made = voice.run(dict(voice=[e]), {'a.wav': {}}, d, d/'voice.json')[e['name']]
            self.assertAlmostEqual(made['voice']['after'], -14, delta=.5)
            with voice.wave.open(str(d/e['name'])) as w: y = np.frombuffer(w.readframes(w.getnframes()), '<i2').reshape(-1, 2)/32768
            self.assertEqual((len(y), (d/'a.wav').read_bytes()), (len(x), before))      # same length, original untouched
            self.assertLessEqual(np.abs(y).max(), voice.CEILING+.001)
            q = slice(voice.HZ*3, voice.HZ*4)
            self.assertEqual(np.argmax(np.correlate(y[q, 0][400:-400], x[q], 'valid')[::-1]), 400)  # no delay
            self.assertEqual(voice.run(dict(voice=[e]), {'a.wav': {}}, d, d/'voice.json')[e['name']], made)
            with self.assertRaisesRegex(ValueError, 'by hand'): voice.run(dict(voice=[dict(e, target=-13)]), {'a.wav': {}}, d, d/'voice.json')

    def test_wild_targets_are_refused(self):
        with self.assertRaises(ValueError): voice.entry('a', [(0, 1)], -5)


class Timing(unittest.TestCase):
    def test_exact_times_are_kept(self):
        t = dict(text=' Hi', p=.9, offsets={'from': 0, 'to': 300})
        self.assertEqual(speech.words(dict(transcription=[dict(text=' Hi', tokens=[dict(t, t_dtw=22)])]))[0]['exact'], .22)
        self.assertNotIn('exact', speech.words(dict(transcription=[dict(text=' Hi', tokens=[dict(t, t_dtw=-1)])]))[0])


if __name__ == '__main__': unittest.main()
