"""Anti-slop phase A1: the measurements must be right, and what a film does not have must never count against it."""
import unittest
import slop


def film(shots=6, seconds=None, id='x', **tracks):
    seconds, scenes, at = seconds or [1, 2.5, 1.2, 3, .8, 2][:shots]+[2]*(shots-6), [], 0
    for i, s in enumerate(seconds):
        scenes.append(dict(id=f's{i}', startFrame=at, durationFrames=round(s*30)))
        at += round(s*30)
    return dict(project=dict(id=id, width=1080, height=1920, fps=30, durationFrames=at), scenes=scenes, tracks=[dict(kind=k, layers=v) for k, v in tracks.items()])


def word(t, i=0, scene=0, **k): return dict(dict(id=f't{i}', sceneId=f's{scene}', text=t, startFrame=0, durationFrames=60, font='heavy', color='#aa3311', x=40, y=100), **k)
def shot(t, i, *keys): return dict(id=f'v{i}', sceneId=f's{i}', file='a.mp4', startFrame=t['scenes'][i]['startFrame'], durationFrames=t['scenes'][i]['durationFrames'], keyframes=dict(scale=[dict(frame=f, value=v) for f, v in keys]))
def fired(t, *a): return {x['rule'] for x in slop.judge(t, *a)}


class Slop(unittest.TestCase):
    def test_a_quiet_film_is_never_slop(self):
        self.assertEqual(slop.judge(film(4)), [])
        self.assertEqual(slop.judge(film(4), earlier=[('other', slop.surface(film(4)))]), [])       # two films with straight cuts and no words are not alike

    def test_every_rule_is_complete(self):
        rs = slop.rules()
        self.assertEqual(len({r['id'] for r in rs}), len(rs))
        for r in rs:
            self.assertIn(r['strength'], ('refuse', 'ask', 'look')); self.assertIn(r['by'], ('program', 'card', 'reviewer'))
            self.assertTrue(r['ways'] and r['question'], r['id'])
            if r['strength'] != 'look' and r['by'] != 'reviewer': self.assertGreaterEqual(len(r['ways']), 2, r['id'])     # one way out only makes the next template

    def test_one_join_everywhere(self):
        t = film()
        for s in t['scenes'][1:4]: s['transitionIn'] = dict(type='dissolve', overlapFrames=10)
        self.assertIn('M1', fired(t))
        del t['scenes'][3]['transitionIn']
        self.assertNotIn('M1', fired(t))

    def test_painted_joins_are_seen(self):
        t = film()
        brush = [dict(id=f'b{n}-{i}', sceneId=f's{n-1}', file=f'brush-{n}-{i}.webp', startFrame=t['scenes'][n]['startFrame']-20+i, durationFrames=20-i) for n in (1, 2, 3, 4) for i in range(8)]
        t['tracks'] = [dict(kind='image', layers=brush)]
        self.assertEqual(slop.joins(t), ['painted brush']*4+['cut'])
        self.assertEqual(fired(t), set())                          # made from the film's own pictures, so never refused as a ready-made join
        t['tracks'][0]['layers'].append(dict(brush[0], id='early', file='brush-1-x.webp', startFrame=0, sceneId='s2'))
        t['tracks'][0]['layers'][-1]['startFrame'] = t['scenes'][2]['startFrame']
        self.assertEqual(slop.joins(t)[2], 'cut')                  # there since the shot began, so it is the shot's, not the join's

    def test_nothing_made_for_the_film(self):
        self.assertIn('S4', fired(film()))
        for t in (film(id='talk'), film(text=[word('Asha')]), film(image=[dict(id=f'i{i}', sceneId=f's{i}', file='a.png', startFrame=0, durationFrames=9) for i in range(2)])): self.assertNotIn('S4', fired(t))

    def test_only_pans_and_zooms(self):
        t = film(text=[word('Asha')])
        t['tracks'].append(dict(kind='visual', layers=[shot(t, i, (0, 1), (20, 1+.05*i)) for i in range(1, 6)]))
        self.assertIn('M8', fired(t))
        t['tracks'].append(dict(kind='image', layers=[dict(id=f'i{i}', sceneId=f's{i}', file='a.png', startFrame=t['scenes'][i]['startFrame'], durationFrames=9) for i in range(2)]))
        self.assertNotIn('M8', fired(t))

    def test_the_same_treatment(self):
        t = film()
        pieces = lambda n: [dict(id=f'f{i}', sceneId=f's{i}', file=f'fig-{i}.png', startFrame=t['scenes'][i]['startFrame'], durationFrames=9) for i in range(n)]
        t['tracks'] = [dict(kind='image', layers=pieces(5))]
        got = next(x for x in slop.judge(t) if x['rule'] == 'M7')
        self.assertEqual(len(got['at']), 3)                        # new the first two times
        t['tracks'][0]['layers'] = pieces(4)
        self.assertNotIn('M7', fired(t))

    def test_words_before_they_are_said(self):
        t = film(id='talk', text=[word('I RECOMMEND', startFrame=30)])
        self.assertIn('T5', {x['rule'] for x in slop.judge(t, spoken=[('I', 1.6), ('recommend', 1.8)])})
        self.assertNotIn('T5', {x['rule'] for x in slop.judge(t, spoken=[('I', 1.05), ('recommend', 1.3)])})
        self.assertNotIn('T5', fired(t))                           # nothing measured, nothing said

    def test_patch_and_loud_recording(self):
        t = film(text=[word('Asha')], graphics=[dict(id='p', shape='paint', sceneId='s0', x=20, y=60, width=600, height=300, startFrame=0, durationFrames=60)])
        self.assertIn('L4', fired(t))
        t['tracks'][1]['layers'][0].update(width=1200, height=2040)
        self.assertNotIn('L4', fired(t))
        self.assertIn('R4', fired(film(audio=[dict(id='a', file='clip.mp4', volume=2, startFrame=0, durationFrames=60)])))

    def test_movement(self):
        t = film()
        t['tracks'] = [dict(kind='visual', layers=[shot(t, i, (0, 1), (20, 1.045)) for i in range(4)])]
        self.assertLessEqual({'M2', 'M3'}, fired(t))
        t['tracks'][0]['layers'] = [shot(t, i, (0, 1), (20, 1+.04*i)) for i in range(4)]
        self.assertFalse({'M2', 'M3'} & fired(t))

    def test_a_camera_journey_is_no_jolt(self):
        t = film()
        t['tracks'] = [dict(kind='visual', layers=[shot(t, 1, *((2*i, 1+.04*i) for i in range(12)))])]
        self.assertEqual(slop.jolts(t), [])
        t['tracks'][0]['layers'] = [shot(t, 1, (0, 1), (20, 1), (23, 1.1), (28, 1.02))]
        self.assertEqual(len(slop.jolts(t)), 1)                    # a blow and its rebound

    def test_words(self):
        ask = lambda *w: fired(film(text=[word(x, i) for i, x in enumerate(w)]))
        self.assertIn('W1', ask('somewhere between then & now'))
        self.assertIn('W2', ask("It's not a trip. It's a feeling"))
        self.assertIn('W3', ask('so soft', 'so bright', 'so long'))
        for line in ('By 3:01,', 'two chairs', 'we knew Asha'): self.assertNotIn('W3', ask('so soft', 'so bright', line))
        self.assertNotIn('W3', fired(film(text=[word(x) for x in ('oslo.', 'soft', 'long')]), {'oslo'}))
        spoken = film(id='talk', text=[word('moments that matter')])
        self.assertEqual(fired(spoken), set())                     # they said it, nobody wrote it

    def test_unchosen_lettering(self):
        self.assertIn('T1', fired(film(text=[word('Asha', font=None)])))
        self.assertIn('T1', fired(film(text=[word('hello', id='caption-1-1', font='sans', color='#ffffff', y=1330)])))
        self.assertNotIn('T1', fired(film(text=[word('Asha')])))

    def test_pale_serif(self):
        t = film(text=[word(str(i), i, font='serif', color=c, entrance=dict(preset='fade', durationFrames=9)) for i, c in enumerate(('#fff', '#ffffff', '#F4E9DA'))])
        self.assertIn('T2', fired(t))
        for l in t['tracks'][0]['layers']: l['color'] = '#7a2211'
        self.assertNotIn('T2', fired(t))

    def test_rhythm_and_sound(self):
        self.assertIn('R1', fired(film(seconds=[2]*6)))
        song = dict(id='song', sceneId='s0', file='song.mp3', startFrame=0, durationFrames=315, volume=1)
        self.assertIn('R2', fired(film(audio=[song])))
        self.assertNotIn('R2', fired(film(audio=[dict(song, keyframes=dict(volume=[dict(frame=0, value=1), dict(frame=90, value=.2)]))])))
        self.assertIn('R3', fired(film(audio=[dict(id=f'a{i}', file='swoosh.wav', startFrame=i, durationFrames=9) for i in range(5)])))

    def test_words_that_leave_at_once(self):
        t = film(text=[word('1', 0, 0, startFrame=20, durationFrames=10), word('2', 1, 1, startFrame=90, durationFrames=15)])
        self.assertIn('F1', fired(t))

    def test_like_a_recent_film(self):
        t = film(text=[word(str(i), i) for i in range(3)], graphics=[dict(id='p', shape='pen', startFrame=0, durationFrames=9)])
        mine = slop.surface(t)
        self.assertIn('X1', fired(t, frozenset(), [('before', mine)]))
        self.assertNotIn('X1', fired(t, frozenset(), [('before', dict(mine, device='painting'))]))
        self.assertNotIn('X1', fired(t, frozenset(), [(str(i), {}) for i in range(5)]+[('sixth', mine)]))
        self.assertIsNone(slop.surface(film(text=[word('one title')]))['lettering'])       # one title is no look

    def test_marks(self):
        report = [dict(id='a', name='A', seconds=10, found=[dict(rule='M1', says='', at=[[2, 3]])]), dict(id='b', name='B', seconds=10, found=[])]
        out = slop.compare(report, dict(films=dict(a=dict(film='generic', moments=[dict(at=2.2), dict(at=8)]), b=dict(film='mine'))))
        self.assertEqual((out['score']['met'], out['score']['of'], out['score']['refusedMine']), (1, 2, 0))
        self.assertEqual(out['score']['byChance'], .2)
        self.assertFalse(out['passes'])
        self.assertEqual(slop.compare(report, dict(films=dict(a=dict(film='mine'))))['wrong'], [dict(name='A', rule='M1')])
        # Meeting a moment by luck is not enough: the rule must name the fault.
        marks = dict(films=dict(a=dict(moments=[dict(at=2.2)]*5)))
        self.assertTrue(slop.compare(report, marks, [dict(id='a', at=2.2, rules=['M1'])])['passes'])
        self.assertFalse(slop.compare(report, marks, [dict(id='a', at=2.2, rules=['R3'])])['passes'])
        with self.assertRaisesRegex(ValueError, 'not in the report'): slop.compare(report, dict(films=dict(z={})))

    def test_the_page_shows_no_verdict(self):
        out = slop.page([dict(id='a', name='A <b>', film='../a.mp4', found=[dict(rule='M1', says='SECRET', at=[])]), dict(id='b', name='Unrendered', film=None, found=[])])
        self.assertIn('A &lt;b&gt;', out)
        for x in ('SECRET', 'M1', 'Unrendered'): self.assertNotIn(x, out)


if __name__ == '__main__':
    unittest.main()
