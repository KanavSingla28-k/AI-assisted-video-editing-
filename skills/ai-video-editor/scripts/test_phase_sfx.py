"""The sound designer: moments from a plan, free sounds, nothing unheard, on its frame and below the voice. No network and no real person."""
import copy, json, tempfile, unittest, wave
from pathlib import Path
from unittest import mock
import numpy as np
import sfx

HZ = sfx.HZ


def tone(path, seconds=.3, lead=.1, pitch=600, tail=0., loud=.5):
    """A decaying note after some silence."""
    t = np.arange(int(seconds*HZ))/HZ
    x = np.concatenate([np.zeros(int(lead*HZ)), loud*np.sin(2*np.pi*pitch*t)*np.exp(-14*t), np.zeros(int(tail*HZ))])
    with wave.open(str(path), 'wb') as w:
        w.setparams((1, 2, HZ, 0, 'NONE', 'NONE'))
        w.writeframes((x*32767).astype('<i2').tobytes())
    return path


def plan(texts=(), mix=(), joins=(), motion=()):
    return dict(project=dict(durationFrames=300, fps=30), decisions=dict(type=list(texts), mix=list(mix), joins=list(joins), motion=list(motion), layout=[], treatment=[],
                board=[dict(id='s1', startFrame=0, durationFrames=150), dict(id='s2', startFrame=150, durationFrames=150)]))


def text(id, at, **k): return dict(id=id, sceneId='s1', startFrame=at, durationFrames=20, text=id, **k)


def answer(n=9, licence='cc0', seconds=1.):
    return json.dumps(dict(results=[dict(id=f'c{i}', title=f'Pop {i}', creator='Someone', license=licence, license_version='4.0', license_url='https://x.org/l', foreign_landing_url='https://x.org/p',
                                         url=f'https://x.org/{i}.wav', duration=int(seconds*1000), filesize=9000, source='test', mature=False) for i in range(n)])).encode()


def hum(path, loud=.3, seconds=10):
    """Steady sound, for clips and songs."""
    x = loud*np.sin(2*np.pi*300*np.arange(seconds*HZ)/HZ)
    with wave.open(str(path), 'wb') as w:
        w.setparams((1, 2, HZ, 0, 'NONE', 'NONE'))
        w.writeframes((x*32767).astype('<i2').tobytes())


