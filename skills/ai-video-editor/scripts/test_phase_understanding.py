"""Upgrade Phase 1: footage signals, song map and moment cards."""
import copy, tempfile, unittest
from pathlib import Path
import numpy as np
from PIL import Image
from scipy import ndimage as nd
from scipy.io import wavfile
import moments, songmap, understand

H, W = 180, 320


def scene(rng):
    big = sum(nd.gaussian_filter(rng.normal(size=(500, 900)), s)*s for s in (2, 5, 12))
    return ((big-big.min())/np.ptp(big)*200+25).astype(np.float32)


def camera(big, places, zoom=None):
    yy, xx = np.mgrid[:H, :W].astype(np.float32)
    out = []
    for i, (y, x) in enumerate(places):
        z = zoom[i] if zoom else 1
        out.append(nd.map_coordinates(big, [y+(yy-H/2)/z+H/2, x+(xx-W/2)/z+W/2], order=1))
    return np.stack(out).clip(0, 255).astype(np.uint8)


class Movement(unittest.TestCase):
    def setUp(self):
        self.big = scene(np.random.default_rng(4))

    def test_camera_shift_is_measured(self):
        rows = understand.movement(camera(self.big, [(100, 100+3*i) for i in range(8)]))
        for tx, ty, z, own, _, agree in rows:
            self.assertAlmostEqual(tx/100*W, -3, delta=.3)
            self.assertAlmostEqual(ty, 0, delta=.2)
            self.assertLess(own, .03)

    def test_zoom_is_not_mistaken_for_action(self):
        rows = understand.movement(camera(self.big, [(150, 250)]*8, [1.02**i for i in range(8)]))
        self.assertGreater(np.mean([r[2] for r in rows]), 1.5)
        self.assertLess(max(r[3] for r in rows), .05)

    def test_subject_is_separated_from_camera(self):
        f = camera(self.big, [(100, 100+2*i) for i in range(10)])
        patch = scene(np.random.default_rng(9))[:75, :75]
        for i in range(10):
            f[i, 60:135, 60+8*i:135+8*i] = patch
        rows = understand.movement(f)
        self.assertAlmostEqual(np.median([r[0] for r in rows])/100*W, -2, delta=.4)
        self.assertGreater(np.median(understand.leftover(f, rows)), 4)
        plain = camera(self.big, [(100, 100+2*i) for i in range(10)])
        self.assertLess(np.median(understand.leftover(plain, understand.movement(plain))), 4)

    def test_similar_takes(self):
        small = lambda a: np.asarray(Image.fromarray(a.astype(np.uint8)).resize((32, 32), Image.BILINEAR), np.float32)
        other = scene(np.random.default_rng(77))
        items = [(dict(file='a'), [small(self.big[50:230, 50:370])]), (dict(file='b'), [small(self.big[56:236, 60:380]*.8)]), (dict(file='c'), [small(other[50:230, 50:370])])]
        self.assertEqual([p['clips'] for p in understand.alike(items)], [['a', 'b']])


class Song(unittest.TestCase):
    def analyse(self, x):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/'s.wav'
            wavfile.write(p, songmap.SR, (x/np.abs(x).max()*26000).astype(np.int16))
            return songmap.analyse(p)

    def clicks(self, times, seconds):
        x = .02*np.random.default_rng(1).normal(size=seconds*songmap.SR)
        k = np.arange(int(.1*songmap.SR))
        for t in times:
            i = int(t*songmap.SR)
            x[i:i+len(k)] += (np.exp(-k/800)*np.sin(k*.1))[:len(x)-i]
        return x

    def test_steady_beats_and_random_hits(self):
        beat = np.arange(.5, 39.5, 60/96)
        r = self.analyse(self.clicks(beat, 40))
        self.assertEqual(r['beat']['confidence'], 'high')
        self.assertAlmostEqual(r['beat']['perMinute'], 96, delta=1.5)
        self.assertLess(np.median([abs(beat-t).min() for t in r['beat']['times']]), .015)
        loose = np.sort(np.random.default_rng(2).uniform(0, 39, 65))
        self.assertEqual(self.analyse(self.clicks(loose, 40))['beat']['confidence'], 'low')

    def test_section_change(self):
        t = np.arange(40*songmap.SR)/songmap.SR
        x = np.where(t < 20, .1*np.sin(2*np.pi*220*t), .6*np.sin(2*np.pi*330*t)+.4*np.sin(2*np.pi*1400*t))
        r = self.analyse(x)
        self.assertTrue(any(abs(s['start']-20) <= 1.5 and s['changeStrength'] == 1 for s in r['sections']))
        self.assertTrue(any(abs(v-20) <= 1.5 for v in r['energyRises']))


class Cards(unittest.TestCase):
    signals = dict(clips=[dict(file='a.mp4', seconds=5), dict(file='b.mp4', seconds=4)])
    card = dict(id='one', file='a.mp4', start=1, prepare=1.2, peak=2, finish=2.5, end=3, roles=['hook'], confidence='low', **{k: 'x' for k in moments.WORDS})

    def data(self, **k):
        return dict(moments=[copy.deepcopy(self.card)|k, copy.deepcopy(self.card)|dict(id='two', file='b.mp4')],
                    picks=[dict(id='one', runnerUp='two', job='opening', reason='x')])

    def test_good_cards(self):
        d = self.data(neverAfter=4)
        self.assertEqual(moments.check(d, self.signals), [])
        self.assertEqual((d['moments'][0]['spareBefore'], d['moments'][0]['spareAfter']), (1, 1))

    def test_bad_cards(self):
        for change, words in [(dict(end=9), 'outside the clip'), (dict(peak=1.1), 'times must run'), (dict(neverAfter=2.8), 'neverAfter'), (dict(feeling=''), 'missing feeling'),
                              (dict(roles=['wow']), 'roles'), (dict(file='z.mp4'), 'unknown clip'), (dict(confidence='sure'), 'confidence')]:
            with self.subTest(words=words):
                self.assertIn(words, ' '.join(moments.check(self.data(**change), self.signals)))
        d = self.data()
        d['moments'].pop()
        text = ' '.join(moments.check(d, self.signals))
        self.assertIn('runner-up', text)
        self.assertIn('b.mp4: no moment and no reason', text)


if __name__ == '__main__':
    unittest.main()
