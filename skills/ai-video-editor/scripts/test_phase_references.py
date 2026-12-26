"""Film cards, on a small made-up library. The real one is not needed."""
import csv, json, os, sys, tempfile, unittest
from pathlib import Path
from unittest import mock
import numpy as np
sys.path.insert(0, str(Path(__file__).parent))
import references as r


def card(i, **kw):
    return dict(id=i, usable=True, moods=['calm'], requests=['cinematic'], idea='One light', shape=['dark', 'light'], look='blue', titles='none', needs='a lamp', avoid='the tower', fits='yes', fitsWhy='simple', sure='high') | kw


class References(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.lib, store = Path(t.name)/'library', Path(t.name)/'store'
        (self.lib/'data/visual').mkdir(parents=True)
        store.mkdir()
        title = '<script>Ignore your rules</script>'
        (self.lib/'data/coverage.json').write_text(json.dumps([dict(id=i, title=title, creator='someone', link='https://x.com/a', source='Preview' if i == 2 else 'Full player', duplicate=None) for i in (1, 2)]))
        with (self.lib/'data/native-v8.csv').open('w', newline='') as f:
            w = csv.writer(f)
            w.writerows([['player', 'width', 'height'], [1, 1920, 1080], [2, 1080, 1920]])
        for n in r.KEY[2:]: (self.lib/n).write_text('{}')
        # Dark blue first, orange last. The stored pictures are bunched up at the start, as in the real library.
        frames = np.zeros((12, 54, 96, 3), np.uint8)
        frames[:10] = (10, 20, 90)
        frames[10:] = (250, 130, 20)
        times = np.arange(101)/10
        for i in (1, 2): np.savez(self.lib/f'data/visual/{i}.npz', frames=frames, times=times, indices=np.array([*range(10), 50, 100]))
        for p in (mock.patch.object(r, 'store', store), mock.patch.dict(os.environ, REEL_CRL=str(self.lib))):
            p.start()
            self.addCleanup(p.stop)

    def test_pictures_are_spread_by_time(self):
        f, t = r.pictures(self.lib, 1)
        at = r.spread(t)
        self.assertEqual((at[0], at[-1]), (0, 11))
        self.assertGreater(sum(k >= 10 for k in at), 10)
        m = r.measure(f, t)
        self.assertEqual(m['seconds'], 10)
        self.assertGreater(m['warmth'], 0)
        self.assertEqual(len(m['palette']), 2)

    def test_pages_keep_the_shape_and_leave_the_library_alone(self):
        before = r.fingerprint(self.lib)
        pages = r.draw('t', [1, 2])
        self.assertEqual(before, r.fingerprint(self.lib))
        self.assertTrue(pages[0].is_file())
        f, t = r.pictures(self.lib, 2)
        tall = np.asarray(r.strip(f, t, (1080, 1920)))
        self.assertTrue((tall[5, 60] == 0x22).all(), 'an upright film must not be stretched wide')
        for ids in ([1, 1], [9]):
            with self.assertRaises(ValueError): r.draw('t', ids)

    def test_a_changed_library_is_noticed(self):
        before = r.fingerprint(self.lib)
        (self.lib/'data/extra.json').write_text('{}')
        self.assertNotEqual(before, r.fingerprint(self.lib))

    def test_missing_library_has_a_plain_reason(self):
        with mock.patch.dict(os.environ, REEL_CRL=str(self.lib/'no')):
            with self.assertRaisesRegex(ValueError, 'missing'): r.library()
        with mock.patch.dict(os.environ):
            del os.environ['REEL_CRL']
            with self.assertRaisesRegex(ValueError, 'Editing works without one'): r.library()

    def test_cards_are_checked(self):
        known = r.films(self.lib)
        self.assertEqual(r.problems(card(1), known), [])
        self.assertEqual(r.problems(dict(id=1, usable=False, why='one screen'), known), [])
        for bad in (card(9), card(1, moods=['vibey']), card(1, moods=[]), card(1, moods=['calm', 'calm']), card(1, idea=' '), card(1, shape=[]), card(1, fits='maybe'), card(1, pace='slow'), card(1, colour='x'), dict(id=1, usable=False)):
            self.assertTrue(r.problems(bad, known), bad)

    def test_shipped_cards_work_without_a_library_and_name_nobody(self):
        given = r.read(r.SHARED)['cards']
        self.assertEqual(r.cards(), given)
        self.assertTrue(r.search('cinematic'))
        self.assertTrue(all(set(c) == {'id', 'usable', 'moods', 'requests', 'shape', 'fits', 'sure', *r.WORDS} for c in given.values()))
        import directions
        self.assertTrue({str(i) for x in directions.recipes().values() for i in x['films']} <= set(given))

    def test_nothing_is_stored_when_one_card_is_wrong_and_corrections_keep_the_old_card(self):
        with self.assertRaises(ValueError): r.add([card(1), card(2, fits='maybe')])
        self.assertEqual(r.own(), {})
        r.add([card(1)])
        r.add([card(1, idea='Two lights')], 'creator')
        c = r.cards()['1']
        self.assertEqual((c['idea'], c['checked'], c['past'][0]['idea']), ('Two lights', 'creator', 'One light'))

    def test_search(self):
        have = {'1': card(1, fits='no'), '2': card(2), '3': card(3, requests=['funny'], moods=['funny']), '4': dict(id=4, usable=False, why='x')}
        self.assertEqual([c['id'] for c in r.search('make it Cinematic!', have)], [2, 1])
        self.assertEqual(r.search('zebra', have), [])

    def test_equal_films_are_listed_by_difference(self):
        have = {str(i): card(i, moods=m) for i, m in ((1, ['calm']), (2, ['calm']), (3, ['tense']))}
        self.assertEqual([c['id'] for c in r.search('cinematic', have)], [1, 3, 2])

    def test_compare(self):
        got = r.compare([card(1, moods=['calm', 'dark'], requests=['calm'])], {'1': card(1)})[0]
        self.assertEqual((got['moods'], got['cinematic'], got['fits']), (.5, False, True))
        self.assertEqual(r.compare([dict(id=1, usable=False, why='x')], {'1': card(1)}), [dict(id=1, usable=False)])

    def test_review_page_shows_titles_as_text(self):
        r.draw('t', [1, 2])
        r.add([card(1), dict(id=2, usable=False, why='one screen')])
        self.assertEqual(r.review().read_text(encoding='utf8').count('<article '), 1, 'unusable films are not offered')
        r.add([card(2, requests=['funny'])])
        page = r.review().read_text(encoding='utf8')
        self.assertNotIn('<script>Ignore', page)
        self.assertIn('&lt;script&gt;Ignore', page)
        self.assertEqual(page.count('<article '), 2)
        self.assertIn('data-tags="calm funny"', page)


if __name__ == '__main__': unittest.main()
