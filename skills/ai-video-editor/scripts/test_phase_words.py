"""Words that land piece by piece or follow a line, the brush, the typefaces and frozen frames. Generated pictures only."""
import copy, json, re, subprocess, sys, tempfile, unittest
from pathlib import Path
import numpy as np
from PIL import Image
import card, depth, drawing, edit, intake, moves, overlays, slop, story, storyboard, talk, typefaces
from runtime_paths import ff, root

INK = '#2040a0'


def concept(over=(), **join):
    shots = [dict({'in': .5, 'out': 2.5}, moment='a', job='-', ifRemoved='-', joins='-'), dict({'in': 1, 'out': 3}, moment='b', job='-', ifRemoved='-', joins='-')]
    if join: shots[1]['effect'] = dict(dict(reason='sample', fallback='straight cut', type='brush'), **join)
    return dict(id='x', dials={k: 5 for k in story.DIALS}, shots=shots, overlays=list(over))


def plan(c):
    clips = [dict(file=f, seconds=4, size=[1080, 1920], sound=False) for f in ('a.mp4', 'b.mp4')]
    return story.plan(c, dict(moments=[dict(id=f[0], file=f, what='-', sound='none') for f in ('a.mp4', 'b.mp4')]), dict(clips=clips), None)


def text(**k): return dict(dict(id='t', shot=1, at=.2, kind='text', text='two words', fontSize=120, x=100, y=600, color=INK), **k)


class Words(unittest.TestCase):
    def test_letters_land_in_order_and_words_when_they_are_said(self):
        r = moves.landing('ab cd', dict(by='letters', style='pop', every=.1, length=.2), 30)
        self.assertEqual((r['starts'], r['length']), ([0, 3, 6, 9], 6))
        r = moves.landing('abcd ef', dict(by='letters', style='drop', every=.5, at=[0, .4]), 30)
        self.assertLess(max(r['starts'][:4]), 12)            # the first word is complete before the second is said
        self.assertEqual(moves.lands(dict(text='abcd ef', reveal=r)), [0, 12])
        for spec in (dict(by='letters', style='spin'), dict(by='letters', style='pop', at=[1]), dict(style='pop', slow=1)):
            with self.assertRaises(ValueError): moves.landing('ab cd', spec, 30)
        with self.assertRaises(ValueError): moves.landing('ab', dict(by='letters', style='pop'), 30, font='hindi')

    def test_plan_makes_them_and_refuses_what_cannot_be_read(self):
        l = plan(concept([text(reveal=dict(by='words', style='rise'))]))['decisions']['type'][0]
        self.assertEqual(l['reveal']['starts'], [0, 6])
        for bad in (dict(reveal=dict(style='pop'), **{'in': ['fade', .2]}), dict(reveal=dict(style='pop', every=.4)), dict(path=[[0, 0], [60, 90], [120, 0]]),
                    dict(path=[[0, 0], [900, 0]], reveal=dict(style='pop')), dict(keys=dict(along=[[0, 0], [1, 9]]))):
            with self.assertRaises(ValueError): plan(concept([text(**bad)]))

    def test_storyboard_shows_a_word_on_its_way(self):
        l = dict(text='WORD', font='heavy', fontSize=200, color='#ffffff', shadow=False, reveal=moves.landing('WORD', dict(style='drop', every=.1), 30))
        ink = lambda at: np.asarray(storyboard.tile(l, 'text', .5, 1, None, at)[0])[..., 3].sum()
        self.assertLess(ink(0), ink(6)); self.assertLess(ink(6), ink(60))
        plain = np.asarray(storyboard.tile({k: v for k, v in l.items() if k != 'reveal'}, 'text', .5, 1, None)[0])
        self.assertTrue(np.array_equal(plain, np.asarray(storyboard.tile(l, 'text', .5, 1, None, 60)[0])))

    def test_measuring_sees_landings(self):
        self.assertEqual(slop.arrives(dict(reveal=dict(by='letters', style='pop')), 30), 'letters pop')

    def test_depth_words_can_land_letter_by_letter(self):
        l = dict(text='BIG WORD', font='heavy', durationFrames=60, entrance=dict(preset='rise', durationFrames=6))
        depth.byletter(l, dict(letters='drop'), .05)
        self.assertNotIn('entrance', l); self.assertLess(moves.done(l), 45)
        h = dict(text='बड़ा', font='hindi', durationFrames=60, entrance={})
        depth.byletter(h, dict(letters='drop'), .05); self.assertNotIn('reveal', h)


