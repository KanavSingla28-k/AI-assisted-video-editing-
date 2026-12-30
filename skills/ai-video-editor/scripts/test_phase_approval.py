"""Storyboard first, preview second, export last. Each step needs the creator's approval of the exact thing shown."""
import copy, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
import creator, edit, sfx, storyboard


def plan(first=30, second=60, what='A red wall'):
    clips = [dict(id='a-v', sceneId='a', file='red.png', startFrame=0, durationFrames=first), dict(id='b-v', sceneId='b', file='blue.png', startFrame=first, durationFrames=second)]
    return dict(project=dict(id='film', width=1080, height=1920, fps=30, durationFrames=first+second),
                decisions=dict(selects=clips, influence=[], listening=[dict(file='x')], board=[dict(id=c['sceneId'], startFrame=c['startFrame'], durationFrames=c['durationFrames']) for c in clips],
                               treatment=[dict(title='Test <film>', oneLine='x'), dict(shots=[dict(sceneId='a', title='Red', what=what, job='Opens'), dict(sceneId='b', title='Blue', what='A blue wall', job='Ends')])],
                               joins=[], layout=[], motion=[], type=[], mix=[]))


class Approval(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=edit.home/'workspace')
        self.addCleanup(tmp.cleanup)
        self.job = Path(tmp.name)/'job'/'v001'
        (self.job/'assets').mkdir(parents=True)
        assets = {}
        for name in ('red', 'blue'):
            Image.new('RGB', (1080, 1920), name).save(self.job/'assets'/(name+'.png'))
            assets[name+'.png'] = dict(kind='still', file=str(self.job/'assets'/(name+'.png')), sha256=edit.digest(self.job/'assets'/(name+'.png')), streams=[], format={})
        edit.save(self.job/'media.json', list(assets.values()))
        edit.save(self.job/'brief.json', dict(mode='guided', review=True, planOnly=False, references=[], preferences={}))
        self.state = dict(briefHash=edit.digest(self.job/'brief.json'), manifest=edit.digest(self.job/'media.json'), attempts=0, failures=[])
        self.rendered = []

        def render(job, t, out, scale=.5, assets=None):
            self.rendered.append((out.name, scale))
            out.write_bytes(f'{scale}{t}'.encode())
        out = Path(tmp.name)/'root'
        out.mkdir()
        self.out = out
        # The person's own profile never takes part in a test.
        p = patch.object(creator, 'store', Path(tmp.name)/'creators')
        p.start()
        self.addCleanup(p.stop)
        for name, value in dict(check=lambda: {}, stage=lambda *a: assets, render=render, inspect=lambda p, t, scale=.5: dict(technical=dict(sha256=edit.digest(p)))).items():
            p = patch.object(edit, name, value)
            p.start()
            self.addCleanup(p.stop)

    def put(self, *a, **k):
        edit.save(self.job/'plan.json', plan(*a, **k))

    def go(self):
        edit.advance(self.job, self.state)

    def status(self):
        return edit.load(self.job/'state.json')['status']

    def approve(self, kind, words='Yes, approved', version=None):
        edit.approve(self.job, self.state, kind, words, version)

    def test_whole_path(self):
        self.put()
        self.go()
        self.go()  # asking again must not slip past the storyboard
        self.assertEqual((self.status(), self.rendered), ('awaiting_storyboard_approval', []))
        self.assertEqual(len(edit.load(self.job/'storyboards.json')), 1)
        with self.assertRaisesRegex(ValueError, 'Quote'):
            self.approve('storyboard', ' ', 1)
        with self.assertRaisesRegex(ValueError, 'version 1'):
            self.approve('storyboard', version=2)
        self.approve('storyboard', version=1)
        self.go()
        self.assertEqual((self.status(), self.rendered), ('technical_pass', [('preview-1.mp4', .5)]))
        with patch.object(edit, 'home', self.out):
            with self.assertRaisesRegex(ValueError, 'not approved the preview'):
                edit.export(self.job, self.state, 'film')
            self.approve('preview')
            # A sound from the effects library is known by its own record, and still has to be the file that was picked.
            sound, kept = self.job/'assets/sfx-0123456789ab.wav', self.out/'sfx-0123456789ab.wav'
            kept.write_bytes(b'sound')
            sound.write_bytes(b'other')
            edit.save(self.job/'sfx-sounds.json', {sound.name: dict(file=str(kept), sha256=edit.digest(kept))})
            edit.save(self.job/'sources.json', {**{n: str(self.job/'assets'/n) for n in ('red.png', 'blue.png')}, sound.name: str(kept)})
            with self.assertRaisesRegex(ValueError, 'Staged media changed'):
                edit.export(self.job, self.state, 'film')
            sound.write_bytes(b'sound')
            edit.export(self.job, self.state, 'film')
            self.assertTrue((self.out/'output/film.mp4').exists())
            self.assertEqual(self.rendered[-1][1], 1)
            with self.assertRaisesRegex(ValueError, 'taken'):
                edit.export(self.job, self.state, 'film')
            (self.job/'preview-1.mp4').write_bytes(b'swapped')
            with self.assertRaisesRegex(ValueError, 'no longer the current'):
                edit.export(self.job, self.state, 'other')

    def test_notes_make_a_new_version(self):
        self.put()
        self.go()
        self.put(15, 60)
        with self.assertRaisesRegex(ValueError, 'plan changed'):
            self.approve('storyboard', version=1)
        self.go()
        text = (self.job/'storyboard-2.html').read_text(encoding='utf8')
        self.assertIn('length 1.00 s to 0.50 s', text)
        self.assertTrue((self.job/'storyboard-1.html').exists())
        self.assertEqual(self.rendered, [])

    def test_change_after_approval_needs_reopening(self):
        self.put()
        self.go()
        self.approve('storyboard', version=1)
        self.go()
        self.put(20, 60)
        with self.assertRaisesRegex(ValueError, 'Reopen'):
            self.go()
        edit.reopen(self.job, self.state, 'Make the first shot shorter')
        self.go()
        self.assertEqual((self.status(), len(self.rendered)), ('awaiting_storyboard_approval', 1))
        self.approve('storyboard', version=2)
        self.go()
        self.assertEqual(self.rendered[-1][0], 'preview-2.mp4')
        self.assertTrue((self.job/'preview-1.mp4').exists())
        self.assertNotIn('preview', edit.approvals(self.job))

    def test_storyboard_must_explain_itself(self):
        self.put(what=' ')
        with self.assertRaisesRegex(ValueError, 'plain description'):
            self.go()

    def test_page(self):
        self.put()
        self.go()
        text = (self.job/'storyboard-1.html').read_text(encoding='utf8')
        for part in ('0:00.00 to 0:01.00', '0:01.00 to 0:03.00', 'Straight cut', 'Test &lt;film&gt;', 'A blue wall'):
            self.assertIn(part, text)
        self.assertNotIn('http', text.replace('http-equiv', ''))
        self.assertEqual(text.count('<img'), 6)

    def test_long_shots_get_more_pictures(self):
        t = dict(project=dict(fps=30, durationFrames=150, fadeOut=15), tracks=[])
        short, long = storyboard.moments(t, dict(start=0, frames=45)), storyboard.moments(t, dict(start=0, frames=150))
        self.assertEqual(len(short), 3)
        self.assertLess(max(b-a for a, b in zip(long, long[1:])), 31)
        self.assertIn(134, long)            # the last clear picture before black
        self.assertLessEqual(len(storyboard.moments(t, dict(start=0, frames=900))), 9)

    def test_times_and_crop(self):
        self.assertEqual([storyboard.clock(f, 30) for f in (0, 68, 1799, 1800)], ['0:00.00', '0:02.27', '0:59.97', '1:00.00'])
        wide = Image.new('RGB', (1920, 1080), 'red')
        wide.paste('blue', (960, 0, 1920, 1080))
        wide.save(self.job/'assets/wide.png')
        project = dict(width=1080, height=1920, fps=30)
        for x, colour in ((900, (255, 0, 0)), (-900, (0, 0, 255))):  # moving the picture right shows its left side
            layer = dict(file='wide.png', objectFit='contain', keyframes=dict(scale=[dict(frame=0, value=3.17)], x=[dict(frame=0, value=x)]))
            im = storyboard.picture(layer, self.job/'assets', project, 0)
            self.assertEqual((im.size, im.getpixel((135, 240))), ((270, 480), colour))

    def test_overlays_are_drawn(self):
        project = dict(width=1080, height=1920, fps=30)
        card = dict(startFrame=10, durationFrames=50, shape='card', x=100, y=100, width=400, height=300, color='#ffd966', background='#ffd966', entrance=dict(preset='pop', durationFrames=10))
        t = dict(project=project, tracks=[dict(kind='graphics', layers=[card]), dict(kind='text', layers=[dict(startFrame=10, durationFrames=50, text='Go', font='sans', fontSize=100, x=100, y=900, color='#ff0000')])])
        blank = Image.new('RGB', (270, 480), 'white')
        draw = lambda f: storyboard.overlays(blank, t, f, self.job/'assets')
        self.assertEqual(draw(5).tobytes(), blank.tobytes())
        for a, b in zip(draw(40).getpixel((75, 62)), (255, 217, 102)):
            self.assertLess(abs(a-b), 4)
        self.assertGreater(draw(12).getpixel((75, 62))[2], 150)   # still arriving
        red = [p for p in draw(40).crop((20, 220, 80, 260)).getdata() if p[0] > 220 and p[1] < 60]
        self.assertGreater(len(red), 30)
        self.assertIn(21, storyboard.moments(t, dict(start=0, frames=60)))

    def test_a_whole_clip_may_lie_on_a_colour(self):
        import gates
        def film(**k): return dict(project=dict(background='#0b0a08'), tracks=[dict(kind='visual', layers=[dict(file='a.mp4', objectFit='contain', startFrame=0, durationFrames=3, keyframes={n: [dict(frame=0, value=v)] for n, v in k.items()})])])
        self.assertTrue(gates.shown_whole(film(scale=.6), 3).all())
        self.assertTrue(gates.shown_whole(film(scale=1.6, rotate=5), 3).all())
        self.assertFalse(gates.shown_whole(film(scale=3.2, x=0), 3).any())       # a crop that should fill the frame

    def test_a_clip_that_repeats_pictures_does_not_jump(self):
        import gates
        self.assertFalse(gates.jumps([7.3, .1, 6.8, 10.1, 0, 6.6, .1], 4))   # every second picture repeats
        self.assertTrue(gates.jumps([7.3, .1, 6.8, 40, 0, 6.6, .1], 4))      # a real jump in the same clip
        self.assertTrue(gates.jumps([.1, .1, .1, 9, .1, .1, .1], 4))         # a jump in a still picture
        self.assertTrue(gates.jumps([2, 2, 2, 20, 2, 2, 2], 4))

    def test_lean_paint_and_pen(self):
        project = dict(width=1080, height=1920, fps=30)
        still = lambda **k: dict(durationFrames=2, keyframes={n: [dict(frame=0, value=v)] for n, v in k.items()})
        self.assertIsNone(storyboard.bare(still(scale=1), project))
        self.assertEqual(storyboard.bare(still(tiltX=30, scale=1), project), 0)       # the far edge would show
        self.assertIsNone(storyboard.bare(still(tiltX=10, scale=1.5), project))
        self.assertIsNone(storyboard.bare(dict(still(tiltX=30, scale=1), backdrop=True), project))
        self.assertIsNone(storyboard.bare(dict(still(rotate=20, scale=1), objectFit='contain'), project))       # a whole picture lies on a colour
        c = storyboard.corners(still(tiltX=30, scale=1), project, 0)
        self.assertLess(c[1][0]-c[0][0], c[2][0]-c[3][0])                              # the top leans away, so it is narrower
        paint = dict(startFrame=0, durationFrames=40, shape='paint', x=100, y=100, width=800, height=300, color='#ffcf33', entrance=dict(preset='draw', durationFrames=20))
        pen = dict(startFrame=0, durationFrames=40, shape='pen', x=100, y=900, width=800, height=300, color='#0000ff', thickness=30, strokes=[[[0, 100], [400, 100]], [[400, 200], [800, 200]]], entrance=dict(preset='draw', durationFrames=20))
        blank = Image.new('RGB', (270, 480), 'white')
        draw = lambda f: storyboard.overlays(blank, dict(project=project, tracks=[dict(kind='graphics', layers=[paint, pen])]), f, self.job/'assets')
        half, full = draw(9), draw(30)
        for at, early in (((120, 35), True), ((120, 90), False), ((60, 250), True), ((180, 275), False)):
            self.assertEqual(half.getpixel(at) != (255, 255, 255), early, at)
            self.assertNotEqual(full.getpixel(at), (255, 255, 255), at)

    def test_no_storyboard_before_the_sounds_are_decided(self):
        self.put()
        edit.save(self.job/'brief.json', dict(edit.load(self.job/'brief.json'), sound=True))
        self.state['briefHash'] = edit.digest(self.job/'brief.json')
        self.go()
        self.assertEqual((self.status(), list(self.job.glob('storyboard*'))), ('needs_sound', []))
        with self.assertRaisesRegex(ValueError, 'No storyboard is waiting'): self.approve('storyboard', version=1)
        sfx.skip(self.job, 'The song <carries> it')
        self.go()
        self.assertEqual(self.status(), 'awaiting_storyboard_approval')
        self.assertIn('The song &lt;carries&gt; it', (self.job/'storyboard-1.html').read_text(encoding='utf8'))
        self.approve('storyboard', version=1)
        self.go()
        self.assertEqual(self.status(), 'technical_pass')

    def test_samples_only_skip_review(self):
        for raw, review in [('samples/clips', False), ('workspace', True)]:
            with patch.object(edit, 'jobs', self.out), patch.object(edit, 'advance'), patch.object(edit.intake, 'prepare', side_effect=lambda r: (r, {})), \
                    patch('sys.argv', ['edit.py', '--raw', str(edit.root/raw), '--brief', raw]):
                edit.main()
            briefs = [edit.load(p) for p in self.out.glob('*/v001/brief.json')]
            self.assertEqual(next((b['review'], b['sound']) for b in briefs if b['request'] == raw), (review, review))


if __name__ == '__main__':
    unittest.main()
