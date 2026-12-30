"""The five effects, their limits, and quality gates 1 and 2. Uses generated pictures only."""
import copy, json, tempfile, unittest, wave
from pathlib import Path
import numpy as np
from PIL import Image
import edit, effects, gates, sample_effects, steady, storyboard, story
from test_phase_story import MOMENTS, SIGNALS, concept

SAMPLES = edit.root/'samples/effects'
PROJECT = dict(id='x', width=1080, height=1920, fps=30, durationFrames=90)


def pair(a, b, kind, **k):
    """Two shots of 45 frames joined by one effect."""
    clip = lambda i, f: dict(id=f'v{i}', sceneId=f's{i}', file=f, startFrame=45*i, durationFrames=45)
    return dict(selects=[clip(0, a), clip(1, b)], board=[dict(id=f's{i}', startFrame=45*i, durationFrames=45) for i in (0, 1)], treatment=[],
                joins=[dict(dict(sceneId='s1', type=kind, reason='test'), **k)])


def fit(*a, **k):
    return effects.resolve(pair(*a, **k), SAMPLES, PROJECT)[0]['effect']


def film(level, cuts=(), n=60):
    """A flat film whose brightness follows a list."""
    t = dict(project=dict(PROJECT, durationFrames=n), tracks=[], scenes=[dict(id='s0', startFrame=0, durationFrames=n)])
    f = np.zeros((n, 48, 27, 3), np.uint8)+(np.asarray(level)[:, None, None, None]).astype(np.uint8)
    return t, f


class Effects(unittest.TestCase):
    def test_whip_follows_the_camera(self):
        self.assertEqual(fit('turn-a.mp4', 'turn-b.mp4', 'whip')['direction'], 'right')
        with self.assertRaisesRegex(ValueError, 'plan says left'):
            fit('turn-a.mp4', 'turn-b.mp4', 'whip', direction='left')
        with self.assertRaisesRegex(ValueError, 'camera is still'):
            fit('ride-30.mp4', 'ride-30.mp4', 'whip')

    def test_whip_refuses_opposite_turns(self):
        a = effects.grab(dict(file='turn-a.mp4'), SAMPLES, PROJECT, list(range(15)))
        self.assertEqual(effects.turning(effects.drift(a)), 'right')
        self.assertEqual(effects.turning(effects.drift(a[::-1])), 'left')
        with self.assertRaisesRegex(ValueError, 'and then'):
            back = iter([a, a[::-1]])
            keep, effects.grab = effects.grab, lambda *x: next(back)
            try:
                fit('turn-a.mp4', 'turn-b.mp4', 'whip')
            finally:
                effects.grab = keep

    def test_flash_is_gentler_on_bright_shots(self):
        dark, light = Image.new('RGB', (90, 160), '#202020'), Image.new('RGB', (90, 160), '#d0d0d0')
        keep = effects.grab
        self.addCleanup(setattr, effects, 'grab', keep)
        peak = {}
        for n, im in dict(dark=dark, light=light).items():
            effects.grab = lambda *a, im=im: [im]*15
            e = fit('a', 'b', 'flash')
            peak[n] = np.asarray(effects.draw(im, e, 0)).mean()/255
            self.assertLess(np.asarray(effects.draw(im, e, e['after'])).mean()-np.asarray(im).mean(), 1)
            self.assertLess(peak[n], .97)
        self.assertLess(peak['dark'], .8)

    def test_leak_takes_its_colour_from_the_shots(self):
        blue, red = [[Image.new('RGB', (90, 160), c)] for c in ('#3060c0', '#c04030')]
        a, b = effects.warmth(blue)[0], effects.warmth(red)[0]
        self.assertGreater(int(a[5:], 16), int(b[5:], 16))
        self.assertEqual(a[1:3], 'ff')  # still warm light

    def test_zoom_needs_a_subject_in_both_shots(self):
        with self.assertRaisesRegex(ValueError, 'aimIn'):
            fit('turn-a.mp4', 'turn-b.mp4', 'zoom', aimOut=[.5, .5])
        e = fit('turn-a.mp4', 'turn-b.mp4', 'zoom', aimOut=[.3, .3], aimIn=[.6, .4])
        aim, pos, scale = effects.place(e, 0, True)
        self.assertEqual((aim.tolist(), pos.tolist()), ([.3, .3], [.6, .4]))  # the first subject reaches the second one's place
        self.assertGreater(scale, 1.5)

    def test_moving_effects_start_and_end_on_the_plain_picture(self):
        for kind, k in (('whip', {}), ('zoom', dict(aimOut=[.3, .3], aimIn=[.6, .4]))):
            e = fit('turn-a.mp4', 'turn-b.mp4', kind, **k)
            for t, out in ((-e['before'], True), (e['after'], False)):
                aim, pos, scale = effects.place(e, t, out)
                self.assertTrue(np.allclose(aim, pos) and scale == 1)

    def test_dials_and_reasons(self):
        d = pair('turn-a.mp4', 'turn-b.mp4', 'whip')
        d['treatment'] = [dict(dials=dict(motionIntensity=1))]
        with self.assertRaisesRegex(ValueError, 'calm film'):
            effects.resolve(d, SAMPLES, PROJECT)
        d['treatment'] = [dict(dials=dict(motionIntensity=9))]
        strong = effects.resolve(d, SAMPLES, PROJECT)[0]['effect']['distance']
        self.assertGreater(strong, fit('turn-a.mp4', 'turn-b.mp4', 'whip')['distance'])
        with self.assertRaisesRegex(ValueError, 'why'):
            fit('turn-a.mp4', 'turn-b.mp4', 'flash', reason=' ')


