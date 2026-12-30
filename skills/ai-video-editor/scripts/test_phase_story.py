"""Upgrade Phase 2: competing concepts and straight-cut plans."""
import copy, tempfile, unittest
from pathlib import Path
import letters, overlays, story, storyboard

CARDS = [dict(id=i, file=i+'.mp4', start=1, prepare=1, peak=2, finish=3, end=4, sound='x', what='x') for i in 'abcdef']
MOMENTS = dict(moments=CARDS)
SIGNALS = dict(clips=[dict(file=i+'.mp4', seconds=6, size=[1920, 1080], sound={}) for i in 'abcdef'])
SONG = dict(lastSound=60, beat=dict(confidence='high', times=[i*.5 for i in range(100)]))


def concept(id, shots, question):
    return dict(id=id, question=question, dials={k: 5 for k in story.DIALS}, music=dict(start=0, levels=[[0, .8]]),
                shots=[dict({'in': 1, 'out': 3}, moment=m, job='x', ifRemoved='x', joins='x', cut='on') for m in shots],
                **{k: 'x' for k in story.NEED if k != 'question'})


class Story(unittest.TestCase):
    def setUp(self):
        self.data = dict(concepts=[concept('one', 'abc', 'Who left?'), concept('two', 'def', 'Who stayed?')], choice=dict(ranking=['two'], reason='x'))

    def problems(self):
        return ' | '.join(story.check(self.data, MOMENTS, SIGNALS, SONG))

    def test_good(self):
        self.assertEqual(self.problems(), '')

    def test_concepts_must_differ(self):
        self.data['concepts'][1] = concept('two', 'acb', 'Who left?')
        text = self.problems()
        for words in ('share 100%', 'open and end differently', 'same question'):
            self.assertIn(words, text)

    def test_shot_problems(self):
        for change, words in [(dict(out=7), 'outside the clip'), ({'in': 3.2, 'out': 5}, 'misses the moment'), (dict(cut='before'), 'from the beat'), (dict(ifRemoved=''), 'missing ifRemoved'),
                              (dict(moment='z'), 'no card'), (dict(focus=[[2, 1.4]]), 'focus'), (dict(closer=3), 'too soft'), (dict(joins=''), 'follows the shot before'), (dict(moment='a'), 'repeats footage')]:
            with self.subTest(words=words):
                keep = copy.deepcopy(self.data)
                self.data['concepts'][0]['shots'][1].update(change)
                self.assertIn(words, self.problems())
                self.data = keep

    def test_not_enough_footage(self):
        few = dict(moments=[dict(m, end=1.5) for m in CARDS])
        self.assertIn('longer than the 3.0 s of good footage', ' '.join(story.check(self.data, few, SIGNALS)))

    def test_plan_is_straight_cuts_without_gaps(self):
        c = self.data['concepts'][0]
        c['shots'][0]['focus'] = [[1, 0], [3, 1]]
        c['shots'][1].update(closer=1.3, focusY=0)
        p = story.plan(c, MOMENTS, SIGNALS, 'song.mp3')
        d = p['decisions']
        self.assertEqual((d['joins'], d['layout'], d['motion'], d['type']), ([], [], [], []))
        at = 0
        for s in d['board']:
            self.assertEqual(s['startFrame'], at)
            at += s['durationFrames']
        self.assertEqual(at, p['project']['durationFrames'])
        # Even the most extreme focus must never show past the picture's edge.
        for v in d['selects']:
            k = v['keyframes']
            wide = 1080*k['scale'][0]['value']
            self.assertTrue(all(abs(q['value']) <= (wide-1080)/2 for q in k['x']))
            self.assertTrue(all(abs(q['value']) <= (wide*1080/1920-1920)/2 for q in k.get('y', [])))

    def upright(self):
        s = dict(clips=[dict(c, size=[1080, 1920], sound=dict(x=1)) for c in SIGNALS['clips']])
        c = self.data['concepts'][0]
        c.pop('music')
        return c, s

    def test_how_close_depends_on_the_clip(self):
        for closer, size, wrong in ((1.5, None, False), (1.5, [1920, 1080], False), (2, [1080, 1920], False), (2.2, [1080, 1920], False), (2.3, [2160, 3840], True), (2, [1920, 1080], True), (2, [3840, 2160], False), (1.6, None, True), (.9, [1080, 1920], True)):
            with self.subTest((closer, size)): self.assertEqual(story.soft(closer, size), wrong)

    def test_upright_clip_can_be_framed_closer(self):
        c, s = self.upright()
        for x, y in ((0, 0), (1, 1), (.6, .4)):
            c['shots'][1].update(closer=1.3, focus=[[1, x]], focusY=y)
            v = story.plan(c, MOMENTS, s, None)['decisions']['selects']
            self.assertNotIn('keyframes', v[0])
            k = v[1]['keyframes']
            self.assertEqual(k['scale'][0]['value'], 1.3)
            self.assertLessEqual(abs(k['x'][0]['value']), 1080*.3/2)
            self.assertLessEqual(abs(k['y'][0]['value']), 1920*.3/2)
        self.assertEqual((k['x'][0]['value'], k['y'][0]['value']), (-140.4, 249.6))

    def test_grade(self):
        c, s = self.upright()
        c['grade'] = dict(contrast=1.1)
        c['shots'][1]['grade'] = dict(brightness=.9, saturate=1.2)
        c['shots'][2]['grade'] = {}
        v = story.plan(c, MOMENTS, s, None)['decisions']['selects']
        self.assertEqual([x.get('filter') for x in v], ['contrast(1.1)', 'saturate(1.2) brightness(0.9)', None])
        for bad in (dict(contrast=2), dict(hue=1), 'warm'):
            c['grade'] = bad
            self.assertIn('grade may hold only', self.problems())

    def test_sound_runs_unbroken_only_when_it_continues(self):
        c, s = self.upright()
        c['shots'] = [dict({'in': a, 'out': b}, moment='a', job='x', ifRemoved='x', joins='x', cut='free', sound=v) for a, b, v in ((1, 2, .6), (2, 3, .6), (3.5, 4, .6), (4, 5, .3))]
        m = story.plan(c, MOMENTS, s, None)['decisions']['mix']
        self.assertEqual([('entrance' in x, 'exit' in x) for x in m], [(True, False), (False, True), (True, True), (True, True)])
        self.assertEqual(m[-1]['exit']['durationFrames'], 24)

    def test_storyboard_draws_the_grade(self):
        im = storyboard.Image.new('RGB', (270, 480), (200, 100, 50))
        draw = lambda **k: storyboard.lay(im, k, dict(width=1080, height=1920), 0).getpixel((9, 9))
        self.assertEqual(draw(), (200, 100, 50))
        self.assertEqual(draw(filter='brightness(0.5)'), (100, 50, 25))
        self.assertEqual(draw(filter='contrast(1.2)'), (215, 95, 34))
        self.assertEqual(len(set(draw(filter='saturate(0)'))), 1)


