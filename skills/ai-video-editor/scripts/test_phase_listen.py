"""Better pipeline, Phase 6: one listening report, things tied to the music, and the true peak."""
import copy, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
from scipy.io import wavfile
import gates, intake, listen, revise, sfx, songmap, story

SR = 48000


def clicks(times, seconds, kick=()):
    rng = np.random.default_rng(1)
    x, k = .01*rng.normal(size=int(seconds*SR)), np.arange(int(.1*SR))
    for t in times:
        i = int(t*SR)
        x[i:i+len(k)] += ((np.sin(2*np.pi*1200*k/SR)+.4*rng.normal(size=len(k)))*np.exp(-k/SR/.02))[:len(x)-i]
    for t in kick:
        i = int(t*SR)
        x[i:i+len(k)] += (2.5*np.sin(2*np.pi*70*k/SR)*np.exp(-k/SR/.05))[:len(x)-i]
    return x


def save(p, x): wavfile.write(p, SR, (x/np.abs(x).max()*26000).astype(np.int16))


def report(every=.5, n=80, sure=True):
    beats = [dict(at=round(.25+i*every, 3), sure=sure) for i in range(n)]
    return dict(beat=dict(confidence='high', times=[b['at'] for b in beats]), lastSound=60, quiet=[[1., 2.]], energyRises=[20.], energy=dict(values=[.9]*10+[.2]*10+[.9]*40),
                sections=[dict(start=0), dict(start=20.)],
                listening=dict(state='sure' if sure else 'unsure', why='A test', beats=beats, bars=[dict(b) for b in beats[::4]], accents=[dict(at=20.25, strength=1, sure=True), dict(at=5.31, strength=.5, sure=True)]))


def concept():
    return dict(id='one', music=dict(start=2.01, levels=[[0, .5]]), shots=[dict(moment='a', **{'in': 1.013, 'out': 3.37}), dict(moment='b', cut='free', **{'in': 2., 'out': 4.21}, tie='beat'),
                dict(moment='c', cut='free', **{'in': 0., 'out': 3.}, tie=dict(to='accent', at=5.31))], overlays=[], sounds=[])


def tie(c, r): return listen.tie(c, {'song.mp3': r} if r else {}, 'song.mp3', lambda s: s['moment']+'.mp4', story.frames)


class Third(unittest.TestCase):
    """The third listener, without running it."""
    def lost(self, state='unsure'): return dict(listening=dict(state=state, share=0, why='', beats=[], bars=[dict(at=1, sure=False)]))

    def test_a_steady_beat_that_one_other_hears_counts(self):
        r, b = self.lost(), np.arange(.3, 20, .6)
        listen.settle_beat(r, b+.3, b-listen.EARLY+.01, b)          # the first is on the offbeat, the second agrees
        h = r['listening']
        self.assertEqual((h['state'], h['third'], sum(x['sure'] for x in h['beats'])), ('partly', True, len(b)))
        self.assertFalse(any(x['sure'] for x in h['bars']))

    def test_a_beat_that_gets_faster_counts(self):
        r, b = self.lost(), np.cumsum(np.linspace(.67, .52, 40))
        listen.settle_beat(r, b, [], b)
        self.assertEqual(r['listening']['state'], 'partly')

    def test_what_may_not_count(self):
        b, loose = np.arange(.3, 20, .6), np.cumsum(np.random.default_rng(2).uniform(.2, 1.1, 40))
        for state, ours, beats in (('unsure', b+.3, b), ('unsure', loose, loose), ('unsure', b[:5], b[:5]), ('unsure', [], b), ('partly', b, b)):      # nobody agrees, not steady, too short, alone, not asked
            r = self.lost(state)
            was = copy.deepcopy(r)
            listen.settle_beat(r, ours, [], beats)
            self.assertEqual(r, was)

    def test_without_it_nothing_changes_and_a_failure_is_only_told(self):
        with tempfile.TemporaryDirectory() as d, patch.dict('os.environ', REEL_BEATS=d):
            self.assertIsNone(listen.third())
        with tempfile.TemporaryDirectory() as d:
            job, t = Path(d), np.arange(.3, 11, .5)
            (job/'assets').mkdir()
            save(job/'assets/a.wav', clicks(t, 12))
            m = {'a.wav': dict(kind='audio', sha256='x', format=dict(duration=12), streams=[])}
            ears = lambda a, b: intake.save(b, {'a.wav': dict(beats=[], confidence='none', events=[])})
            def broken(songs): raise ValueError('no model')
            with patch.object(listen, 'third', lambda: ('python', 'model')), patch.object(listen, 'ask', broken): said = listen.study(job, m, ears)
            self.assertTrue(any('third listener could not help' in x for x in said))
            self.assertEqual(listen.reports(job/'understanding')['a.wav']['listening']['state'], 'unsure')
            (job/'understanding/listening.json').unlink()
            with patch.object(listen, 'third', lambda: ('python', 'model')), patch.object(listen, 'ask', lambda songs: {'a.wav': list(t)}): listen.study(job, m, ears)
            self.assertEqual(listen.reports(job/'understanding')['a.wav']['listening']['state'], 'partly')