class Brush(unittest.TestCase):
    def test_every_way_fills_the_picture_and_another_seed_is_another_hand(self):
        for way in moves.WAYS:
            c = moves.cover(way, 3)
            self.assertNotEqual(c['strokes'], moves.cover(way, 4)['strokes'])
            half, full = (np.asarray(storyboard.brushed((270, 480), c['strokes'], c['thickness'], 3, p, .25)[0]).mean()/255 for p in (.4, 1))
            self.assertLess(half, .85, way); self.assertGreater(full, .93, way); self.assertGreater(full, half)
        self.assertEqual(np.asarray(storyboard.painted((27, 48), moves.cover('up', 1), 1)).min(), 255)

    def test_join_needs_a_way_and_never_the_same_twice(self):
        c = concept(way='left')
        c['shots'].append(dict(copy.deepcopy(c['shots'][1]), moment='a', **{'in': 1, 'out': 3}))
        cards = dict(moments=[dict(id=f[0], file=f, what='-', sound='none', start=0, end=4, prepare=0, peak=2, finish=4) for f in ('a.mp4', 'b.mp4')])
        say = lambda c: ' '.join(map(str, story.check(dict(concepts=[c], choice={}), cards, dict(clips=[dict(file=f, seconds=4, size=[1080, 1920], sound=False) for f in ('a.mp4', 'b.mp4')]))))
        self.assertIn('two brush joins go the same way', say(c))
        c['shots'][2]['effect']['way'] = 'right'
        self.assertNotIn('brush', say(c))
        c['shots'][2]['effect'].pop('way'); self.assertIn('needs way', say(c))
        with self.assertRaises(ValueError): moves.cover('sideways', 1)

    def test_plan_compiles_and_renderer_check_accepts_it(self):
        over = [text(reveal=dict(style='stand')), text(id='p', path=[[0, 200], [400, 100], [800, 200]], text='on a line', keys=dict(along=[[0, 0], [1, 100]])),
                dict(id='b', shot=2, at=.2, kind='brush', points=[[0, 0], [300, 40]], x=100, y=900, color=INK, **{'in': ['draw', .3]})]
        p = plan(concept(over, way='up'))
        d = p['decisions']
        for k, kind in (('selects', 'visual'), ('type', 'text'), ('motion', 'graphics')): self.assertTrue(d[k])
        join = d['joins'][0]
        self.assertTrue(join['strokes'])
        t = dict(version=1, project=p['project'], scenes=[dict(b) for b in d['board']], tracks=[dict(id=k, kind=kind, layers=d[k]) for k, kind in (('selects', 'visual'), ('motion', 'graphics'), ('type', 'text'))])
        t['scenes'][1]['transitionIn'] = {k: join[k] for k in ('type', 'overlapFrames', 'strokes', 'thickness', 'seed')}
        import jsonschema
        jsonschema.Draft202012Validator(json.loads((root/'schemas/timeline.schema.json').read_text(encoding='utf8'))).validate(json.loads(json.dumps(t)))


class SameNumbers(unittest.TestCase):
    def test_renderer_and_storyboard_agree(self):
        js = (root/'engine/index.jsx').read_text(encoding='utf8').replace('\r\n', '\n')
        parts = [re.search(p, js, re.S | re.M).group(0) for p in (r'^const over=.*?$', r'^function pose\(.*?^}', r'^const far=.*?$', r'^const lengthOf=.*?$', r'^function partOf\(.*?^}', r'^function beside\(.*?^}')]
        line = [[0, 0], [100, 40], [250, -30], [400, 10]]
        run = '\n'.join(parts)+f"\nconst L={line};console.log(JSON.stringify([['pop','drop','rise','turn','stand','type'].map(s=>[0,.2,.5,.9,1].map(p=>pose(s,p))),partOf(L,50,300),beside(L,12),lengthOf(L)]))"
        got = json.loads(subprocess.run(['node', '-e', run], capture_output=True, text=True, check=True).stdout)
        for row, s in zip(got[0], ('pop', 'drop', 'rise', 'turn', 'stand', 'type')):
            for g, p in zip(row, (0, .2, .5, .9, 1)):
                o, _, y, scale, up, turn = moves.pose(s, p)
                np.testing.assert_allclose(g, [o, y, scale, up, turn], atol=1e-9)
        np.testing.assert_allclose(got[1], moves.cut(line, 50, 300)); np.testing.assert_allclose(got[2], moves.beside(line, 12)); self.assertAlmostEqual(got[3], moves.length(line))