class Speed(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=edit.home/'workspace')
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)

    def entry(self, fps, speed, frames):
        return dict(sceneId='s1', file=f'ride-{fps}.mp4', start=.2, frames=frames, size=[270, 480], closer=1, focus=[[.2, .5, .5]], hold=True, speed=speed, sound='both')

    def rider(self, p):
        """Where the rider's shirt is in every film frame."""
        out = []
        for f in steady.decode(p, 0, 9, (270, 480), 'rgb24'):
            y, x = np.nonzero((np.abs(f.astype(int)-[46, 196, 182]).max(-1) < 45))
            out.append(x.mean() if len(x) > 20 else np.nan)
        return np.array(out)

    def make(self, fps, speed, seconds):
        n = round(float(steady.clock(speed, .2, .2+seconds)[1][-1])*30)
        e = self.entry(fps, speed, n)
        steady.make(SAMPLES/e['file'], self.d/'o.mp4', e, (540, 960), fps)
        return e, n, self.rider(self.d/'o.mp4')

    def test_ramp_is_smooth_at_60(self):
        e, n, x = self.make(60, [[.6, 2.5], [1.4, 2.5], [1.8, .5], [2.6, .5]], 2.4)
        want = -30+330*(.2+steady.source_at(e, np.arange(len(x))/30))/4
        ok = ~np.isnan(x)
        self.assertGreater(ok.sum(), n*.7)
        inside = ok & (want > 20) & (want < 250)
        self.assertLess(np.abs(x-want)[inside].max(), 2.5)  # half a real frame at most, plus measuring error
        self.assertGreater(np.diff(x[inside]).min(), .3)    # never stops, never steps back

    def test_30_fps_speeds_up_smoothly_but_may_not_slow_down(self):
        e, n, x = self.make(30, [[.2, 1], [1, 3], [2, 3], [2.8, 1]], 3)
        self.assertGreater(np.nanmin(np.diff(x[:n])[3:-3]), .5)
        with self.assertRaisesRegex(ValueError, '30 real frames a second'):
            self.make(30, [[.6, 1], [1, .5]], 1.5)

    def test_a_refusal_comes_early_and_says_what_works(self):
        speed = [[.2, 1], [.7, 1], [1, .5]]
        n = lambda s: round(float(steady.clock(s, .2, 1.8)[1][-1])*30)
        self.assertIsNone(steady.refused(SAMPLES/'ride-60.mp4', self.entry(60, speed, n(speed))))
        why = steady.refused(SAMPLES/'ride-30.mp4', self.entry(30, speed, n(speed)))
        self.assertIn('30 real frames a second', why)
        with self.assertRaisesRegex(ValueError, '30 real frames a second'): self.make(30, speed, 1.6)
        # Half a second in which a 60 fps phone recorded nothing.
        kept = np.array([k for k in range(200) if not 40 < k < 70])
        e = self.entry(60, [[.2, 1], [2.8, 1]], 60)
        self.assertIsNone(steady.real_frames(e, kept, 60, 30)[1])
        self.assertIn('recorded nothing between 0.87 and 1.37 s', steady.too_slow(e, kept, 60, 30))

    def test_sound_follows_the_speed(self):
        e = self.entry(60, [[.2, 3], [1.4, 3], [1.8, .5], [2.6, .5]], 60)
        for kind in ('bend', 'air'):
            steady.sound(SAMPLES/e['file'], self.d/'s.wav', dict(e, sound=kind))
            with wave.open(str(self.d/'s.wav')) as w:
                self.assertEqual(w.getnframes(), 96000)
                a = np.frombuffer(w.readframes(96000), '<i2').reshape(-1, 2)[:, 0]/32768
            self.assertLessEqual(np.abs(a).max(), .81)
            first, last = a[2400:16000], a[-24000:]
            if kind == 'bend':  # the 620 Hz tick rises to three times and falls to half its pitch
                pitch = lambda v: np.fft.rfftfreq(len(v), 1/48000)[np.abs(np.fft.rfft(v)).argmax()]
                self.assertLess(abs(pitch(first)-1860), 60)
                self.assertLess(abs(pitch(last)-310), 20)
            else:
                self.assertGreater(first.std(), 8*last.std())

    def test_a_ramp_must_choose_its_sound(self):
        e = self.entry(60, [[.2, 2]], 30)
        d = dict(mix=[])
        steady.ramps(dict(steady=[e], decisions=d))
        with self.assertRaisesRegex(ValueError, 'sound choice'):
            steady.ramps(dict(steady=[{k: v for k, v in e.items() if k != 'sound'}], decisions=d))
        with self.assertRaisesRegex(ValueError, 'drift'):
            steady.ramps(dict(steady=[e], decisions=dict(mix=[dict(sceneId='s1', file=e['file'])])))

    def test_older_steadied_files_keep_their_names(self):
        e = dict(sceneId='s1-x', file='a.mp4', start=0, frames=24, size=[216, 384], closer=1, focus=[[0, .5, .5]])
        self.assertEqual(steady.shutter(e, np.arange(9), np.arange(3), 60, 30), [[(0, 0)], [(1, 1)], [(2, 2)]])
        self.assertTrue((steady.source_at(e, np.arange(3)/30) == np.arange(3)/30).all())


