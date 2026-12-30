"""Following, matched and hidden cuts, cut-outs, captions. Everything is drawn here, no creator footage is used."""
import copy, json, os, subprocess, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
from scipy.ndimage import gaussian_filter
import cutouts, effects, follow, overlays, speech, storyboard
from runtime_paths import ff

P = dict(width=1080, height=1920, fps=30, durationFrames=60)
RNG = np.random.default_rng(3)


def rough(h, w, soft, low, high):
    a = gaussian_filter(RNG.standard_normal((h, w)), soft)
    a = (a-a.min())/(a.max()-a.min())
    return low+(high-low)*a


def film(path, n, size, place, shape=(90, 110), shade=(120, 255)):
    """A textured block that goes where place says, over a duller textured wall."""
    w, h = size
    wall, block = rough(h, w, 3, 40, 110), rough(shape[1], shape[0], 2, *shade)
    p = subprocess.Popen([str(ff), '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'gray', '-s', f'{w}x{h}', '-r', '30', '-i', '-', '-pix_fmt', 'yuv420p', '-crf', '12', str(path)], stdin=subprocess.PIPE)
    for i in range(n):
        f = wall.copy()
        x, y = (round(v) for v in place(i))
        x0, y0, x1, y1 = max(0, x), max(0, y), min(w, x+shape[0]), min(h, y+shape[1])
        if x1 > x0 and y1 > y0: f[y0:y1, x0:x1] = block[y0-y:y1-y, x0-x:x1-x]
        p.stdin.write(f.astype(np.uint8).tobytes())
    p.stdin.close()
    assert p.wait() == 0


class Follow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.t = tempfile.TemporaryDirectory()
        cls.a = Path(cls.t.name)
        cls.way = staticmethod(lambda i: (60+4*i, 300+60*np.sin(i/12)))
        film(cls.a/'walk.mp4', 60, (540, 960), cls.way)
        film(cls.a/'pass.mp4', 60, (540, 960), lambda i: (-220+16*(i-14), 0), (200, 960))
        film(cls.a/'gone.mp4', 60, (540, 960), lambda i: (60+4*i if i < 20 else -2000, 300))

    @classmethod
    def tearDownClass(cls): cls.t.cleanup()

    def pic(self, **k): return dict(dict(id='v', sceneId='a', file='walk.mp4', startFrame=0, durationFrames=60, objectFit='cover'), **k)
    def box(self, i): x, y = self.way(i); return [x/540, y/960, 90/540, 110/960]

    def test_path_is_true(self):
        spots, size = follow.measure(self.pic(), self.a, P, 20, self.box(20), 't')
        want = np.array([[(self.way(i)[0]+45-270)*2, (self.way(i)[1]+55-480)*2] for i in range(60)])
        self.assertLess(np.abs(spots-want).max(), 9)
        self.assertLess(np.abs(size-1).max(), .06)

    def test_text_sticks(self):
        l = dict(id='x', sceneId='a', text='Hi', x=100, y=200, startFrame=10, durationFrames=40, follow=dict(at=.5, box=self.box(15)))
        follow.stick(l, self.pic(), self.a, P)
        x = lambda f: storyboard.value(l['keyframes']['x'], f, 0)
        self.assertAlmostEqual(x(5), 100, delta=4)
        self.assertAlmostEqual(x(30)-x(10), 160, delta=8)
        self.assertNotIn('follow', l)

    def test_text_sticks_through_a_camera_move(self):
        move = dict(scale=[dict(frame=0, value=1), dict(frame=40, value=1.5, easing='easeInOut')])
        l = dict(id='x', sceneId='a', text='Hi', x=0, y=0, startFrame=0, durationFrames=60, follow=dict(at=0, box=self.box(0)))
        pic = self.pic(keyframes=move)
        follow.stick(l, pic, self.a, P)
        got = storyboard.value(l['keyframes']['x'], 50, 0)
        want = ((self.way(50)[0]+45-270)*1.5-(self.way(0)[0]+45-270))*2
        self.assertAlmostEqual(got, want, delta=14)

    def test_losing_sight_is_said(self):
        with self.assertRaisesRegex(ValueError, 'lost sight'):
            follow.measure(self.pic(file='gone.mp4'), self.a, P, 5, [80/540, 300/960, 90/540, 110/960], 't')

    def test_bad_boxes(self):
        for b in ([.5, .5, .6, .1], [.1, .1, .001, .1], 'x', [.1, .2, .3]):
            with self.assertRaisesRegex(ValueError, 'box must be'): follow.measure(self.pic(), self.a, P, 5, b, 't')

    def test_camera_keeps_it_in_view_without_edges(self):
        l = self.pic(keep=dict(at=0, box=self.box(0), closer=1.5, smooth=.1))
        follow.keep(l, self.a, P)
        self.assertIsNone(storyboard.bare(l, P, True))
        off = [storyboard.land(l, P, i, [[(self.way(i)[0]+45-270)*2, 0]])[0][0]/1080 for i in range(60)]
        self.assertLess(max(abs(v-.5) for v in off[25:50]), .06)
        # Near the clip's own edge it stops rather than show an empty border.
        self.assertLess(off[0], .5)

    def test_shapes_meet_at_the_cut(self):
        a, b = self.pic(), self.pic(id='w', sceneId='b')
        m = dict(out=[.4, .45, .2], **{'in': [.55, .5, .15]})
        follow.match(a, b, m, P, 'b')
        for l in (a, b): self.assertIsNone(storyboard.bare(l, P, True))
        p = storyboard.land(a, P, 59, [[(.4-.5)*1080, (.45-.5)*1920-.1*1920], [(.4-.5)*1080, (.45-.5)*1920+.1*1920]])
        q = storyboard.land(b, P, 0, [[(.55-.5)*1080, -.075*1920], [(.55-.5)*1080, .075*1920]])
        self.assertLess(np.abs(p-q).max(), 4)
        self.assertEqual(storyboard.value(b['keyframes']['scale'], 59, 0), 1)

    def test_shapes_too_different(self):
        with self.assertRaisesRegex(ValueError, 'too different'):
            follow.match(self.pic(), self.pic(), dict(out=[.1, .1, .2], **{'in': [.9, .9, .2]}), P, 'b')

    def test_hidden_cut_follows_the_thing(self):
        a = self.pic(file='pass.mp4', durationFrames=20)
        e = follow.hide(a, self.a, P, dict(at=25/30, box=[0, .02, 200/540-.2, .96]), 'b')
        self.assertEqual((e['type'], e['side'], e['after']), ('object', 'right', len(e['path'])))
        self.assertTrue(all(q >= p for p, q in zip(e['path'], e['path'][1:])))
        self.assertAlmostEqual((e['path'][8]-e['path'][4])/4, 16/540, delta=.004)
        self.assertEqual(e['path'][-1], 1)
        mask = np.asarray(effects.uncovered(e, 5, (100, 10)))
        self.assertGreater(mask[0, 0], 200)
        self.assertLess(mask[0, -1], 50)

    def test_hidden_cut_needs_more_clip(self):
        with self.assertRaisesRegex(ValueError, 'run on'):
            follow.hide(self.pic(file='pass.mp4', durationFrames=58), self.a, P, dict(at=.9, box=[0, 0, .3, 1]), 'b')


class Cut(unittest.TestCase):
    def test_flicker_is_removed_and_movement_kept(self):
        a = np.zeros((6, 4, 4), np.uint8)
        a[3, 0, 0] = 255; a[3:, 2, 2] = 255
        c = cutouts.calm(a)
        gap = np.zeros((7, 40, 40), np.uint8); gap[:3], gap[5:] = 255, 255
        self.assertEqual(int(cutouts.steady(gap).min()), 255)                      # lost for two frames only
        came = np.zeros((7, 40, 40), np.uint8); came[4:] = 255
        self.assertTrue((cutouts.steady(came) == came).all())                     # somebody who comes in is not there earlier
        face = np.zeros((90, 90), np.float32); face[20:70, 20:70] = 1; face[40:46, 40:46] = 0
        self.assertGreater(cutouts.whole(face)[42, 42], .9)
        self.assertLess(cutouts.whole(face)[5, 5], .05)
        self.assertNotEqual(cutouts.name(dict(durationFrames=9), 'x', True), cutouts.name(dict(durationFrames=9), 'x'))
        self.assertEqual(c[3, 0, 0], 0)
        self.assertTrue((c[3:, 2, 2] == 255).all())

    def test_careful_is_only_for_the_cutting(self):
        l = dict(id='v', sceneId='a', file='f.mp4', startFrame=0, durationFrames=30)
        d = dict(selects=[l], board=[dict(id='a')], joins=[], motion=[], layout=[], type=[dict(behind='careful', startFrame=0, durationFrames=9)])
        asked = []
        def make(src, out, start, n, fps, run, careful=False):
            asked.append(careful); out.write_bytes(b'x'); return dict(least=.5)
        with tempfile.TemporaryDirectory() as t, patch.object(cutouts, 'session', lambda: 1), patch.object(cutouts, 'make', make), patch.object(cutouts.intake, 'ffprobe', lambda *a: '{"streams": [], "format": {}}'):
            cutouts.resolve(d, {'f.mp4': dict(kind='video', sha256='x')}, Path(t), Path(t)/'c.json', 30)
        self.assertEqual(asked, [True])
        self.assertIs(d['type'][0]['behind'], True)

    def test_refusals(self):
        l = dict(id='v', sceneId='b', file='f', startFrame=0, durationFrames=30)
        d = dict(selects=[l], board=[dict(id='a'), dict(id='b')], joins=[dict(sceneId='b', type='whip')], motion=[], layout=[], type=[dict(behind=True, startFrame=0, durationFrames=9)])
        m = dict(f=dict(kind='video', sha256='x'))
        with tempfile.TemporaryDirectory() as t:
            with self.assertRaisesRegex(ValueError, 'nothing can go behind'): cutouts.resolve(d, m, Path(t), Path(t)/'c.json', 30)
            d['joins'] = []
            with patch.object(cutouts, 'MODEL', Path(t)/'none'), self.assertRaisesRegex(ValueError, 'Ask the creator'): cutouts.resolve(d, m, Path(t), Path(t)/'c.json', 30)
            d['type'][0].pop('behind')
            self.assertEqual(cutouts.resolve(d, m, Path(t), Path(t)/'c.json', 30), {})


def said(*w): return dict(words=[dict(text=t, start=a, end=b, sure=s) for t, a, b, s in w])


class Speech(unittest.TestCase):
    clip = said(('We', 1, 1.2, .9), ('are', 1.2, 1.4, .9), ('going.', 1.4, 1.9, .9), ('Now', 3, 3.4, .9))

    def test_words_are_joined_and_notes_dropped(self):
        tok = lambda t, a, b: dict(text=t, p=.8, offsets={'from': a, 'to': b})
        d = dict(transcription=[dict(text=' Hello, you', tokens=[tok('[_BEG_]', 0, 0), tok(' Hel', 0, 100), tok('lo', 100, 300), tok(',', 300, 310), tok(' you', 400, 600)]), dict(text='[Music]', tokens=[tok('[Music]', 0, 9)])])
        self.assertEqual([(w['text'], w['start'], w['end']) for w in speech.words(d)], [('Hello,', 0, .31), ('you', .4, .6)])

    def test_lines_and_broken_words(self):
        self.assertEqual([l['text'] for l in speech.lines(self.clip, 0, 5)], ['We are going.', 'Now'])
        self.assertEqual(speech.cut_through(self.clip, 1.6), 'going.')
        self.assertIsNone(speech.cut_through(self.clip, 2.5))

    def test_captions(self):
        c = dict(shots=[{'in': 1, 'out': 4, 'file': 'f'}], captions=[dict(shot=1)])
        t = overlays.captions(c, [0, 90], ['a'], dict(clips=dict(f=self.clip)))
        self.assertEqual([x['text'] for x in t], ['We are going.', 'Now'])
        self.assertTrue(all(0 <= x['startFrame'] < x['startFrame']+x['durationFrames'] <= 90 for x in t))
        low = copy.deepcopy(self.clip); low['words'][0]['sure'] = .2
        with self.assertRaisesRegex(ValueError, 'not sure'): overlays.captions(c, [0, 90], ['a'], dict(clips=dict(f=low)))
        c['captions'][0]['words'] = 'We leave\nright now'
        self.assertEqual([x['text'] for x in overlays.captions(c, [0, 90], ['a'], dict(clips=dict(f=low)))], ['We leave', 'right now'])


if __name__ == '__main__': unittest.main()