class Listening(unittest.TestCase):
    """The ears for clips and the whole mix. They ask, and a failure to hear is never taken for silence."""
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.job = Path(t.name)/'job'
        (self.job/'understanding').mkdir(parents=True)
        (self.job/'assets').mkdir()
        for n in ('song.wav', 'party.wav', 'street.wav'): hum(self.job/'assets'/n)
        self.said = {'song.wav': dict(Music=.8), 'party.wav': dict(Music=.6, Speech=.3), 'street.wav': dict(Vehicle=.7, Music=.1)}
        self.calls = []

    def layer(self, file, start=0, length=300, volume=1, **k): return dict(id=file[:4], sceneId='s1', file=file, startFrame=start, durationFrames=length, volume=volume, **k)

    def ear(self, ask, back):
        rows = sfx.read(ask)
        self.calls.append(len(rows))
        for _, f in rows: self.assertTrue(Path(f).is_file())
        back.write_text(json.dumps({k: self.said[k.split('|')[0]] for k, _ in rows}))

    def clashes(self, *mix):
        p = plan(mix=mix)
        return sfx.clashes(p, self.job/'assets', sfx.hear(self.job, p, listener=self.ear))

    def test_two_songs_at_once_are_named_with_their_time(self):
        out = self.clashes(self.layer('song.wav'), self.layer('party.wav', 60, 90))
        self.assertEqual(len(out), 1)
        self.assertRegex(out[0], r'^0:02.00 to 0:05.00: song.wav and party.wav')

    def test_what_is_no_clash(self):
        song = self.layer('song.wav')
        self.assertEqual(self.clashes(song, self.layer('street.wav', 60, 90)), [])                      # no music in it
        self.assertEqual(self.clashes(song, self.layer('party.wav', 60, 90, .02)), [])                  # far under the song
        self.assertEqual(self.clashes(song, self.layer('party.wav', 60, 10)), [])                       # over before anybody notices
        self.assertEqual(self.clashes(self.layer('song.wav', 0, 100), self.layer('party.wav', 100, 90)), [])   # one after the other
        self.assertEqual(self.clashes(song, dict(self.layer('song.wav', 60, 90), id='again')), [])      # the same recording
        quiet = dict(volume=[dict(frame=0, value=1), dict(frame=55, value=1), dict(frame=60, value=0), dict(frame=150, value=0), dict(frame=155, value=1)])
        self.assertEqual(self.clashes(self.layer('song.wav', keyframes=quiet), self.layer('party.wav', 62, 86)), [])   # the song has stepped aside

    def test_a_short_break_does_not_ask_twice(self):
        dip = dict(volume=[dict(frame=0, value=1), dict(frame=40, value=1), dict(frame=41, value=0), dict(frame=60, value=0), dict(frame=61, value=1)])
        self.assertEqual(len(self.clashes(self.layer('song.wav'), self.layer('party.wav', 60, 120, keyframes=dip))), 1)

    def test_a_clip_nobody_could_hear_is_said(self):
        self.said['party.wav'] = dict(error='broken')
        out = self.clashes(self.layer('song.wav'), self.layer('party.wav', 60, 90))
        self.assertEqual(len(out), 1)
        self.assertIn('party.wav could not be heard', out[0])
        self.said['party.wav'] = dict(Music=.6)
        self.assertIn('two songs', self.clashes(self.layer('song.wav'), self.layer('party.wav', 60, 90))[0])
        self.assertEqual(self.calls, [2, 1])                                  # only what failed is heard again

    def test_lost_sounds(self):
        cue = lambda kind, status, up: dict(kind=kind, status=status, event_prominence_db=up)
        heard = dict(sync=dict(cues=dict(items=[cue('bruh', 'OK', .3), cue('sigh', 'no sound', None), cue('boing', 'OK', 21.), cue('pop', 'near', 3.)])))
        out = sfx.lost(heard, [dict(what='bruh', at='0:09.13')])
        self.assertEqual([x.split(':')[0:2] for x in out][0], ['0', '09.13 bruh'])
        self.assertEqual(len(out), 2)
        self.assertEqual(sfx.lost({}, []), [])

    def test_the_editor_is_told_before_the_person_sees_it(self):
        p = plan(mix=[self.layer('song.wav'), self.layer('party.wav', 60, 90)])
        self.assertIn('--hear', sfx.tell(self.job, p)[0])
        sfx.hear(self.job, p, listener=self.ear)
        self.assertIn('two songs', sfx.tell(self.job, p)[0])
        self.assertEqual(sfx.tell(self.job, plan(mix=[self.layer('song.wav')])), [])
        self.assertIn('--check', sfx.tell(self.job, p, 'abc')[0])
        (self.job/'sfx-check.json').write_text(json.dumps(dict(sha256='abc', rows=[])))           # measured, but Earshot was away
        self.assertIn('--check', sfx.tell(self.job, p, 'abc')[0])
        (self.job/'sfx-check.json').write_text(json.dumps(dict(sha256='abc', ask=['a joke is lost'])))
        self.assertEqual(sfx.tell(self.job, p, 'abc'), ['Listen again: a joke is lost'])
        self.assertIn('--check', sfx.tell(self.job, p, 'next preview')[0])