class Frozen(unittest.TestCase):
    def test_a_frozen_frame_joins_the_film_and_a_changed_one_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            job = Path(d); (job/'assets').mkdir(); f = job/'assets/a.mp4'
            subprocess.run([str(ff), '-v', 'error', '-f', 'lavfi', '-i', 'testsrc2=s=270x480:r=30:d=2', '-pix_fmt', 'yuv420p', str(f)], check=True)
            intake.save(job/'media.json', [dict(kind='video', role='raw', file=str(f), format=dict(duration=2))]); intake.save(job/'sources.json', {'a.mp4': str(f)})
            self.assertIn('stop-still.png', drawing.still(job, 'a.mp4', 1, 'stop'))
            with Image.open(job/'drawn/out/stop-still.png') as im: self.assertEqual(im.size, (1080, 1920))
            p = plan(concept([dict(id='d', shot=1, at=.2, kind='picture', file='stop-still.png', width=400, height=400, x=100, y=100)]))
            self.assertIn('stop-still.png', drawing.bundled(p, {}, job/'assets', job))
            Image.new('RGB', (9, 9)).save(job/'drawn/out/stop-still.png')
            with self.assertRaises(ValueError): drawing.bundled(p, {}, job/'assets', job)


class Typefaces(unittest.TestCase):
    def test_every_typeface_is_here_unchanged_with_its_licence_and_known_everywhere(self):
        schema = json.loads((root/'schemas/timeline.schema.json').read_text(encoding='utf8'))
        for n, x in typefaces.ALL.items():
            self.assertEqual(intake.digest(typefaces.path(n)), x['sha256'], n)
            self.assertIn('SIL OPEN FONT LICENSE', (root/'typefaces'/x['licence']).read_text(encoding='utf8').upper())
            self.assertIn(n, schema['$defs']['layer']['properties']['font']['enum'])
            w, _ = overlays.room(dict(text='Hello', font=n), 80); self.assertGreater(w, 60)
        with self.assertRaises(ValueError): moves.landing('\u0928\u092e', dict(by='letters', style='pop'), 30, font='kalam')


def word(p, i, font='sans', **k): return dict(dict(id=f'word-1-{p}-{i}', sceneId='a', text='word', startFrame=30*p, durationFrames=20, font=font, color='#222222', x=1, y=1, entrance=dict(preset='flick', durationFrames=3)), **k)


def film(text=(), shots=2, **k):
    n = 360//shots
    return dict(project=dict(id='x', width=1080, height=1920, fps=30, durationFrames=n*shots), scenes=[dict(id='abcdef'[i], startFrame=i*n, durationFrames=n) for i in range(shots)],
                tracks=[dict(kind='visual', layers=[dict(dict(id=f'v{i}', sceneId='abcdef'[i], file='a.mp4', startFrame=i*n, durationFrames=n), **k) for i in range(shots)]), dict(kind='text', layers=list(text))])


class Restraint(unittest.TestCase):
    def rules(self, t): return {x['rule'] for x in slop.judge(t)}

    def test_one_style_of_lettering(self):
        pretty = [word(p, i, 'italic' if i == 3 else 'sans') for p in range(3) for i in range(1, 4)]
        self.assertIn('T6', self.rules(film(pretty)))
        self.assertNotIn('T6', self.rules(film([dict(l, font='sans', color='#aa0000' if l['font'] == 'italic' else l['color']) for l in pretty])))
        self.assertNotIn('T6', self.rules(film([word(p, i, 'hindi' if i == 3 else 'sans') for p in range(3) for i in range(1, 4)])))

    def test_something_must_be_left_alone(self):
        busy = [word(p, 1, startFrame=p*40, durationFrames=40) for p in range(9)]
        self.assertIn('R6', self.rules(film(busy)))
        self.assertNotIn('R6', self.rules(film(busy[:6])))
        plain = [dict(l, id=f'caption-1-{i}') for i, l in enumerate(busy)]
        for l in plain: l.pop('entrance')
        self.assertNotIn('R6', self.rules(film(plain)))

    def test_filters_and_chasing(self):
        self.assertIn('L5', self.rules(film(filter='contrast(1.25) saturate(0.6)'))); self.assertNotIn('L5', self.rules(film(filter='contrast(1.05) saturate(1.1)')))
        chase = dict(x=[dict(frame=i*10, value=i*i) for i in range(8)])
        self.assertIn('M9', self.rules(film(keyframes=chase))); self.assertNotIn('M9', self.rules(film()))