class Report(unittest.TestCase):
    known = {'steady.wav': np.arange(.3, 39.5, .5), 'short.wav': np.arange(.3, 11.6, .625)}

    @classmethod
    def setUpClass(cls):
        """All songs in one visit, because Earshot takes a while to wake up."""
        if not sfx.ears(): raise unittest.SkipTest('Earshot is not connected')
        cls.d = tempfile.TemporaryDirectory()
        job = cls.job = Path(cls.d.name)
        (job/'assets').mkdir()
        for n, t in cls.known.items(): save(job/'assets'/n, clicks(t, 40 if n == 'steady.wav' else 12, t[::4]))
        loose = np.cumsum(np.random.default_rng(1).uniform(.25, 1.1, 60))
        save(job/'assets/loose.wav', clicks(loose[loose < 39.5], 40))
        s = np.arange(30*SR)/SR
        save(job/'assets/pad.wav', sum(np.sin(2*np.pi*f*s)*(1+.5*np.sin(2*np.pi*.07*s+f)) for f in (220, 277, 330)))
        cls.assets = {p.name: dict(kind='audio', sha256=intake.digest(p), format=dict(duration=12 if p.name == 'short.wav' else 40), streams=[]) for p in (job/'assets').iterdir()}
        cls.said = listen.study(job, cls.assets)
        cls.r = listen.reports(job/'understanding')

    @classmethod
    def tearDownClass(cls): cls.d.cleanup()

    def test_known_beats_are_sure_and_right_also_in_a_short_song(self):
        for n, t in self.known.items():
            h = self.r[n]['listening']
            self.assertEqual(h['state'], 'sure', n)
            off = [np.abs(t-b['at']).min() for b in h['beats'] if b['sure']]
            self.assertLess(max(off), 1/30, n)
            sure = [b['at'] for b in h['bars'] if b['sure']]
            self.assertTrue(sure and max(np.abs(t[::4]-b).min() for b in sure) < 1/30, n)

    def test_an_unclear_song_is_reported_as_unsure(self):
        for n in ('loose.wav', 'pad.wav'):
            h = self.r[n]['listening']
            self.assertEqual(h['state'], 'unsure', n)
            self.assertFalse(any(b['sure'] for b in h['beats']), n)
            self.assertNotEqual(self.r[n]['beat']['confidence'], 'high', n)
            self.assertTrue(any(n in x and 'UNSURE' in x for x in self.said))

    def test_nothing_is_heard_twice(self):
        def never(a, b): raise AssertionError('listened again')
        self.assertEqual(listen.study(self.job, self.assets, never), self.said)

    def test_words_on_known_beats_land_within_one_frame(self):
        c = concept()
        c['overlays'] = [dict(id='w', shot=1, at=.2, kind='text', text='one two three', x=100, y=100, reveal=dict(by='words', style='pop', tie='beat'))]
        del c['shots'][2]['tie']
        self.assertEqual(tie(c, self.r['steady.wav']), [])
        at = [2.01+.2+x for x in c['overlays'][0]['reveal']['at']]
        self.assertEqual(len(at), 3)
        for t in at: self.assertLessEqual(np.abs(self.known['steady.wav']-t).min(), 1/30)


class Join(unittest.TestCase):
    def ours(self): return dict(beat=dict(times=[.5*i for i in range(1, 60)], confidence='high', perMinute=120), bars=[.5+2*i for i in range(14)], accents=[(1., 1.), (7.2, .5)], sections=[], quiet=[])

    def test_disagreement_makes_only_that_part_unsure(self):
        t = [.5*i-.01 for i in range(1, 60)]
        r = listen.join(self.ours(), dict(beats=[x+(.2 if x > 20 else 0) for x in t], downbeats=t[::4], confidence='clear', events=[1.]))
        h = r['listening']
        self.assertEqual(h['state'], 'partly')
        self.assertTrue(all(b['sure'] for b in h['beats'] if b['at'] < 19) and not any(b['sure'] for b in h['beats'] if b['at'] > 21))
        self.assertEqual([a['sure'] for a in h['accents']], [True, False])
        self.assertEqual(r['beat']['confidence'], 'medium')

    def test_one_listener_is_never_sure(self):
        h = listen.join(self.ours())['listening']
        self.assertEqual((h['state'], any(b['sure'] for b in h['beats'])), ('unsure', False))
        self.assertIn('Only one listener', h['why'])


