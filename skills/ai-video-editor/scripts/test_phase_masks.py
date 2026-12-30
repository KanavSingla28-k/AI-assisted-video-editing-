"""Better pipeline, Phase 8: masks, second videos and groups."""
import copy, json, subprocess, tempfile, unittest
from pathlib import Path
from unittest import mock
import numpy as np
from PIL import Image
import cutouts, edit, effects, gates, intake, overlays, parts, revise, sections, storyboard
from runtime_paths import ff

P = dict(id='t', width=1080, height=1920, fps=30, durationFrames=60)


def clip(f, color, seconds=2.0, size='216x384'):
    subprocess.run([str(ff), '-v', 'error', '-y', '-f', 'lavfi', '-i', f'color={color}:s={size}:r=30:d={seconds}', '-pix_fmt', 'yuv420p', '-c:v', 'libx264', str(f)], check=True)
    i = json.loads(intake.ffprobe(f, '-show_streams', '-show_format', '-of', 'json'))
    return dict(kind='video', file=str(f), sha256=intake.digest(f), streams=i['streams'], format=i['format'])


def decisions(**more):
    base = dict(board=[dict(id='a', startFrame=0, durationFrames=30), dict(id='b', startFrame=30, durationFrames=30)], joins=[], layout=[], motion=[], type=[], mix=[], treatment=[],
                selects=[dict(id='a-v', sceneId='a', file='red.mp4', startFrame=0, durationFrames=30, sourceStartFrame=0), dict(id='b-v', sceneId='b', file='blue.mp4', startFrame=30, durationFrames=30, sourceStartFrame=0)])
    return dict(base, **more)


def concept(*o, **more): return dict(dict(shots=[dict(moment='m', **{'in': 0, 'out': 2})], overlays=list(o)), **more)


def video(**kw): return dict(dict(id='v', shot=1, at=0, kind='video', file='blue.mp4', x=0, y=0, **{'from': .5}), **kw)