class Overlays(unittest.TestCase):
    def setUp(self):
        self.c = concept('one', 'abc', 'Who left?')
        self.c['overlays'] = [dict(id='box', shot=1, at=1, until='end', kind='paint', x=90, y=300, width=900, height=300, color='#ffcf33', **{'in': ['draw', .5]}),
                              dict(id='words', shot=2, clipAt=2, kind='write', text='Go Far', size=150, x=130, y=350, sound='pop', **{'in': ['draw', 1]}),
                              dict(id='title', shot=3, at=0, until=dict(shot=3, at=1.5), kind='text', text='Done', font='serif', fontSize=90, x=100, y=900, color='#ffffff')]
        self.c['sounds'] = [dict(shot=3, at=1, file='impact', volume=.4)]

    def plan(self):
        return story.plan(self.c, MOMENTS, SIGNALS, 'song.mp3')['decisions']

    def test_story_data_becomes_layers(self):
        d = self.plan()
        box, words = d['motion']
        self.assertEqual((box['startFrame'], box['durationFrames'], box['acrossCuts'], box['sceneId']), (30, 150, True, 's1-a'))
        self.assertEqual((words['startFrame'], words['durationFrames'], words['shape'], words['text']), (90, 30, 'pen', 'Go Far'))
        self.assertNotIn('acrossCuts', words)
        self.assertEqual((d['type'][0]['startFrame'], d['type'][0]['durationFrames']), (120, 45))
        self.assertEqual([(l['file'], l['startFrame']) for l in d['mix'][-2:]], [('pop.wav', 90), ('impact.wav', 150)])
        self.assertTrue(all(0 <= x <= words['width'] and 0 <= y <= words['height'] for s in words['strokes'] for x, y in s))

    def test_overlay_problems_are_named(self):
        for i, change, words in [(0, dict(x=300), 'runs outside'), (0, dict(kind='star'), 'kind must be'), (1, dict(at=1), 'either at'), (1, dict(clipAt=5), 'outside shot 2'), (1, dict(text='Go 地'), 'no letter for'),
                                 (1, dict(id='box'), 'its own id'), (1, dict(sound='bang'), 'built-in sounds'), (2, {'in': ['draw', .2]}, 'can be drawn'), (2, {'in': ['fade', 2]}, 'longer than'), (2, dict(colour='x'), 'does not understand colour')]:
            with self.subTest(words=words):
                keep = copy.deepcopy(self.c)
                self.c['overlays'][i].update(change)
                data = dict(concepts=[self.c, concept('two', 'def', 'Who stayed?')], choice=dict(ranking=['two'], reason='x'))
                self.assertIn(words, ' '.join(story.check(data, MOMENTS, SIGNALS)))
                self.c = keep

    def test_words_under_a_tick_are_pointed_out(self):
        self.assertEqual(overlays.clashes(self.plan()), [])
        self.c['overlays'].append(dict(id='tick', shot=2, at=1.5, kind='check', x=300, y=360, width=100, height=90))
        self.assertEqual(overlays.clashes(self.plan()), ['words and tick overlap on screen'])

    def test_repeated_words_are_pointed_out(self):
        said = lambda *w: dict(type=[dict(text=x) for x in w])
        self.assertIn('"two" is written 3 times', overlays.repeated(said('two', 'Two.', 'two', 'one'))[0])
        self.assertEqual(overlays.repeated(said('Two\nbins.', 'Two\nmore.', 'two', 'One')), [])

    def test_camera_move(self):
        s = self.c['shots'][1]
        s['move'] = [[0, dict(tiltX=30, scale=1.2)], [1, dict(tiltX=0, scale=1.5), 'soft']]
        with self.assertRaisesRegex(ValueError, 'empty edge'): self.plan()
        s['backdrop'] = True
        v = self.plan()['selects'][1]
        self.assertEqual((v['backdrop'], v['keyframes']['tiltX'][1]), (True, dict(frame=30, value=0, easing='soft')))
        s['closer'] = 1.2
        with self.assertRaisesRegex(ValueError, 'not both'): self.plan()
        self.c['shots'][1] = dict({k: x for k, x in s.items() if k not in ('closer', 'backdrop')}, move=[[0, dict(scale=1, x=50)]])
        with self.assertRaisesRegex(ValueError, 'empty edge'): self.plan()

    def test_every_letter_can_be_written(self):
        for c in letters.GLYPHS:
            strokes, w, h = letters.write('a'+c, 100)
            self.assertTrue(all(len(s) > 1 for s in strokes) and w > 0 and h > 0, c)

    def test_built_in_sound_is_brought_into_the_job(self):
        want = dict(decisions=dict(mix=[dict(file='pop.wav'), dict(file='song.mp3')]))
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            for _ in range(2):   # a second run reuses it
                out = overlays.bundled(want, {}, t, t/'bundled.json')
                self.assertEqual((list(out), out['pop.wav']['role']), (['pop.wav'], 'bundled'))
            self.assertEqual(overlays.bundled(want, {'pop.wav': {}}, t, t/'x.json'), {})   # the creator's own file wins
            (t/'pop.wav').write_bytes(b'other')
            with self.assertRaisesRegex(ValueError, 'not the built-in'): overlays.bundled(want, {}, t, t/'bundled.json')


