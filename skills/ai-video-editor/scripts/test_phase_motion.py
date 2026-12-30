"""Curves, copied movement and pace: the renderer and the storyboard agree, and a known movement is found again."""
import json, re, subprocess, tempfile, unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
import mimic, pace, storyboard
from runtime_paths import ff, root

NEW = ('glide', 'gentleIn', 'lean')
SPOTS = (0, .1, .25, .5, .72, .9, 1)


def film(path, place, n=36, size=(540, 960), light=lambda i: 1):
    """A patterned card over a still, uneven background. place(frame) gives its middle and size, light how visible it is."""
    rng = np.random.default_rng(4)
    ground = Image.fromarray(rng.integers(90, 130, (12, 8, 3), np.uint8)).resize(size, Image.BICUBIC)
    card = Image.fromarray(np.kron(rng.integers(0, 2, (6, 8)), np.ones((40, 40))).astype(np.uint8)*255).convert('RGB')
    run = subprocess.Popen([str(ff), '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{size[0]}x{size[1]}', '-r', '30', '-i', '-', '-c:v', 'libx264', '-crf', '14', '-pix_fmt', 'yuv420p', str(path)], stdin=subprocess.PIPE)
    for i in range(n):
        x, y, s = place(i)
        w, h = 160*s, 120*s
        im, a, b = ground.copy(), x*size[0]-w/2, y*size[1]-h/2
        # Drawn at the exact, uneven position, so a slow movement does not jump from pixel to pixel.
        layer = card.transform(size, Image.AFFINE, (320/w, 0, -a*320/w, 0, 240/h, -b*240/h), Image.BICUBIC)
        inside = Image.new('L', size)
        ImageDraw.Draw(inside).rectangle([a, b, a+w, b+h], fill=round(255*light(i)))
        im.paste(layer, (0, 0), inside)
        run.stdin.write(im.tobytes())
    run.stdin.close()
    run.wait()
    return path