class Folder(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.job = Path(cls.tmp.name).resolve()/'v001'
        (cls.job/'assets').mkdir(parents=True)
        cls.assets = {f'{c}.mp4': clip(cls.job/'assets'/f'{c}.mp4', c) for c in ('red', 'blue')}

    @classmethod
    def tearDownClass(cls): cls.tmp.cleanup()

    def film(self, d): return edit.compile_edit(copy.deepcopy(d), P, self.assets, self.job, self.job/'assets')[0]


class Written(unittest.TestCase):
    def test_masks_in_stories(self):
        m = overlays.through(dict(circle=[100, 200, 50], invert=True, feather=4, keys=dict(scale=[[0, 1], [1, 3, 'easeIn']])), 60, 'x')
        self.assertEqual((m['kind'], m['x'], m['y'], m['r'], m['invert']), ('circle', 100, 200, 50, True))
        self.assertEqual(m['keyframes']['scale'][1], dict(frame=30, value=3, easing='easeIn'))
        self.assertEqual((overlays.through(dict(box=[100, 200, 50, 60]), 60, 'x')['x']), 125)
        self.assertEqual(overlays.through(dict(text='ONE', size=600), 60, 'x')['text'], 'ONE')
        for bad, words in ((dict(circle=[1, 1, 1], box=[1, 1, 1, 1]), 'one of'), (dict(circle=[1, 1, 1], colour='red'), 'colour'), (dict(text='FAR TOO LONG A LINE', size=600), 'wide'),
                           (dict(text='ONE', size=720, keys=dict(scale=[[0, 1], [1, 34]])), 'pieces missing'), (dict(circle=[1, 1, 1], keys=dict(opacity=[[0, 1]])), 'can change')):
            with self.assertRaisesRegex(ValueError, words): overlays.through(bad, 60, 'x')

    def test_second_video_and_groups(self):
        out = overlays.build(concept(video(group='g'), video(id='w', group='g'), groups=dict(g=dict(keys=dict(x=[[0, 0], [1, 90]]), mask=dict(circle=[540, 960, 300])))), [0, 60], ['s'])
        self.assertEqual([l['sourceStartFrame'] for l in out['layout']], [15, 15])
        self.assertEqual(out['groups'][0]['keyframes']['x'][1]['value'], 90)
        with self.assertRaisesRegex(ValueError, 'no overlay names it'): overlays.build(concept(video(), groups=dict(g={})), [0, 60], ['s'])
        with self.assertRaisesRegex(ValueError, 'describe this group'): overlays.build(concept(video(group='g')), [0, 60], ['s'])
        with self.assertRaisesRegex(ValueError, 'needs file and from'): overlays.build(concept({k: v for k, v in video().items() if k != 'from'}), [0, 60], ['s'])


class Checked(Folder):
    def layer(self, **kw): return dict(dict(id='v', sceneId='a', file='blue.mp4', startFrame=0, durationFrames=20, sourceStartFrame=0, x=0, y=0, width=1080, height=1920), **kw)

    def test_what_the_validator_refuses(self):
        circle = dict(kind='circle', x=1, y=1, r=5)
        self.film(decisions(layout=[self.layer(mask=circle, focus=[.5, .5])]))
        for l, words in ((self.layer(mask=dict(kind='circle', x=1, y=1)), 'needs r'), (self.layer(mask=dict(circle, keyframes=dict(scale=[dict(frame=0, value=1), dict(frame=20, value=2)]))), 'fit'),
                         (self.layer(group='g'), 'unknown group'), (self.layer(mask=dict(kind='person', x=1, y=1, file='none.webm')), 'does not exist'), (self.layer(sourceStartFrame=50), 'Source overrun')):
            with self.assertRaisesRegex(ValueError, words): self.film(decisions(layout=[l]))
        with self.assertRaisesRegex(ValueError, 'nothing belongs'): self.film(decisions(groups=[dict(id='g')]))

    def test_a_group_is_drawn_in_one_piece(self):
        t = self.film(decisions(motion=[dict(id=n, sceneId=s, shape='card', startFrame=f, durationFrames=10, x=0, y=0, width=100, height=100, group='g') for n, s, f in (('m', 'a', 0), ('n', 'b', 40))], groups=[dict(id='g')]))
        self.assertEqual(sections.split(t), [(0, 60)])
        t['tracks'][-1]['layers'].pop()
        self.assertEqual(sections.split(t), [(0, 30), (30, 60)])
        self.assertEqual((len(sections.part(t, 0, 30)['groups']), len(sections.part(t, 30, 60)['groups'])), (1, 0))

    def test_what_the_engine_draws(self):
        """One picture for each kind, drawn by the engine: red below, blue seen through the mask."""
        whole = lambda n, **kw: self.layer(id=n, **kw)
        films = dict(circle=decisions(layout=[whole('v', mask=dict(kind='circle', x=540, y=960, r=300))]), invert=decisions(layout=[whole('v', mask=dict(kind='circle', x=540, y=960, r=300, invert=True))]),
                     text=decisions(layout=[whole('v', mask=dict(kind='text', x=540, y=960, text='I', font='anton', fontSize=900))]), half=decisions(layout=[whole('v', width=540)]),
                     moved=decisions(layout=[whole('v', width=540, group='g')], groups=[dict(id='g', keyframes=dict(x=[dict(frame=0, value=540)]))]),
                     window=decisions(layout=[whole('v', group='g')], groups=[dict(id='g', mask=dict(kind='box', x=540, y=300, width=1080, height=600))]))
        parts.lettering(self.job)
        drawn = {n: np.asarray(Image.open(storyboard.drawn(self.job, self.film(d), [5])[5]).convert('RGB')).astype(int) for n, d in films.items()}
        def blue(n, x, y): return bool(drawn[n][y//2, x//2, 2] > 150 > 100 > drawn[n][y//2, x//2, 0])
        self.assertEqual([[blue(n, *p) for p in ((540, 960), (60, 60), (1000, 960))] for n in films], [[True, False, False], [False, True, True], [True, False, False], [blue('half', 540, 960), True, False], [blue('moved', 540, 960), False, True], [False, True, False]])

    def test_only_layered_frames_are_drawn_by_the_engine(self):
        t = self.film(decisions(layout=[self.layer()]))
        self.assertTrue(storyboard.layered(t, 5))
        self.assertFalse(storyboard.layered(t, 25))
        self.assertFalse(storyboard.layered(self.film(decisions()), 5))


class Whole(Folder):
    def test_the_page_shows_what_the_renderer_draws(self):
        d, made = effects.opened(decisions(joins=[dict(sceneId='b', type='open', reason='x', way='curtain', seconds=.5)]), self.assets, self.job/'assets', P)
        d['layout'].append(dict(id='v', sceneId='a', file='blue.mp4', startFrame=0, durationFrames=30, sourceStartFrame=0, x=0, y=0, width=1080, height=1920, mask=dict(kind='text', x=540, y=960, text='ONE', font='anton', fontSize=600)))
        d['treatment'] = [dict(title='x'), dict(shots=[dict(sceneId=s, what='x', job='y') for s in 'ab'])]
        e = storyboard.build(self.job, self.film(d), dict(decisions=d), 'k')
        text = (self.job/e['file']).read_text(encoding='utf8')
        for said in ('Second video', 'Seen through the words ONE', 'Opens through the last picture, like a curtain'): self.assertIn(said, text)
        self.assertNotIn('Everywhere but in', text)
        self.assertTrue(list((self.job/'board').glob('*/*.png')))

    def test_a_trim_keeps_a_second_video_and_its_mask_together(self):
        m = dict(kind='circle', x=540, y=960, r=300, keyframes=dict(scale=[dict(frame=0, value=1), dict(frame=20, value=3)]))
        d = decisions(layout=[dict(id='v', sceneId='a', file='blue.mp4', startFrame=0, durationFrames=30, sourceStartFrame=5, x=0, y=0, width=1080, height=1920, mask=m)])
        out = revise.revise(dict(decisions=d, project=P), [dict(shot='a', trim=dict(head=10))])[0]
        l = out['decisions']['layout'][0]
        self.assertEqual((l['sourceStartFrame'], l['durationFrames']), (15, 20))
        self.assertEqual(l['mask']['keyframes']['scale'], [dict(frame=0, value=2.0), dict(frame=10, value=3)])
        edit.compile_edit(copy.deepcopy(out['decisions']), out['project'], self.assets, self.job, self.job/'assets')


class Rendered(Folder):
    def render(self, d, name):
        """The film as a preview makes it: compiled, drawn in sections, joined with its sound."""
        parts.lettering(self.job)
        d = dict(d, joins=effects.resolve(d, self.job/'assets', P))
        t, out = edit.compile_edit(copy.deepcopy(d), P, self.assets, self.job, self.job/'assets')[0], self.job/f'{name}.mp4'
        with mock.patch.object(sections, 'store', self.job/'sections'): edit.render(self.job, t, out, .25)
        return t, out, gates.read(out, (180, 320))

    def test_an_object_cut_renders_with_sound(self):
        f = self.job/'assets/tone.wav'
        subprocess.run([str(ff), '-v', 'error', '-y', '-f', 'lavfi', '-i', 'sine=frequency=330:sample_rate=48000:duration=2', '-ac', '2', str(f)], check=True)
        i = json.loads(intake.ffprobe(f, '-show_streams', '-show_format', '-of', 'json'))
        self.assets['tone.wav'] = dict(kind='audio', file=str(f), sha256=intake.digest(f), streams=i['streams'], format=i['format'])
        passing = dict(type='object', before=1, after=10, side='right', path=[round(n/9, 3) for n in range(10)])
        t, out, frames = self.render(decisions(joins=[dict(sceneId='b', reason='x', effect=passing)], mix=[dict(id='m', sceneId='a', file='tone.wav', startFrame=0, durationFrames=60, volume=.5)]), 'object')
        self.assertIn('audio', [s['codec_type'] for s in json.loads(intake.ffprobe(out, '-show_streams', '-of', 'json'))['streams']])
        self.assertEqual(len(frames), 60)
        red = lambda n: (frames[n][:, :, 0].astype(int) > frames[n][:, :, 2]).mean()
        self.assertEqual((red(20), red(50)), (1, 0))
        self.assertTrue(.1 < red(35) < .9)         # half way: both shots are on the screen

    def test_a_masked_shot_may_show_the_background(self):
        d = decisions()
        d['selects'][1]['mask'] = dict(kind='text', x=540, y=960, text='BIG', font='anton', fontSize=700)
        t, out, frames = self.render(d, 'masked')
        said = lambda film: [(x['frame'], x['what']) for x in gates.visual(film, frames, self.job/'joins.jpg')[0] if 'background shows' in x['what']]
        self.assertEqual(said(t), [])
        plain = copy.deepcopy(t)                   # the same pictures without a planned mask are still a fault
        for k in plain['tracks']:
            for l in k['layers']: l.pop('mask', None)
        self.assertEqual(said(plain), [(30, 'the background shows at an edge for 30 frames')])


class Outline(unittest.TestCase):
    def test_a_moving_head_stays_and_a_leaf_goes(self):
        a = np.zeros((9, 400, 400), np.uint8)
        for i in range(9): a[i, 150:300, 150+3*i:200+3*i] = 255      # walks three pixels a frame
        a[4, 20:140, 160:180] = 255                                   # one frame takes a trunk for a hat
        a[6, 150:200] = 0                                             # one frame loses the head
        out = cutouts.outline(a)
        self.assertEqual(int(out[4, 60, 170]), 0)
        self.assertEqual(int(out[6, 170, 190]), 255)
        self.assertEqual(int(out[0, 250, 151]), 255)
        self.assertEqual(int(out[8, 250, 222]), 255)


class Register(unittest.TestCase):
    def test_a_frozen_frame_is_known_when_the_film_is_exported(self):
        with tempfile.TemporaryDirectory() as d:
            j = Path(d)
            (j/'drawn/out').mkdir(parents=True)
            edit.save(j/'media.json', []); edit.save(j/'drawn/files.json', dict(files={'x-still.png': dict(sha256='1')}))
            self.assertEqual(edit.catalogue(j)[str(j/'drawn/out/x-still.png')]['sha256'], '1')

if __name__ == '__main__': unittest.main()
