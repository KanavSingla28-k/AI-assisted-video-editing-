"""Steadying: known shake and repeated frames in, a calm covered picture out."""
import json, subprocess, tempfile, unittest
from pathlib import Path
import numpy as np
from scipy.ndimage import gaussian_filter, map_coordinates
import edit, intake, steady, story
from test_phase_story import MOMENTS, SIGNALS, concept

W, H, N = 960, 540, 60


def scene():
    rng = np.random.default_rng(3)
    s = sum(gaussian_filter(rng.standard_normal((760, 1500)), k)*k for k in (2, 5, 12))
    return np.clip(128+s/s.std()*45, 20, 235)


def clip(out, repeat=False):
    """A slow pan with hand shake. Optionally every third frame is a repeat, as in converted phone video."""
    rng = np.random.default_rng(4)
    big, at = scene(), np.stack([200+np.arange(N)*1.5, np.full(N, 110.)], 1)+gaussian_filter(rng.standard_normal((N, 2)), (1, 0))*9
    if repeat:
        at[2::3] = at[1::3][:len(at[2::3])]
    y, x = np.mgrid[:H, :W]
    run = subprocess.Popen([str(steady.ff), '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'gray', '-s', f'{W}x{H}', '-r', '60', '-i', '-', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '17', '-pix_fmt', 'yuv420p', str(out)], stdin=subprocess.PIPE)
    for ox, oy in at:
        run.stdin.write(map_coordinates(big, [y+oy, x+ox], order=1).astype(np.uint8).tobytes())
    run.stdin.close()
    run.wait()
    return at


class Steady(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=edit.home/'workspace')
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)

    def entry(self, **k):
        return dict(dict(sceneId='s1-x', file='a.mp4', start=0, frames=24, size=[216, 384], closer=1, focus=[[0, .5, .5]]), **k)

    def test_measured_path_matches_the_real_one(self):
        at = clip(self.d/'a.mp4')
        kept, walk, notes = steady.path(steady.decode(self.d/'a.mp4', 0, 5, steady.SMALL, 'gray'))
        self.assertEqual((len(kept), notes['lost'], notes['repeats']), (N, 0, 0))
        self.assertLess(np.abs(walk[:, :2]+(at-at[0])).max(), 1.5)  # content moves against the camera

    def test_shake_and_repeats_are_removed_and_the_frame_stays_covered(self):
        clip(self.d/'a.mp4', True)
        notes = steady.make(self.d/'a.mp4', self.d/'b.mp4', self.entry(), (W, H), 60)
        self.assertGreater(notes['repeats'], 14)
        self.assertGreater(min(notes['shakeBefore']), 5*max(notes['shakeAfter']))
        out = list(steady.decode(self.d/'b.mp4', 0, 5, (216, 384), 'gray'))
        self.assertEqual(len(out), 24+steady.SPARE)
        self.assertGreater(min(min(f[0].mean(), f[-1].mean(), f[:, 0].mean(), f[:, -1].mean()) for f in out), 60)
        # Check the finished pictures, not only the plan.
        rng, grid = np.random.default_rng(1), np.stack(np.meshgrid(np.linspace(24, 936, 34), np.linspace(24, 516, 19)), -1).reshape(-1, 2)
        frames = [steady.pyramid(f) for f in steady.decode(self.d/'b.mp4', 0, 5, steady.SMALL, 'gray')]
        step = np.array([steady.camera(a, b, steady.corners(a[0], grid), rng)[:2] for a, b in zip(frames, frames[1:])])*[216/960, 384/540]
        self.assertLess(np.sqrt((np.diff(step, axis=0)**2).mean()), .5)

    def test_reuse_tampering_and_names(self):
        clip(self.d/'a.mp4')
        info = json.loads(intake.ffprobe(self.d/'a.mp4', '-show_streams', '-show_format', '-of', 'json'))
        assets = {'a.mp4': dict(kind='video', sha256=intake.digest(self.d/'a.mp4'), streams=info['streams'], format=info['format'])}
        e, record = self.entry(frames=10), self.d/'steady.json'
        self.assertNotEqual(steady.name(e), steady.name(self.entry(frames=9)))
        first = steady.run(assets, self.d, record, [e])[steady.name(e)]
        made = self.d/steady.name(e)
        when = made.stat().st_mtime_ns
        steady.run(assets, self.d, record, [e])
        self.assertEqual(made.stat().st_mtime_ns, when)
        made.write_bytes(b'swapped')
        steady.run(assets, self.d, record, [e])
        self.assertEqual(intake.digest(made), first['sha256'])
        with self.assertRaisesRegex(ValueError, 'Cannot steady'):
            steady.run({}, self.d, record, [e])

    def test_plan_keeps_sound_from_the_original_clip(self):
        c = concept('x', 'abc', 'why')
        for s in c['shots']:
            s['sound'] = .5
        c.update({k: c.get(k, 'x') for k in story.NEED})
        plain, calm = story.plan(c, MOMENTS, SIGNALS, 'song.mp3'), story.plan(dict(c, steady=True), MOMENTS, SIGNALS, 'song.mp3')
        self.assertNotIn('steady', plain)
        self.assertEqual(plain['decisions']['mix'], calm['decisions']['mix'])
        self.assertEqual([l['file'] for l in calm['decisions']['selects']], [steady.name(e) for e in calm['steady']])
        self.assertEqual([l['sourceStartFrame']/30 for l in plain['decisions']['selects']], [e['start'] for e in calm['steady']])


if __name__ == '__main__':
    unittest.main()