class Ties(unittest.TestCase):
    def test_cuts_land_on_the_frame_of_their_beat(self):
        c = concept()
        self.assertEqual(tie(c, report()), [])
        edges = story.frames(c)
        for e, song in ((edges[1], 4.25), (edges[2], 5.31)): self.assertLessEqual(abs(2+e/30-song), 1/30)
        self.assertEqual([t['what'] for t in c['ties']], ['cut', 'cut'])
        self.assertEqual(c['shots'][1]['cut'], 'on')

    def test_an_unsure_beat_asks_and_does_not_refuse(self):
        ask = tie(concept(), report(sure=False))
        self.assertEqual(len(ask), 1)
        self.assertIn('unsure', ask[0])

    def test_words_sounds_and_moves(self):
        c = concept()
        c['overlays'] = [dict(id='w', shot=3, at=.4, kind='text', text='a b', tie='beat', reveal=dict(by='words', style='pop', tie='beat'))]
        c['sounds'] = [dict(shot=3, at=1.3, file='pop', tie='beat')]
        c['shots'][2].update(move=[[0, dict(scale=1)], [.9, dict(scale=1.2), 'ease']], moveTie=dict(step=2, to='beat'))
        tie(c, report())
        a = story.frames(c)[2]
        on = lambda s: min(abs(b['at']-2-(a/30+s)) for b in report()['listening']['beats'])
        w = c['overlays'][0]
        for s in (w['at'], *(w['at']+x for x in w['reveal']['at']), c['sounds'][0]['at'], c['shots'][2]['move'][1][0]): self.assertLessEqual(on(s), 1/30)
        self.assertGreater(w['reveal']['at'][1], w['reveal']['at'][0])
        self.assertEqual([t['what'] for t in c['ties'][2:]], ['words', 'word 1', 'word 2', 'sound', 'move step 2'])

    def test_plain_reasons_when_a_tie_cannot_work(self):
        for change, words in ((dict(tie='melody'), 'needs to'), (dict(tie=dict(to='section')), 'no section near')):
            c = concept()
            c['shots'][1].update(change)
            with self.assertRaisesRegex(ValueError, words): tie(c, report())
        with self.assertRaisesRegex(ValueError, 'listening report'): tie(concept(), None)

    def test_a_song_inside_a_clip(self):
        c = concept()
        c.pop('music')
        c['shots'][0]['sound'] = .5
        del c['shots'][2]['tie']
        listen.tie(c, {'a.mp4': report()}, 'song.mp3', lambda s: s['moment']+'.mp4', story.frames)
        self.assertLessEqual(abs(1+story.frames(c)[1]/30-3.25), 1/30)

    def test_the_music_and_the_questions_are_asked_to_meet(self):
        rows = [dict(ask='x', big=True, paid=10., opens=0)]
        ask = ' '.join(listen.meet(rows, 5., report(), 0, 15))
        for x in ('loud place', 'turns at 5.0', 'starting at 10.2'): self.assertIn(x, ask)
        self.assertEqual(listen.meet([dict(rows[0], paid=8.25)], 8.25, report(), 12, 15), [])


def plan():
    board = [dict(id=f's{i+1}', startFrame=60*i, durationFrames=60) for i in range(4)]
    return dict(project=dict(fps=30, width=1080, height=1920, durationFrames=240), decisions=dict(
        board=board, joins=[], layout=[], motion=[], selects=[dict(id=b['id']+'-v', sceneId=b['id'], file=b['id']+'.mp4', sourceStartFrame=30, startFrame=b['startFrame'], durationFrames=60) for b in board],
        type=[dict(id='w', sceneId='s2', text='hi', startFrame=75, durationFrames=20)], mix=[dict(id='song', sceneId='s1', file='song.mp3', startFrame=0, durationFrames=240, sourceStartFrame=0, volume=1)],
        treatment=[dict(ties=[dict(what='cut', sceneId=s, offset=0, file='song.mp3', to='beat', cue=c, sure=True) for s, c in (('s2', 2.), ('s3', 4.), ('s4', 6.))]+[dict(what='words', id='w', offset=0, file='song.mp3', to='beat', cue=2.5, sure=True)])]))