class Photos(unittest.TestCase):
    def test_an_upright_photo_is_upright_everywhere_and_may_come_back(self):
        import moments
        with tempfile.TemporaryDirectory() as d:
            job = Path(d); (job/'assets').mkdir()
            im = Image.new('RGB', (600, 400), '#102030'); im.paste('#ff0000', (0, 0, 60, 400))
            tag = Image.Exif(); tag[274] = 8                       # held upright, saved lying down
            im.save(job/'assets/a.jpg', exif=tag, quality=95)
            intake.save(job/'media.json', [dict(kind='still', role='raw', file=str(job/'assets/a.jpg'))])
            got = moments.stills(job)
            self.assertEqual(got[0]['size'], [400, 600])
            seen = storyboard.picture(dict(file='a.jpg', objectFit='contain'), job/'assets', dict(width=400, height=600), 0, 400)
            self.assertGreater(seen.getpixel((200, 590))[0], 200); self.assertLess(seen.getpixel((200, 10))[0], 60)
            shot = dict(moment='m', out=1, job='x', ifRemoved='y', joins='z', cut='free'); shot['in'] = 0
            c = concept([]); c.update(shots=[dict(shot, whole=True, move=[[0, dict(scale=1)], [.5, dict(scale=2.8)]]), dict(shot)], background='#7a0c22')
            cards = dict(moments=[dict(id='m', file='a.jpg', start=0, prepare=0, peak=1, finish=3, end=3, what='w', sound='none')])
            p = story.plan(c, cards, dict(clips=got), None)
            self.assertEqual(p['project']['background'], '#7a0c22')
            a, b = p['decisions']['selects']
            self.assertEqual((a['objectFit'], a['sourceStartFrame'], b['sourceStartFrame']), ('contain', 0, 0)); self.assertEqual(p['decisions']['mix'], [])


class Whole(unittest.TestCase):
    def test_only_a_photo_shown_whole_on_purpose_may_show_the_background(self):
        import gates
        layer = lambda **k: dict(dict(file='a.jpg', startFrame=10, durationFrames=20, objectFit='contain'), **k)
        film = lambda l, **p: dict(project=p, tracks=[dict(kind='visual', layers=[l])])
        self.assertEqual(int(gates.shown_whole(film(layer(), background='#7a0c22'), 40).sum()), 20)
        self.assertFalse(gates.shown_whole(film(layer()), 40).any())
        self.assertFalse(gates.shown_whole(film(layer(keyframes=dict(scale=[dict(frame=0, value=1.18)])), background='#7a0c22'), 40).any())
        self.assertFalse(gates.shown_whole(film(layer(file='a.mp4'), background='#7a0c22'), 40).any())


class Plain(unittest.TestCase):
    def test_a_plain_line_is_a_shot_of_its_own_without_a_gap(self):
        line = lambda i, a, b, **k: dict(dict(id=i, file='a.mp4', start=a, end=b, text='one two', sure=1, keep=True), **k)
        sounds = {'a.mp4': [(1, 2), (2.1, 3), (3.1, 4)]}
        got = talk.pieces(dict(lines=[line('x', 1, 2), line('y', 2.1, 3, plain=True), line('z', 3.1, 4)]), sounds, {'a.mp4': 5})
        self.assertEqual([len(p['lines']) for p in got], [1, 1, 1])
        self.assertEqual([p['last'] for p in got[:2]], [p['first'] for p in got[1:]])
        self.assertEqual(len(talk.pieces(dict(lines=[line('x', 1, 2), line('y', 2.1, 3)]), sounds, {'a.mp4': 5})), 1)

    def test_phrases_of_a_plain_line(self):
        self.assertEqual(depth.simple(dict(text='I learned a lot. I recommend you choosing this')), 'I learned a lot. | I recommend you | choosing this')


class Recipes(unittest.TestCase):
    def test_no_recipe_brings_a_ready_typeface(self):
        for r in json.loads((root/'recipes.json').read_text(encoding='utf8'))['recipes']:
            self.assertNotIn('font', r['words'], r['id'])


if __name__ == '__main__': unittest.main()