class Gates(unittest.TestCase):
    def test_flashes_are_counted(self):
        for times, count in ((1, 1), (3, 3), (5, 5)):
            v = np.full(60, 60)
            for i in range(times):
                v[10+i*5:12+i*5] = 230
            t, f = film(v)
            self.assertEqual(gates.flashes(f, 30)[0], count)
        t, f = film(np.linspace(20, 240, 60))
        self.assertEqual(gates.flashes(f, 30)[0], 0)

    def test_flash_in_a_real_render_shape(self):
        e = fit('turn-a.mp4', 'turn-b.mp4', 'flash')
        im = effects.grab(dict(file='turn-a.mp4'), SAMPLES, PROJECT, [0])[0]
        f = np.stack([np.asarray(effects.draw(im, e, k)) if -2 <= k < 7 else np.asarray(im) for k in range(-20, 20)])
        self.assertEqual(gates.flashes(f, 30)[0], 1)

    def test_still_pictures_that_fill_the_screen_may_stand_still(self):
        t, f = film(np.full(60, 0))
        f[:] = np.random.default_rng(0).integers(100, 125, f.shape)
        f[30:45] = f[30]
        t['project'].update(width=1080, height=1920)
        said = lambda path, *layers: ' '.join(d['what'] for d in gates.technical(path, dict(t, tracks=[dict(kind='visual', layers=[dict(sceneId='s0', file='a.mp4')]), dict(kind='image', layers=list(layers))]), f)[1])
        half = lambda y, file='a.png', **k: dict(dict(sceneId='s0', file=file, x=0, y=y, width=1080, height=960, startFrame=28, durationFrames=20), **k)
        with tempfile.TemporaryDirectory() as d:
            (Path(d)/'assets').mkdir()
            Image.new('RGB', (54, 48)).save(Path(d)/'assets/a.png'); Image.new('RGBA', (54, 48), (0, 0, 0, 90)).save(Path(d)/'assets/b.png')
            film_ = Path(d)/'preview.mp4'
            self.assertNotIn('stands still', said(film_, half(0), half(960)))
            for wrong in ((half(0),), (half(0), half(960, 'b.png')), (half(0), half(960, opacity=.5)), (half(0), half(960, 'gone.png')), (half(0), half(960, durationFrames=5))):      # part of the clip can be seen
                self.assertIn('stands still', said(film_, *wrong))

    def test_picture_faults_are_found(self):
        rng = np.random.default_rng(0)
        t, f = film(np.full(60, 0))
        t['tracks'] = [dict(kind='visual', layers=[dict(sceneId='s0', file='a.mp4')])]
        f[:] = rng.integers(100, 125, f.shape)
        good = f.copy()
        self.assertEqual(gates.technical(Path('x'), t, good)[1], [])
        self.assertEqual(gates.visual(t, good, None)[0], [])
        f[20:23], f[30:45] = 0, f[30]
        what = ' '.join(d['what'] for d in gates.technical(Path('x'), t, f)[1])
        self.assertIn('3 black frames', what)
        self.assertIn('stands still for 14 frames', what)
        good[10:14, :, -1] = (20, 20, 15)
        self.assertIn('background shows', gates.visual(t, good, None)[0][0]['what'])

    def test_planned_black_is_no_fault_but_a_gap_is(self):
        rng = np.random.default_rng(0)
        t, f = film(np.full(90, 0), n=90)
        t['tracks'] = [dict(kind='visual', layers=[dict(sceneId='s0', file='a.mp4', startFrame=0, durationFrames=90)])]
        t['project'].update(fadeIn=10, fadeOut=20)
        t['scenes'] = [dict(id='s0', startFrame=0, durationFrames=40), dict(id='s1', startFrame=40, durationFrames=50, cutEffect=dict(type='fade', before=12, after=12))]
        light = effects.shade(t)
        self.assertEqual([float(light[i]) for i in (0, 39, 40, 89, 25, 60)], [0, 0, 0, 0, 1, 1])
        f = (rng.integers(100, 125, f.shape)*light[:, None, None, None]).round().astype(np.uint8)
        self.assertEqual(gates.technical(Path('x'), t, f)[1], [])
        with tempfile.TemporaryDirectory() as tmp: self.assertEqual(gates.visual(t, f, Path(tmp)/'joins.jpg')[0], [])
        gap = f.copy()
        gap[34:46] = 0         # the picture is missing around the fade
        self.assertIn('black frames', ' '.join(d['what'] for d in gates.technical(Path('x'), t, gap)[1]))
        plain = dict(t, project=dict(t['project']), scenes=t['scenes'][:1])
        for k in ('fadeIn', 'fadeOut'): plain['project'].pop(k)
        self.assertGreaterEqual(len([d for d in gates.technical(Path('x'), plain, f)[1] if 'black' in d['what']]), 3)

    def test_every_join_must_be_looked_at(self):
        qa = dict(gates=dict(gate2=dict(lookAt=[dict(sceneId='b'), dict(sceneId='c')])))
        self.assertIn('Look at every join', gates.viewed(qa, None, 'h')[0])
        seen = dict(preview='h', viewed=[dict(id='b', saw='Clean')])
        self.assertEqual(gates.viewed(qa, seen, 'h'), ['Not looked at yet: c'])
        seen['viewed'].append(dict(id='c', saw='Clean'))
        self.assertEqual(gates.viewed(qa, seen, 'h'), [])
        self.assertEqual(len(gates.viewed(qa, seen, 'other')), 1)
        self.assertEqual(len(gates.viewed(qa, dict(seen, defects=[dict(severity='serious', time=1, what='x')]), 'h')), 1)