class Revisions(unittest.TestCase):
    def setUp(self):
        self.r = report()
        for b in self.r['listening']['beats']: b['at'] = round(b['at']-.25, 3)

    def test_what_follows_a_trim_stays_on_its_beat(self):
        new, told = revise.in_time(plan(), [dict(shot='s2', trim=dict(tail=13))], (), {'song.mp3': self.r})
        self.assertEqual([s['startFrame'] for s in new['decisions']['board']], [0, 60, 105, 165])
        self.assertEqual(listen.missed(listen.drift(new, {'song.mp3': self.r})), [])
        self.assertTrue(any('15 frames and not 13' in n for n in told['notes']))
        self.assertEqual(listen.tied(new)[1]['cue'], 3.5)

    def test_words_in_the_changed_shot_go_back_to_a_beat(self):
        new, _ = revise.in_time(plan(), [dict(shot='s2', trim=dict(head=4, tail=11))], (), {'song.mp3': self.r})
        self.assertEqual(new['decisions']['type'][0]['startFrame'] % 15, 0)
        self.assertEqual(listen.missed(listen.drift(new, {'song.mp3': self.r})), [])

    def test_what_cannot_be_kept_is_said(self):
        p = plan()
        p['decisions']['board'][1]['durationFrames'] = 67
        for l in [*p['decisions']['board'][2:], *p['decisions']['selects'][2:]]: l['startFrame'] += 7
        p['decisions']['selects'][1]['durationFrames'] = 67
        p['project']['durationFrames'] = p['decisions']['mix'][0]['durationFrames'] = 247
        _, told = revise.in_time(p, [dict(shot='s1', remove=True)], (), {'song.mp3': self.r})
        self.assertTrue(any('was on a beat and is now' in n for n in told['notes']))

    def test_a_plan_without_ties_is_revised_as_before(self):
        p = plan()
        p['decisions']['treatment'] = []
        ops = [dict(shot='s2', trim=dict(tail=13))]
        self.assertEqual(revise.in_time(copy.deepcopy(p), ops, (), {}), revise.revise(p, ops))


class Told(unittest.TestCase):
    def test_a_result_belongs_to_one_preview(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d)/'understanding').mkdir()
            intake.save(Path(d)/'understanding/listening-film.json', dict(sha256='a', said='Measured', ties=[]))
            self.assertEqual(listen.told(Path(d), 'a')['said'], 'Measured')
            self.assertIn('nothing was measured', listen.told(Path(d), 'b')['said'])

    def test_a_full_path_is_never_used_as_a_name(self):
        with tempfile.TemporaryDirectory() as d, self.assertRaises(ValueError): listen.study(Path(d), {str(Path(d)/'a.mp3'): {}})


class Loud(unittest.TestCase):
    def measure(self, top):
        """A film whose sound has this true peak."""
        import subprocess
        with tempfile.TemporaryDirectory() as d:
            t = np.arange(2*SR)/SR
            x = np.sin(2*np.pi*440*t)*10**(top/20)*np.clip(np.minimum(t, t[-1]-t)/.3, 0, 1)     # a sudden start makes the encoder overshoot
            wavfile.write(Path(d)/'a.wav', SR, np.stack([x, x], 1).astype(np.float32))
            subprocess.run([str(sfx.ff), '-v', 'error', '-f', 'lavfi', '-i', 'testsrc=s=180x320:r=30:d=2', '-i', str(Path(d)/'a.wav'), '-c:a', 'aac', '-b:a', '256k', '-pix_fmt', 'yuv420p', '-shortest', str(Path(d)/'f.mp4')], check=True)
            return gates.check(Path(d)/'f.mp4', dict(project=dict(width=180, height=320, fps=30, durationFrames=60), scenes=[dict(id='s', startFrame=0, durationFrames=60)],
                                                     tracks=[dict(kind='visual', layers=[dict(id='v', sceneId='s', file='x.mp4', startFrame=0, durationFrames=60)]), dict(kind='audio', layers=[])]))

    def test_a_mix_half_a_decibel_too_loud_is_stopped(self):
        r = self.measure(.5)
        self.assertTrue(r['blocked'])
        self.assertAlmostEqual(r['gate1']['facts']['truePeak'], .5, delta=.2)
        self.assertIn('true peak', gates.loud(dict(gates=r)))

    def test_a_mix_below_the_limit_goes_on(self):
        r = self.measure(-1)
        self.assertFalse(any('sound' in x['what'] or 'loud' in x['what'] for x in r['gate1']['defects']))
        self.assertIsNone(gates.loud(dict(gates=r)))

    def test_a_peak_between_the_samples_counts(self):
        x = np.sin(2*np.pi*12000*np.arange(4800)/SR+np.pi/4)
        self.assertGreater(gates.truepeak(np.stack([x, x], 1)*1.2), 1.)
        self.assertLess(np.abs(x*1.2).max(), .86)

    def test_the_statement_says_only_what_was_measured(self):
        r = dict(loudness=-14.2, truePeak=-1., onTime=2, ties=[dict(sure=True), dict(sure=False)])
        self.assertEqual(listen.statement(r), 'Measured by a program: loudness -14.2 LUFS, true peak -1.0 dB, 2 of 2 tied things within one frame of the music, 1 of them on a beat that is unsure. No person has listened')


if __name__ == '__main__': unittest.main()