class Soft(unittest.TestCase):
    """Dissolves, wipes and fades asked for in stories.json."""
    def setUp(self):
        self.c = concept('one', 'abc', 'Who left?')

    def plan(self, **effect):
        if effect: self.c['shots'][1]['effect'] = dict(reason='x', fallback='cut', **effect)
        return story.plan(self.c, MOMENTS, SIGNALS, 'song.mp3')

    def test_overlap_leaves_the_beat_and_length_alone(self):
        self.c['overlays'] = [dict(id='t', shot=2, at=0, kind='text', text='Hi', x=100, y=900, follow=dict(at=0, box=[1, 1, 9, 9]))]
        plain = self.plan()
        for kind in ('dissolve', 'wipe'):
            p = self.plan(type=kind, seconds=.7)
            d = p['decisions']
            self.assertEqual(p['project']['durationFrames'], plain['project']['durationFrames'])
            self.assertEqual([(b['startFrame'], b['durationFrames']) for b in d['board']], [(0, 71), (50, 70), (120, 60)])
            self.assertEqual([l['sourceStartFrame'] for l in d['selects']], [30, 20, 30])
            self.assertEqual((d['joins'][0]['type'], d['joins'][0]['overlapFrames']), (kind, 21))
            self.assertEqual((d['type'][0]['startFrame'], d['type'][0]['follow']['at']), (60, .3333))

    def test_spare_footage_is_checked(self):
        a, b, _ = self.c['shots']
        b.update({'in': .2, 'out': 2.2})
        with self.assertRaisesRegex(ValueError, 'shot 2.*before its in'): self.plan(type='dissolve')
        b.update({'in': 1, 'out': 3})
        a.update({'in': 3.8, 'out': 5.8})
        with self.assertRaisesRegex(ValueError, 'shot 1.*after its out'): self.plan(type='dissolve')
        a.update({'in': 1, 'out': 3})
        few = dict(moments=[dict(m, neverAfter=3.1) for m in CARDS])
        with self.assertRaisesRegex(ValueError, 'usable clip'): story.plan(self.c, few, SIGNALS, 'song.mp3')
        a['moment'] = 'b'
        b.update({'in': 3, 'out': 5})
        with self.assertRaisesRegex(ValueError, 'same footage'): self.plan(type='dissolve')

    def test_what_cannot_work_is_refused(self):
        for effect, words in [(dict(type='dissolve', seconds=9), '0.2 to 3'), (dict(type='flash', seconds=1), 'seconds is only')]:
            with self.subTest(effect=effect), self.assertRaisesRegex(ValueError, words): self.plan(**effect)
        self.c['shots'][2]['effect'] = dict(type='dissolve', seconds=2.9, reason='x', fallback='cut')
        with self.assertRaisesRegex(ValueError, 'too short'): self.plan(type='wipe', seconds=2.9)
        self.c['shots'][2].pop('effect')
        self.c['shots'][0].update(speed=[[1, 1], [3, 2]], speedWhy='x', speedSound='silent')
        with self.assertRaisesRegex(ValueError, 'changes speed'): self.plan(type='dissolve')

    def test_fades(self):
        self.c.update(fromBlack=.5, toBlack=1)
        p = self.plan(type='fade', seconds=.8)
        self.assertEqual((p['project']['fadeIn'], p['project']['fadeOut'], p['project']['durationFrames']), (15, 30, 180))
        self.assertEqual({k: p['decisions']['joins'][0].get(k) for k in ('type', 'before', 'after', 'seconds')}, dict(type='fade', before=12, after=12, seconds=None))
        self.c['toBlack'] = 2.5
        with self.assertRaisesRegex(ValueError, 'longer than its shot'): self.plan()

    def test_sounds_cross_under_a_dissolve(self):
        for s in self.c['shots']: s['sound'] = .5
        self.c['shots'][1]['effect'] = dict(type='dissolve', seconds=.8, reason='x', fallback='cut')
        loud = dict(clips=[dict(c, sound=dict(x=1)) for c in SIGNALS['clips']])
        m = story.plan(self.c, MOMENTS, loud, 'song.mp3')['decisions']['mix'][1:]
        self.assertEqual((m[0]['exit']['durationFrames'], m[1]['entrance']['durationFrames'], m[1]['exit']['durationFrames']), (24, 24, 4))
        self.assertEqual(m[0]['startFrame']+m[0]['durationFrames']-m[1]['startFrame'], 24)

    def test_turning_and_light(self):
        s = self.c['shots'][1]
        s['move'] = [[0, dict(rotate=8, scale=1.05)], [1, dict(rotate=0, scale=1.05)]]
        with self.assertRaisesRegex(ValueError, 'empty edge'): self.plan()
        s['move'] = [[0, dict(rotate=8, scale=1.4)], [1, dict(rotate=0, scale=1.1)]]
        self.assertEqual(self.plan(type='dissolve', seconds=.8)['decisions']['selects'][1]['keyframes']['rotate'][0], dict(frame=12, value=8))
        s.update(move=[[0, dict(brightness=1)], [1, dict(brightness=.4)]], closer=1.2, focus=[[1, .5]])
        k = self.plan()['decisions']['selects'][1]['keyframes']
        self.assertTrue({'scale', 'x', 'brightness'} <= set(k))
        s['move'] = [[0, dict(brightness=3)]]
        with self.assertRaisesRegex(ValueError, 'brightness must be'): self.plan()