class Plans(unittest.TestCase):
    def test_storyboard_draws_the_effects(self):
        plan = sample_effects.plan()
        d, p = plan['decisions'], plan['project']
        self.assertEqual([j['type'] for j in d['joins']], ['whip', 'flash', 'leak', 'zoom'])
        ramp = plan['steady'][0]
        self.assertEqual(ramp['frames'], round(float(steady.clock(ramp['speed'], .2, 3.6)[1][-1])*30))
        self.assertTrue(any(l['file'] == steady.sound_name(ramp) for l in d['mix']))
        two = pair('turn-a.mp4', 'turn-b.mp4', 'zoom', aimOut=[.3, .3], aimIn=[.6, .4])
        t = dict(project=PROJECT, scenes=[dict(two['board'][0]), dict(two['board'][1], cutEffect=effects.resolve(two, SAMPLES, PROJECT)[0]['effect'])], tracks=[dict(kind='visual', layers=two['selects'])])
        with tempfile.TemporaryDirectory(dir=edit.home/'workspace') as tmp:
            job = Path(tmp)/'job'/'v001'
            job.mkdir(parents=True)
            import shutil
            shutil.copytree(SAMPLES, job/'assets')
            two['treatment'] = [dict(title='x'), dict(shots=[dict(sceneId=s, what='x', job='y') for s in ('s0', 's1')])]
            e = storyboard.build(job, t, dict(decisions=two), 'k')
            text = (job/e['file']).read_text(encoding='utf8')
        self.assertEqual(text.count('<img'), 12)
        self.assertIn('Zoom-through', text)
        self.assertIn('Approximate drawing', text)

    def test_story_needs_reasons(self):
        a, b = concept('a', ['a', 'b', 'c'], 'q1'), concept('b', ['d', 'e', 'f'], 'q2')
        base = len(story.check(dict(concepts=[a, b], choice=dict(ranking=[], reason='x')), MOMENTS, SIGNALS))
        a['shots'][1]['effect'] = dict(type='flash')
        self.assertEqual(len(story.check(dict(concepts=[a, b], choice=dict(ranking=[], reason='x')), MOMENTS, SIGNALS)), base+2)


if __name__ == '__main__':
    unittest.main()