class Sounds(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = Path(t.name)
        self.job = self.dir/'job'
        (self.job/'understanding').mkdir(parents=True)
        (self.job/'assets').mkdir()
        p = mock.patch.object(sfx, 'LIBRARY', self.dir/'library')
        p.start()
        self.addCleanup(p.stop)

    def ready(self, p, verdict='strong', sounds='real or pro-produced', pitches=(500, 700, 900)):
        """Moments with downloaded and judged sounds, each picking another one."""
        (self.job/'plan.json').write_text(json.dumps(p))
        sfx.start(self.job)
        data = sfx.read(self.job/'understanding/sfx.json')
        sfx.search(data, lambda u, n: answer())
        sfx.download(data, lambda u, n: tone(self.dir/'x.wav', pitch=500+100*int(u[-5])).read_bytes())
        def hear(a, b): b.write_text(json.dumps({k: dict(want=w, z=3.5, verdict=verdict, closest=['a drum'], real=.9, sounds=sounds) for k, _, w in json.loads(a.read_text())}))
        sfx.listen(self.job, data, hear)
        for i, m in enumerate(data['moments']):
            if m['use']: m['pick'] = m['candidates'][0]
        return data

    def test_moments_come_from_the_plan(self):
        ms = sfx.moments(plan([text('big-1', 10, behind=True), text('caption-1', 60), text('title', 90)], [dict(id='a', sceneId='s1', file='swoosh.wav', startFrame=7), dict(id='own', sceneId='s1', file='clip.mp4', startFrame=0)],
                              [dict(sceneId='s2', type='whip'), ], [dict(id='line', sceneId='s1', startFrame=120, shape='underline', entrance=dict(preset='draw'))]))
        self.assertEqual([m['id'] for m in ms], ['text:big-1', 'text:title', 'graphic:line', 'join:s2'])     # captions belong to the voice
        self.assertEqual((ms[0]['now'], ms[0]['strength'], ms[3]['align'], ms[3]['frame']), (['a'], 3, 'peak', 150))

    def test_two_close_moments_keep_the_stronger(self):
        ms = sfx.moments(plan([text('small', 20), text('big', 30, behind=True), text('later', 45)]))
        self.assertEqual([m['use'] for m in ms], [False, True, True])
        self.assertIn('text:big', ms[0]['why'])

    def test_a_stressed_word_wins_over_an_ordinary_one(self):
        ms = sfx.moments(plan([text('word-1', 20), text('word-2', 30, font='italic'), text('word-3', 90)], [dict(id='c', sceneId='s1', file='click.wav', startFrame=20)]))
        self.assertEqual([m['use'] for m in ms], [False, True, False])
        self.assertIn('voice', ms[2]['why'])

    def test_a_film_is_not_filled_with_sounds(self):
        many = plan([text(f'w{i}', 5+20*i, font='italic') for i in range(14)])
        many['decisions']['type'][3]['behind'] = True
        (self.job/'plan.json').write_text(json.dumps(many))
        ms = sfx.start(self.job)
        used = [m for m in ms if m['use']]
        self.assertEqual([sfx.sort(m) for m in used].count('pop'), 3)          # different files of one sort still sound the same
        self.assertTrue(ms[3]['use'])                                         # the strongest is never the one that goes
        self.assertTrue(all('too many' in m['why'] for m in ms if not m['use']))
        self.assertGreater(used[-1]['frame']-used[0]['frame'], 120)            # and what is left is spread out
        self.assertEqual((sfx.most(14), sfx.most(4), sfx.most(30)), ((9, 3), (3, 3), (20, 5)))
        data = sfx.read(self.job/'understanding/sfx.json')
        data['more'] = 'put a sound on every word'
        (self.job/'understanding/sfx.json').write_text(json.dumps(data))
        self.assertEqual(sum(m['use'] for m in sfx.start(self.job)), 14)

    def test_too_many_by_hand_are_refused(self):
        p = plan([text(f'w{i}', 20+60*i) for i in range(4)])
        data = self.ready(p)
        for m in data['moments']: m.update(use=True, mine=True, keep=True)
        with self.assertRaisesRegex(ValueError, '4 pop sounds are too many'): sfx.place(p, data, None, self.job/'assets')
        data['more'] = 'more pops please'
        sfx.place(p, data, None, self.job/'assets')

    def test_sounds_of_the_last_films_are_not_used_again(self):
        p = plan([text('a', 60)])
        data = self.ready(p)
        used = data['ready'][sfx.slot(data['moments'][0], 'c0')]['file']
        def film(name, parent=None):
            j = self.dir/'jobs'/name/'v001'
            j.mkdir(parents=True)
            (j/'plan.json').write_text(json.dumps(plan(mix=[dict(id='sfx-1', file=used)])))
            (j/'approvals.json').write_text(json.dumps(dict(preview=dict(time='2026-01-01'))))
            if parent: (j/'revision.json').write_text(json.dumps(dict(parent=str(parent))))
            return j
        film('version-two', self.job)
        self.assertEqual(sfx.recent(self.job, self.dir/'jobs'), {})            # a revision is the same film
        film('other')
        data['lately'] = sfx.recent(self.job, self.dir/'jobs')
        self.assertEqual(data['lately'], {used: 'other', 'c0': 'other'})
        with self.assertRaisesRegex(ValueError, 'last films'): sfx.place(copy.deepcopy(p), data, None, self.job/'assets')
        data['moments'][0]['again'] = 'the sound is the sign of this series'
        sfx.place(copy.deepcopy(p), data, None, self.job/'assets')
        fresh = dict(moments=sfx.moments(p), lately=data['lately'])
        self.assertNotIn('c0', sfx.search(fresh, lambda u, n: answer())['moments'][0]['candidates'])

    def test_a_search_is_shared_and_kept(self):
        calls = []
        def get(u, n): calls.append(u); return answer()
        data = dict(moments=sfx.moments(plan([text('a', 0), text('b', 60), text('c', 120)])))
        sfx.search(data, get); sfx.search(data, get)
        self.assertEqual(len(calls), 1)
        got = [c for m in data['moments'] for c in m['candidates']]
        self.assertEqual((len(got), len(set(got))), (9, 9))
        self.assertIn('license=cc0%2Cpdm%2Cby&', calls[0])

    def test_a_thin_search_is_tried_with_fewer_words(self):
        calls = []
        def get(u, n): calls.append(u); return answer(1 if 'soft+pop' in u else 5)
        data = sfx.search(dict(moments=sfx.moments(plan([text('a', 0)]))), get)
        self.assertEqual((len(calls), data['moments'][0]['candidates']), (2, ['c0', 'c1', 'c2']))

    def test_other_licences_and_long_files_are_left_out(self):
        data = dict(moments=sfx.moments(plan([text('a', 0)])))
        sfx.search(data, lambda u, n: answer(licence='by-nc'))
        self.assertEqual(data['moments'][0]['candidates'], [])
        data['moments'][0]['search'] = 'other words'
        sfx.search(data, lambda u, n: answer(seconds=9))
        self.assertEqual(data['moments'][0]['candidates'], [])

    def test_a_sound_is_trimmed_to_whole_frames(self):
        y, f = sfx.tidy(sfx.pcm(tone(self.dir/'a.wav', lead=.8, tail=1.5)))
        self.assertEqual(len(y) % 1600, 0)
        self.assertLess(f['frames'], 14)
        self.assertAlmostEqual(sfx.tidy(sfx.pcm(tone(self.dir/'q.wav', loud=.01)))[1]['peak'], .8, 2)
        first = np.flatnonzero(np.abs(y).max(1) > .2)[0]
        self.assertLess(abs(first-f['sync']*1600), 400)
        with self.assertRaisesRegex(ValueError, 'too long'): sfx.tidy(np.random.default_rng(1).normal(0, .1, (HZ*4, 2)))
        self.assertLessEqual(sfx.tidy(np.random.default_rng(1).normal(0, .1, (HZ*4, 2)), cut=True)[1]['frames'], 61)
        with self.assertRaisesRegex(ValueError, 'silent'): sfx.tidy(np.zeros((HZ, 2)))

    def test_a_lost_connection_is_not_a_refusal(self):
        data = dict(moments=sfx.moments(plan([text('a', 0)])))
        sfx.search(data, lambda u, n: answer())
        def broken(u, n): raise OSError('gone')
        with mock.patch('builtins.print'): sfx.download(data, broken)
        self.assertEqual((data['ready'], len(sfx.wanted(data))), ({}, 3))

    def test_nothing_unheard_is_placed(self):
        data = self.ready(plan([text('a', 60)]))
        data['heard'] = {}
        data['moments'][0]['pickWhy'] = 'trust me'
        with self.assertRaisesRegex(ValueError, 'nobody has heard'): sfx.place(plan([text('a', 60)]), data, None, self.job/'assets')
        with mock.patch.object(sfx, 'ears', lambda: None), self.assertRaisesRegex(ValueError, 'not connected'): sfx.listen(self.job, data)

    def test_a_poor_sound_needs_a_reason(self):
        p = plan([text('a', 60)])
        data = self.ready(p, 'no match', 'likely code-synthesized')
        with self.assertRaisesRegex(ValueError, 'cheap'): sfx.place(p, data, None, self.job/'assets')
        data['moments'][0]['pickWhy'] = 'the film is about old computers'
        sfx.place(p, data, None, self.job/'assets')

    def test_the_same_sound_is_not_repeated(self):
        p = plan([text('a', 60), text('b', 120)])
        data = self.ready(p)
        data['moments'][1].update(candidates=data['moments'][0]['candidates'], pick=data['moments'][0]['pick'])
        for k in list(data['heard']):
            if k.startswith('text:a|'): data['heard'][k.replace('text:a', 'text:b')] = data['heard'][k]
        with self.assertRaisesRegex(ValueError, 'same sound one after the other'): sfx.place(p, data, None, self.job/'assets')

    def test_placed_on_the_frame_below_the_voice_and_found_again(self):
        voice = tone(self.job/'assets/talk.wav', 8, 0, 220, loud=.4)
        x = np.sin(2*np.pi*220*np.arange(HZ*8)/HZ)*.4
        with wave.open(str(voice), 'wb') as w: w.setparams((1, 2, HZ, 0, 'NONE', 'NONE')); w.writeframes((x*32767).astype('<i2').tobytes())
        p = plan([text('a', 60), text('b', 200)], [dict(id='v', sceneId='s1', file='talk.wav', startFrame=0, durationFrames=240, volume=1), dict(id='old', sceneId='s1', file='pop.wav', startFrame=60, durationFrames=8, volume=.5)])
        heard = dict(clips={'talk.wav': dict(words=[dict(text='hello', start=1.5, end=3, sure=.9)])})
        data = self.ready(p)
        sfx.place(p, data, heard, self.job/'assets')
        mix = {l['id']: l for l in p['decisions']['mix']}
        self.assertEqual(set(mix), {'v', 'sfx-1', 'sfx-2'})        # the built-in pop made room
        lib = sfx.index()
        for q, m in zip(data['placed'], data['moments']):
            l = mix[q['layer']]
            self.assertEqual(l['startFrame']+lib[l['file']]['sync'], m['frame'])
            self.assertLess(q['level'], q['voice']-5.9)
        softer, asked = copy.deepcopy(p), copy.deepcopy(data)
        asked['moments'][1]['gain'] = -5
        sfx.place(softer, asked, heard, self.job/'assets')
        self.assertAlmostEqual(asked['placed'][1]['level'], data['placed'][1]['level']-5, delta=.3)
        self.assertEqual(asked['placed'][0], data['placed'][0])        # the other sound is untouched
        self.assertLess(data['placed'][0]['level'], data['placed'][1]['level'])     # further down while somebody speaks
        film = np.zeros(HZ*10)
        for l in mix.values():
            y = sfx.pcm(self.job/'assets/talk.wav' if l['id'] == 'v' else sfx.LIBRARY/l['file']).mean(1)
            late = 4800 if l['id'] == 'sfx-2' else 0
            a = l['startFrame']*1600+late
            film[a:a+len(y)] += y*l['volume']*(0 if l['id'] == 'v' else 1)
        (self.dir/'film.wav').write_bytes(b'x')
        r = sfx.check(self.dir/'film.wav', data, p, lambda f, *_: film[:, None] if f.name == 'film.wav' else sfx.pcm(f))
        self.assertEqual([x['off'] for x in r['rows']], [0, 100])
        self.assertEqual(len(r['problems']), 1)
        self.assertIn('| 0:02.00 |', sfx.report(data))
        # Under a loud voice a sound can only be measured once the voice is taken away.
        voiced = film.copy()
        voiced[:HZ*8] += sfx.pcm(self.job/'assets/talk.wav').mean(1)
        read = lambda f, *_: voiced[:, None] if f.name == 'film.wav' else sfx.pcm(f)
        self.assertIsNone(sfx.check(self.dir/'film.wav', data, p, read)['rows'][0]['off'])
        self.assertEqual(sfx.check(self.dir/'film.wav', data, p, read, self.job/'assets')['rows'][0]['off'], 0)

    def test_the_storyboard_waits_for_the_sounds_of_this_plan(self):
        file, note = self.job/'plan.json', self.job/'understanding/sfx.json'
        def save(p, data=None):
            file.write_text(json.dumps(p))
            if data: note.write_text(json.dumps(data))
        p = plan([text('a', 60), text('b', 200)], [dict(id='old', sceneId='s1', file='pop.wav', startFrame=120, durationFrames=8, volume=.5)])
        self.assertIn('not been decided', sfx.waiting(self.job, p))
        data = self.ready(p)
        self.assertIn('not been decided', sfx.waiting(self.job, p))             # finding the moments is not deciding them
        sfx.place(p, data, None, self.job/'assets')
        save(p, data)
        self.assertIsNone(sfx.waiting(self.job, p))
        moved = copy.deepcopy(p)
        for l in moved['decisions']['type']+moved['decisions']['mix']: l['startFrame'] += 9
        self.assertIsNone(sfx.waiting(self.job, moved))                         # a revision that moves a shot takes its sounds along
        save(moved)
        self.assertEqual([m['frame'] for m in sfx.start(self.job)], [69, 129, 209])     # also the one that replaced a built-in sound
        save(p, data)
        for change, says in ((lambda d: d['type'][0].update(startFrame=70), 'no longer on its moment'), (lambda d: d['type'].append(text('c', 250)), 'text:c is new'), (lambda d: d.update(mix=[]), 'missing'),
                             (lambda d: d['mix'].append(dict(id='x', sceneId='s1', file='slash.wav', startFrame=61, durationFrames=8)), 'built-in')):
            q = copy.deepcopy(p)
            change(q['decisions'])
            self.assertIn(says, sfx.waiting(self.job, q))

    def test_no_sounds_needs_a_reason_and_takes_them_out(self):
        p = plan([text('a', 60)])
        data = self.ready(p)
        sfx.place(p, data, None, self.job/'assets')
        (self.job/'plan.json').write_text(json.dumps(p))
        (self.job/'understanding/sfx.json').write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, 'Say why'): sfx.skip(self.job, ' ')
        sfx.skip(self.job, 'the song carries it')
        p = sfx.read(self.job/'plan.json')
        self.assertEqual((p['decisions']['mix'], sfx.waiting(self.job, p)), ([], None))
        data = sfx.read(self.job/'understanding/sfx.json')
        sfx.place(p, data, None, self.job/'assets')
        self.assertNotIn('skipped', data)                                       # choosing sounds after all ends the skip

    def test_an_empty_moment_needs_a_reason(self):
        p = plan([text('a', 60)])
        data = self.ready(p)
        data['moments'][0].update(use=False, why='')
        with self.assertRaisesRegex(ValueError, 'why it stays empty'): sfx.place(p, data, None, self.job/'assets')

    def test_a_credit_is_asked_for(self):
        s = dict(title='Pop', by='Ann', page='https://x.org/p', licence='by', version='4.0', licenceUrl='https://x.org/l', origin='Openverse')
        self.assertIn('Needs a credit', sfx.licence(s))
        self.assertIn('"Pop" by Ann', sfx.credit(s))

    def test_the_job_gets_the_sound_that_was_picked(self):
        p = plan([text('a', 60)])
        data = self.ready(p)
        sfx.place(p, data, None, self.job/'assets')
        kit = sfx.bundled(p, {}, self.job/'assets', self.job/'sounds.json')
        name = data['placed'][0]['file']
        self.assertEqual((list(kit), kit[name]['role']), ([name], 'bundled'))
        (sfx.LIBRARY/name).write_bytes(b'other')
        with self.assertRaisesRegex(ValueError, 'changed by hand'): sfx.bundled(p, {}, self.job/'assets', self.job/'sounds.json')

    def test_earshot_finds_ffmpeg_and_never_downloads(self):
        with mock.patch.object(sfx, 'ears', lambda: Path('python')), mock.patch.object(sfx.subprocess, 'run', return_value=mock.Mock(returncode=0)) as run: sfx.earshot('pass')
        env = run.call_args.kwargs['env']
        self.assertEqual((env['PATH'].split(sfx.os.pathsep)[0], env['EARSHOT_OFFLINE']), (str(sfx.ff.parent), '1'))

    def test_a_file_refused_by_windows_is_named_as_such(self):
        for said in ('ImportError: DLL load failed: An Application Control policy has blocked this file.', 'OSError: [WinError 4551] torch_cpu.dll'):
            with mock.patch.object(sfx, 'ears', lambda: Path('python')), mock.patch.object(sfx.subprocess, 'run', return_value=mock.Mock(returncode=1, stderr=said)):
                with self.assertRaisesRegex(ValueError, 'Smart App Control'): sfx.earshot('pass')

    def test_long_names_are_shortened(self):
        self.assertEqual(sfx.short('Keyboard, computer, tap, One Keypress_96Khz_Mono_NT5-001.wav'), 'One Keypress')
        self.assertEqual(sfx.short('Whoosh #1'), 'Whoosh #1')

    def test_only_secure_addresses(self):
        with self.assertRaisesRegex(ValueError, 'secure'): sfx.fetch('http://x.org/a.wav', 10)


if __name__ == '__main__': unittest.main()