class Questions(unittest.TestCase):
    """Better pipeline, Phase 2: what the viewer waits for."""
    def setUp(self):
        self.scenes = [dict(id=f's{i+1}', startFrame=i*60, durationFrames=60) for i in range(5)]      # five shots of two seconds
        self.map = dict(questions=[dict(ask='Is anyone here?', sceneId='s1', at=1, by='an empty road', paid=dict(sceneId='s5', at=.5, by='he laughs'))], turn=dict(expected='empty', shown='a man'))

    def asks(self, **k): return ' | '.join(story.asks(self.map, self.scenes, 10, **k))

    def test_a_calm_film_with_one_soft_question_is_left_alone(self):
        self.assertEqual(self.asks(), '')
        self.map.pop('turn')
        self.assertIn('No turn', self.asks())
        self.map['quiet'] = 'A calm memory'
        self.assertEqual(self.asks(), '')

    def test_a_planted_question_that_is_never_paid(self):
        self.map['questions'][0].pop('paid')
        self.assertIn('never answered', self.asks())
        self.map['questions'][0]['paid'] = dict(sceneId='gone', at=0, by='x')       # its shot was cut out by a later change
        self.assertIn('never answered', self.asks())

    def test_weak_opening_and_empty_middle(self):
        q = self.map['questions'][0]
        q.update(sceneId='s2', at=.5)
        self.assertIn('first 2 seconds open no question', self.asks())
        q.update(sceneId='s1', at=0, paid=dict(sceneId='s2', at=0, by='x'))
        self.assertIn('4.0 to 10.0 s: no question is open', self.asks())
        self.map['questions'].append(dict(ask='And him?', sceneId='s2', at=1, by='x', big=True, paid=dict(sceneId='s5', at=0, by='x')))
        self.assertEqual(self.asks(), '')

    def test_biggest_last_sources_and_habits(self):
        self.map['questions'].append(dict(ask='Is it far?', sceneId='s1', at=0, paid=dict(sceneId='s2', at=0, by='x')))
        self.assertIn('not one biggest', self.asks())
        self.assertIn('only in our notes', self.asks())
        self.map['questions'][1].update(big=True, by='x')
        self.assertIn('Should it not be the last', self.asks())
        self.map['stakes'] = dict(what='the last day')
        self.assertIn('no source', self.asks())
        self.map['stakes']['said'] = 'our last day'
        self.assertIn('did not say', self.asks(said=['a film']))
        self.assertNotIn('did not say', self.asks(said=['it was our last day together']))
        self.assertIn('habit', self.asks(before=['Is he back?', 'Is it on?']))
        self.assertNotIn('habit', self.asks(before=['Is he back?', 'Who came?']))

    def test_in_stories(self):
        data = dict(concepts=[concept('one', 'abc', ''), concept('two', 'def', '')], choice=dict(ranking=['two'], reason='x'))
        run = lambda holds=True: ' | '.join(story.check(data, MOMENTS, SIGNALS, SONG, holds=holds))
        self.assertIn('one: missing questions', run())
        self.assertIn('one: missing question', run(False))
        for c, ask in zip(data['concepts'], ('Who left?', 'Who stayed?')): c['questions'] = [dict(ask=ask, shot=1, at=.5, by='x', paid=dict(shot=3, at=1, by='x'))]
        self.assertEqual(run(), '')
        plan = story.plan(data['concepts'][0], MOMENTS, SIGNALS, 'song.mp3')
        rows = story.timed(story.mapped(plan), plan['decisions']['board'])
        self.assertEqual([(r['opens'], r['paid'], r['big']) for r in rows], [(.5, 5, True)])
        self.assertIn('Who left?', storyboard.waits(plan, dict(plan, scenes=plan['decisions']['board'])))
        self.assertEqual(storyboard.waits(dict(decisions=dict(treatment=[])), dict(plan)), '')
        data['concepts'][1]['questions'][0]['ask'] = 'Who left?'
        self.assertIn('same question', run())
        data['concepts'][1]['questions'][0].update(shot=9)
        self.assertIn('name a shot', run())


if __name__ == '__main__':
    unittest.main()
