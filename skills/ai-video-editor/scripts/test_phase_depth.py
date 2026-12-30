"""Depth captions: a word behind the head that can be read, small words clear of it, each on its moment. Nobody real is used."""
import re, tempfile, unittest
from pathlib import Path
import numpy as np
import depth, edit, overlays, speech, storyboard

LINE = dict(id='l1', file='a.mp4', start=0, end=4, text='NPTEL course was good for me', sure=.9, show='*NPTEL* | course was _good_ | for me')


def body(top=640, wall=(222, 214, 203), cloth=(200, 170, 80), hand=False, slope=0):
    """A head and shoulders in front of a wall, half the size of the film."""
    y, x = np.mgrid[0:960, 0:540]
    mask = ((x-270)/150)**2+((y-top/2-190)/190)**2 < 1
    mask |= y > top/2+420+slope*np.maximum(0, abs(x-270)-150)
    if hand: mask |= (x > 470) & (x < 510) & (y > 100)
    rgb = np.empty((960, 540, 3), np.uint8)
    rgb[:] = wall
    rgb[mask] = cloth
    return rgb, mask


class Depth(unittest.TestCase):
    def made(self, line=None, view=None, style=None, frames=120, starts=None):
        l = dict(LINE, **(line or {}))
        words = re.sub(r'[*_/|]', ' ', l['show']).split()
        at = starts or [.2+.5*i for i in range(len(words))]
        self.selects = [dict(id='v', file='a.mp4', keyframes={})]
        text, mix, self.drawn = depth.make(dict(place='depth', **(style or {})), [dict(file='a.mp4', first=0, last=frames, lines=[l])], [dict(id='s1', startFrame=0, durationFrames=frames)], Path('.'), {'a.mp4': [(0, 4)]}, self.selects,
                          lambda _: at, look=lambda n, f: view or body())
        return text, mix

    def test_layers_and_moments(self):
        text, mix = self.made()
        big, *small = text
        self.assertEqual((big['text'], big['behind'], big['font'], big['startFrame']), ('NPTEL', True, 'heavy', 6))
        self.assertEqual([w['text'] for w in small], ['course', 'was', 'good', 'for', 'me'])
        self.assertTrue(all('behind' not in w for w in small))
        self.assertEqual([w['startFrame'] for w in small], [20, 35, 50, 65, 80])       # a frame before each word is said
        self.assertEqual({w['startFrame']+w['durationFrames'] for w in small[:3]}, {66})        # a phrase leaves together, for the next
        self.assertEqual((small[2]['font'], small[2]['color'] != small[0]['color']), (small[0]['font'], True))
        self.assertTrue(all(0 < m['volume'] < .3 for m in mix))
        self.assertGreater(self.selects[0]['keyframes']['scale'][-1]['value'], 1)

    def test_the_word_can_be_read_and_nothing_touches(self):
        for top in (560, 640, 800):
            for word in ('*NPTEL*', '*KNOWLEDGE*', '*I recommend*'):
                view = body(top)
                text, _ = self.made(dict(show=word+' | course was _good_ | for me'), view)
                big = next(l for l in text if l.get('behind'))
                foot, cap = depth.lines('heavy', big['fontSize'])
                self.assertGreaterEqual(big['x'], 0)
                self.assertLessEqual(big['x']+overlays.room(big, big['fontSize'])[0], 1080)
                self.assertLess(big['y']+cap, top)                                      # it stands out above the head
                self.assertGreater(big['y']+foot, top)                                  # and goes behind it
                seen = depth.ink(big['text'], 'heavy', big['fontSize'], big['x'], big['y']+foot, view[1].shape)
                self.assertLess((seen & view[1]).sum()/seen.sum(), .33)
                for w in text:
                    if w is big: continue
                    self.assertLess(w['y']+depth.lines(w['font'], w['fontSize'])[0], big['y']+cap)
                    self.assertGreater(w['y'], 150)

    def test_a_raised_hand_is_not_the_head(self):
        self.assertAlmostEqual(depth.head(body(hand=True)[1])[0], depth.head(body()[1])[0], delta=30)

    def test_colours_read_on_any_wall(self):
        for wall in ((225, 215, 200), (30, 24, 20), (120, 90, 60), (128, 128, 128), (20, 60, 120)):
            for cloth in ((200, 170, 80), (30, 30, 30), (180, 30, 40)):
                ink, accent = depth.colours(*body(wall=wall, cloth=cloth))
                rgb = lambda c: [int(c[i:i+2], 16) for i in (1, 3, 5)]
                self.assertGreater(depth.contrast(rgb(ink), wall), 4, (wall, ink))
                self.assertGreater(depth.contrast(rgb(accent), wall), 2.9, (wall, accent))

    def test_refusals(self):
        for words, line, more in (('alone between', dict(show='the *NPTEL* course | was good'), {}), ('one word, or two', dict(show='*NPTEL course was* | good'), {}), ('mark the word', dict(show='NPTEL course | was good'), {}),
                                  ('calligraphy style', dict(show='*NPTEL* | ~course~ was'), {}), ('write show', dict(show=''), dict(starts=[0])), ('does not fit behind', None, dict(view=body(240))), ('no person', None, dict(view=(body()[0], np.zeros((960, 540), bool)))),
                                  ('does not understand', None, dict(style=dict(size=3))), ('neighbouring', dict(show='*NPTEL* | *course* | was good'), dict(starts=[.2, .4, .9, 1.2]))):
            with self.assertRaisesRegex(ValueError, words): self.made(line, **more)

    def test_words_travel_around_the_head(self):
        for start in ('left', 'right'):
            view = body(700)
            text, _ = self.around(start, view)
            self.assertEqual(''.join(l['text'] for l in text), 'JaiHind')
            j, d = text[0]['keyframes'], text[-1]['keyframes']
            side = 1 if start == 'left' else -1
            self.assertLess(side*j['x'][0]['value'], side*j['x'][-1]['value'])             # across the picture
            self.assertGreater(min(j['y'][0]['value'], j['y'][-1]['value']), 1500)         # from behind one shoulder to behind the other
            top = min(range(60), key=lambda t: abs(j['rotate'][t]['value']+d['rotate'][t]['value']))
            self.assertLess(j['x'][top]['value'], d['x'][top]['value'])                    # reads from left to right at the top
            self.assertLess(j['y'][top]['value'], 700)
            for l in text:                                                                 # no letter touches the head on its way over it
                for t in range(60):
                    x, y = l['keyframes']['x'][t]['value']+20, l['keyframes']['y'][t]['value']+.55*l['fontSize']
                    if y < 900 and 0 <= x < 1080: self.assertFalse(view[1][int(y/2), int(x/2)], (l['text'], t))
            self.assertEqual((self.drawn[0]['shape'], self.drawn[0]['behind']), ('pen', True))
        with self.assertRaisesRegex(ValueError, 'too short'): self.around('left', view, 30)

    def test_the_letters_are_gone_before_the_end(self):
        for start in ('left', 'right'):
            for slope in (0, .6):
                view = body(700, slope=slope)
                text, _ = self.around(start, view)
                for t in (0, 57, 58, 59):
                    for l in text:
                        k, size, box = l['keyframes'], l['fontSize'], depth.font('italic', l['fontSize']).getlength(l['text'])
                        cx, cy = k['x'][t]['value']+box/2, k['y'][t]['value']+.55*size
                        reach = .75*size/2+10
                        for x in np.linspace(max(0, cx-reach), min(1079, cx+reach), 9):
                            y = min(1919, cy-box/2)
                            self.assertTrue(cy-box/2 >= 1920 or view[1][int(y/2), int(x/2)], (start, slope, t, l['text']))

    def test_a_double_bar_clears_the_screen(self):
        def leaves(show):
            text, _ = self.made(dict(show=show), starts=[.2, .7, 1.2, 1.7, 2.2])
            return {l['text']: l['startFrame']+l['durationFrames'] for l in text}
        self.assertGreater(leaves('I learned | *NPTEL* | is good')['NPTEL'], 80)
        self.assertGreater(leaves('I learned | *NPTEL* | is good')['learned'], 45)
        gone = leaves('I learned || *NPTEL* || is good')
        self.assertEqual((gone['learned'], gone['NPTEL']), (36+depth.OUT, 51))      # small words go as the big one rises, a big one before the next words

    def around(self, start, view, frames=60):
        l = dict(LINE, text='Jai Hind', show='@Jai Hind@ ')
        text, mix, self.drawn = depth.make(dict(place='depth', start=start), [dict(file='a.mp4', first=0, last=frames, lines=[l]), dict(file='a.mp4', first=0, last=60, lines=[dict(LINE, show='*NPTEL*')])],
                                           [dict(id='s1', startFrame=0, durationFrames=frames), dict(id='s2', startFrame=frames, durationFrames=60)], Path('.'), {'a.mp4': [(.5, 1.4)]}, [dict(id='v'), dict(id='w')],
                                           lambda l: [.8, 1.1] if 'Jai' in l['show'] else [.2], look=lambda n, f: view)
        return [t for t in text if t['id'].startswith('round')], mix

    def test_moves_settle(self):
        for kind in ('rise', 'flick'):
            a = dict(preset=kind, durationFrames=8)
            self.assertNotEqual(storyboard.arrive(a, 1, 40)[1:4], (0, 0, 1))
            for x, y in zip(storyboard.arrive(a, 8, 40), (1, 0, 0, 1, 1)): self.assertAlmostEqual(x, y)
        self.assertGreater(storyboard.arrive(dict(preset='flick', durationFrames=4), 1, 40)[1], 0)
        self.assertLess(storyboard.arrive(dict(preset='flick', durationFrames=4), 38, 40, True)[1], 0)

    def test_talking_clips_are_named(self):
        word = lambda i: dict(text='word', start=i*.5, end=i*.5+.35, sure=.9)
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/'speech.json'
            self.assertEqual(speech.talking(p), [])
            edit.save(p, dict(clips={'talk.mp4': dict(words=[word(i) for i in range(12)]), 'sea.mp4': dict(words=[]), 'shout.mp4': dict(words=[word(0), word(40)])}))
            self.assertEqual(speech.talking(p), ['talk.mp4'])


if __name__ == '__main__':
    unittest.main()