class Motion(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = Path(t.name)

    def test_storyboard_and_renderer_use_the_same_new_curves(self):
        js = (root/'engine/index.jsx').read_text(encoding='utf8')
        part = '\n'.join(re.findall(r'(?m)^(?:const swing=.*|Object\.assign\(ease,.*)$', js))
        got = subprocess.run(['node', '-e', f'const ease={{}};{part}\nconsole.log(JSON.stringify({json.dumps(NEW)}.map(n=>{json.dumps(SPOTS)}.map(ease[n]))))'], capture_output=True, text=True, check=True).stdout
        for name, row in zip(NEW, json.loads(got)): np.testing.assert_allclose(row, [storyboard.easing(name, t) for t in SPOTS], atol=1e-9)
        self.assertAlmostEqual(storyboard.easing('lean', .72), 1.08, 1)

    def test_every_list_of_curves_agrees(self):
        names = json.loads((root/'capabilities.json').read_text(encoding='utf8'))['easings']
        self.assertEqual(tuple(sorted(names)), tuple(sorted(mimic.CURVES)))
        self.assertIn(','.join(f"'{n}'" for n in names), (root/'scripts/validate-timeline.cjs').read_text(encoding='utf8'))
        self.assertIn(json.dumps(names), (root/'schemas/timeline.schema.json').read_text(encoding='utf8'))

    def test_a_known_movement_is_found_again(self):
        known = (('easeOut', 14), ('gentleIn', 16), ('easeInOut', 18))
        def look(k):
            f = film(self.dir/f'{k[0]}.mp4', lambda i: (.3+.35*storyboard.easing(k[0], min(1, max(0, (i-6)/k[1]))), .5, 1))
            return mimic.measure(f, [.502, .4375, .296, .125], 1.1, 0, 1.15)
        with ThreadPoolExecutor(3) as pool: found = list(pool.map(look, known))
        for (name, frames), m in zip(known, found):
            self.assertAlmostEqual(m['x']['to']-m['x']['from_'], .35, 1)
            self.assertLess(abs(m['x']['frames']-frames), 4, name)
            t = np.linspace(0, 1, 11)
            self.assertLess(np.abs(mimic.shapes(m['x']['easing'], t)-mimic.shapes(name, t)).max(), .13, f"{name} read as {m['x']['easing']}")
            self.assertIsNone(m['y'])

    def test_a_growing_thing_is_measured(self):
        f = film(self.dir/'g.mp4', lambda i: (.5, .5, .6+.4*storyboard.easing('glide', min(1, max(0, (i-5)/15)))))
        m = mimic.measure(f, [.352, .4375, .296, .125], 1.1, 0, 1.15)
        self.assertAlmostEqual(m['scale']['from_'], .6, 1)
        self.assertLess(abs(m['scale']['frames']-15), 5)
        self.assertAlmostEqual(mimic.steps(m)['scale'][0][1], .6, 1)

    def test_something_that_appears_from_nothing_is_worked_out_and_said(self):
        f = film(self.dir/'n.mp4', lambda i: (.5, .5+.1*(1-storyboard.easing('easeOut', min(1, i/12))), 1), n=30, light=lambda i: min(1, i/2))
        m = mimic.measure(f, [.352, .4375, .296, .125], .9, 0, .95)
        self.assertTrue(1 <= m['unseen'] <= mimic.HIDDEN)
        self.assertLess(abs(m['y']['from_']-m['y']['to']-.1), .025)
        self.assertLess(abs(m['y']['frames']-12), 4)
        self.assertIn('y', mimic.steps(m))

    def test_a_poor_reading_gives_no_numbers(self):
        c = dict(kind='move', from_=.2, to=.6, start=0, frames=9, easing='soft', sure='poor: lost')
        self.assertEqual(mimic.steps(dict(x=c, y=None, scale=None)), {})

    def test_a_different_movement_is_told_apart(self):
        move = lambda easing, n: dict(kind='move', from_=.2, to=.6, start=3, frames=n, easing=easing)
        rest = dict(y=None, scale=None)
        self.assertEqual(mimic.compare(dict(x=move('easeOut', 12), **rest), dict(x=move('easeOut', 13), **rest)), [])
        said = mimic.compare(dict(x=move('easeOut', 12), **rest), dict(x=move('easeIn', 24), **rest))
        self.assertTrue('0.80 s' in said[0] and 'easeIn' in said[1])
        self.assertIn('ours rests', mimic.compare(dict(x=move('easeOut', 12), **rest), dict(x=None, **rest))[0])

    def test_a_dull_passage_is_judged_against_its_own_film(self):
        busy = np.random.default_rng(1).integers(0, 255, (150, 24, 14, 3), np.uint8)
        busy[60:110] = busy[60]
        found, _ = pace.quiet(busy, 30, 1)
        self.assertEqual(len(found), 1)
        self.assertAlmostEqual(found[0]['start'], 2, 1)
        calm = np.zeros((150, 48, 40, 3), np.uint8)
        for i in range(150): calm[i, i % 48, :8] = 255        # little moves, but all of the time
        self.assertEqual(pace.quiet(calm, 30, 1)[0], [])

    def test_unusual_lengths_are_named(self):
        layer = lambda i, n, preset='slideUp': dict(id=f'l{i}', text=f'word {i}', startFrame=0, durationFrames=90, entrance=dict(preset=preset, durationFrames=n))
        t = lambda ls: dict(project=dict(fps=30), tracks=[dict(kind='text', layers=ls)])
        self.assertEqual([x['layer'] for x in pace.timing(t([layer(1, 12), layer(2, 60)]))], ['l2'])
        self.assertIn('springs', [x['what'] for x in pace.timing(t([layer(i, 12, 'pop') for i in range(9)]))])


class Broken(unittest.TestCase):
    """What the creator refused in the hostel film: silence, fades over the laughs, and party music left under them."""
    def film(self, song, clip, effect=None):
        import tempfile, wave
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup); job = Path(d.name); (job/'assets').mkdir()
        for name, x in (('song.wav', song), ('clip.wav', clip)):
            with wave.open(str(job/'assets'/name), 'wb') as w:
                w.setparams((1, 2, 8000, 0, 'NONE', 'NONE')); w.writeframes((x*32767).astype('<i2').tobytes())
        (job/'assets/clip.wav').rename(job/'assets/clip.mov')      # ffmpeg reads what is inside, and the name says that it came from a clip
        layer = lambda i, f, a, n: dict(id=i, file=f, startFrame=a, durationFrames=n, volume=1)
        return job, dict(project=dict(fps=30, durationFrames=180), tracks=[dict(kind='audio', layers=[layer('song', 'song.wav', 0, 180), layer('laugh', 'clip.mov', 90, 60)])],
                         scenes=[dict(id='a', startFrame=0), dict(id='b', startFrame=110, **(dict(cutEffect=dict(type=effect, before=7, after=7)) if effect else {}))])

    def test_finds_what_breaks_a_moment(self):
        import pace
        tone = lambda s, v: v*np.sin(np.arange(int(8000*s))*.3)
        song = np.concatenate([tone(2, .3), np.zeros(8000), tone(3, .3)])
        clean = np.concatenate([np.concatenate([tone(.2, .5), tone(.2, .001)]) for _ in range(5)])
        dirty = np.concatenate([np.concatenate([tone(.2, .5), tone(.2, .15)]) for _ in range(5)])
        self.assertEqual([x['what'] for x in pace.broken(*self.film(song, dirty, 'fade'))], ['hole', 'left over', 'fade'])
        self.assertEqual(pace.broken(*self.film(tone(6, .3), clean)), [])
        self.assertEqual(pace.broken(*self.film(tone(6, .3), clean, 'zoom')), [])

    def test_never_stops_a_film(self):
        import pace
        job, t = self.film(np.zeros(48000), np.zeros(16000)); (job/'assets/song.wav').unlink()
        self.assertIn('could not be looked for', pace.tell(job, t)[0])


if __name__ == '__main__': unittest.main()
