"""Directions: recipes name only real operations, claims are measured, and the person chooses before a story is planned."""
import copy, json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
import directions, edit, story, storyboard

SHOTS = dict(night='#101014', lamp='#101014', room='#c8c8c8', red='#d01010', wall='#a0a0a0')


def set_of(n=3):
    """Three directions for the generated clips, each different on purpose."""
    def b(m, slot=None, **k): return dict(dict(moment=m, at=1, beat='b', see='s'), **(dict(slot=slot) if slot else {}), **k)
    d = lambda recipe, board, **k: dict(recipe=recipe, title=recipe, idea='i', why='w', onlyHere=recipe+' here', board=board, **k)
    return dict(directions=[
        d('one-warm-light', [b('lamp', 'light'), b('night', 'traveller'), b('room', 'arrival')]),
        d('three-lines', [b('red', 'answer'), b('room', 'answer'), b('wall', 'answer')], surprise=True),
        d('who-looks', [b('wall', 'look'), b('red', 'look'), b('night', 'look'), b('red', 'answer', at=1.5)])][:n])


class Directions(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=edit.home/'workspace')
        self.addCleanup(tmp.cleanup)
        self.job = Path(tmp.name)/'job'/'v001'
        (self.job/'understanding').mkdir(parents=True)
        (self.job/'assets').mkdir()
        self.m = dict(moments=[dict(id=k, file=k+'.mp4', start=0, end=2, peak=1, what=k) for k in SHOTS])
        self.s = dict(clips=[dict(file=k+'.mp4', seconds=3, curve=dict(everySeconds=1, camera=[0]*4, subject=[0]*4)) for k in SHOTS])

        def picture(layer, assets, project, frame, wide=270):
            k = Path(layer['file']).stem
            im = Image.new('RGB', (wide, wide*16//9), SHOTS[k])
            if k == 'lamp': im.paste('#fff0c0', (0, 0, wide//3, wide//3))
            return im
        for target, name, value in ((directions, 'folder', lambda job: (self.m, self.s)), (storyboard, 'picture', picture), (directions, 'draw', lambda *a: 'data:,'), (directions, 'sources', lambda ids: [])):
            p = patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)

    def put(self, data):
        edit.save(self.job/'understanding/directions.json', data)

    def bad(self, change=lambda d: None, n=3):
        data = set_of(n)
        change(data)
        return ' '.join(directions.check(data, self.job, self.m, self.s)[0])

    def test_recipes_are_real(self):
        book = directions.recipes()
        self.assertTrue(25 <= len(book) <= 40)
        for r in book.values():
            with self.subTest(r['id']):
                self.assertGreaterEqual(len(set(r['films'])), 2)
                self.assertTrue(set(r['joins']['use']) <= directions.JOINS and r['words']['style'] in directions.WORDS and r['cannot'] and r['needs'])
                self.assertTrue(story.graded(r['colour']['grade']))
                self.assertTrue(set(r['pace']['dials']) <= story.DIALS and all(0 <= v <= 10 for v in r['pace']['dials'].values()))
                self.assertTrue({n['test'] for n in r['needs'] if 'test' in n} <= directions.TESTS)
                self.assertTrue(set(r.get('gap', [])) <= {n['slot'] for n in r['needs']})
                self.assertTrue(all(0 < r['joins'].get(k, 1) <= 3 for k in ('fromBlack', 'toBlack')))

    def test_good_set(self):
        self.assertEqual(self.bad(), '')

    def test_claims_are_measured(self):
        self.assertIn('is not glow', self.bad(lambda d: d['directions'][0]['board'][0].update(moment='room')))
        self.assertIn('is not dark', self.bad(lambda d: d['directions'][0]['board'][1].update(moment='wall')))
        self.assertIn('no picture at 9', self.bad(lambda d: d['directions'][0]['board'][1].update(at=9)))
        self.assertIn('no moment called', self.bad(lambda d: d['directions'][0]['board'][1].update(moment='beach')))
        self.assertIn('needs 3 of', self.bad(lambda d: d['directions'][1]['board'][2].pop('slot')))
        self.assertIn('missing onlyHere', self.bad(lambda d: d['directions'][1].pop('onlyHere')))

    def test_looking_rules_out(self):
        put = lambda d: edit.save(self.job/'understanding/looked.json', d)
        edit.save(self.job/'brief.json', dict(request='cinematic'))
        ids = lambda: [x['recipe']['id'] for x in directions.match(self.job)[0]]
        self.assertIn('who-looks', ids())
        put({'who-looks': dict(look=['wall', 'red'], answer=[]), 'three-lines': dict(answer=['red'])})
        self.assertNotIn('who-looks', ids())
        self.assertEqual(ids()[0], 'three-lines')
        self.assertIn('no picture shows', self.bad())
        for wrong, why in (({'nope': {}}, 'unknown recipe'), ({'who-looks': dict(look=['wall'])}, 'must answer'), ({'three-lines': dict(answer=['beach'])}, 'not on a card')):
            put(wrong)
            with self.assertRaisesRegex(ValueError, why): directions.match(self.job)

    def test_loose_recipes_come_last_and_say_so(self):
        edit.save(self.job/'brief.json', dict(request='cinematic'))
        edit.save(self.job/'understanding/looked.json', {'three-lines': dict(answer=['red', 'room', 'wall']), 'one-warm-light': dict(light=['lamp'], traveller=['night'], arrival=['room'])})
        rows = directions.match(self.job)[0]
        self.assertEqual((rows[0]['recipe']['id'], rows[0]['loose']), ('one-warm-light', False))
        self.assertEqual((rows[-1]['recipe']['id'], rows[-1]['loose']), ('three-lines', True))
        self.assertIn('fits most of these pictures', self.bad())
        self.assertEqual(self.bad(lambda d: d['directions'][1].update(fromClips='From your clips. The recipe lends its lines')), '')

    def test_setting_a_recipe_aside_is_said(self):
        new = dict(colour=dict(grade=dict(contrast=1.1, saturate=1.0, brightness=1.0)), pace=dict(dials=dict(pacing=8)), joins=dict(use=['cut']))
        self.assertEqual(directions.replaced(dict(recipe='three-lines', change=new), directions.recipes()), ['colour', 'pace', 'joins'])
        self.assertIn('sets aside the colour, pace, joins', self.bad(lambda d: d['directions'][1].update(change=new)))
        two = {k: new[k] for k in ('colour', 'joins')}
        self.assertNotIn('sets aside', self.bad(lambda d: d['directions'][1].update(change=two)))
        d = dict(set_of()['directions'][1], change=new, fromClips='From your clips')
        self.assertEqual(directions.describe(d, 2, directions.recipes())['fromClips'], 'From your clips')

    def test_drawn_too_close(self):
        self.s['clips'][0]['size'] = [1080, 1920]
        self.assertEqual(self.bad(lambda d: d['directions'][0]['board'][1].update(closer=2)), '')
        self.assertIn('too close', self.bad(lambda d: d['directions'][0]['board'][1].update(closer=2.5)))
        self.assertIn('too close', self.bad(lambda d: d['directions'][0]['board'][2].update(closer=2)))

    def test_really_different(self):
        self.assertIn('exactly one', self.bad(lambda d: d['directions'][1].pop('surprise')))
        self.assertIn('fewer', self.bad(n=2))
        self.assertEqual(self.bad(lambda d: d.update(fewer='Only two fit'), n=2), '')

        def same(d):
            d['directions'][2] = dict(copy.deepcopy(d['directions'][1]), surprise=False)
        out = self.bad(same)
        for part in ('are both about words', 'same films', 'They need three', 'same reason'): self.assertIn(part, out)

    def test_only_real_operations(self):
        self.assertIn('no such join', self.bad(lambda d: d['directions'][0].update(change=dict(joins=dict(use=['explode'])))))
        self.assertIn('outside what', self.bad(lambda d: d['directions'][0].update(change=dict(colour=dict(grade=dict(contrast=4))))))

    def test_choice_and_refusal(self):
        self.put(set_of())
        with self.assertRaisesRegex(ValueError, 'not been shown'): directions.choose(self.job, 1, 'the first')
        first = directions.offer(self.job)
        self.assertEqual(directions.offer(self.job), first)
        self.assertEqual(directions.waiting(self.job, False), 'answer')
        with self.assertRaisesRegex(ValueError, 'own words'): directions.choose(self.job, 1, ' ')
        directions.choose(self.job, 2, 'Two, but darker')
        d = directions.read(self.job/'direction.json')
        self.assertEqual((d['chosen']['recipe'], d['words'], len(d['offered'])), ('three-lines', 'Two, but darker', 3))
        self.assertIsNone(directions.waiting(self.job, True))
        plan = dict(decisions=dict(treatment=[]))
        with self.assertRaisesRegex(ValueError, 'does not follow'): directions.follows(self.job, plan)
        plan['decisions']['treatment'].append(dict(direction=dict(recipe='three-lines')))
        directions.follows(self.job, plan)
        directions.none(self.job, 'All too gloomy')
        self.assertEqual(directions.waiting(self.job, False), 'offer')
        self.assertIn('already turned down', self.bad())
        edit.save(self.job/'approvals.json', dict(storyboard={}))
        with self.assertRaisesRegex(ValueError, 'already approved'): directions.skip(self.job, 'x')

    def test_recent_recipes_move_down(self):
        edit.save(self.job/'brief.json', dict(request='make a cinematic video'))
        before = [x['recipe']['id'] for x in directions.match(self.job)[0]]
        with patch.object(directions, 'recent', lambda: [before[0]]):
            after = [x['recipe']['id'] for x in directions.match(self.job)[0]]
        self.assertGreater(after.index(before[0]), 0)

    def test_page_text_is_data(self):
        data = set_of()
        data['directions'][0]['title'] = '<script>x</script>'
        self.put(data)
        text = (self.job/directions.offer(self.job)['file']).read_text(encoding='utf8')
        self.assertNotIn('<script>x', text)
        self.assertEqual(text.count('type=\'radio\''), 3)

    def test_vague(self):
        for q in ('make a cinematic video', 'I have to make a cinematic video', 'something aesthetic please'): self.assertTrue(directions.vague(q), q)
        for q in ('A quiet film about getting ready that ends on the laugh with friends', 'Make the plan feel real, keep the handwriting clear'): self.assertFalse(directions.vague(q), q)

    def test_controller_waits(self):
        edit.save(self.job/'media.json', [])

        def go(wanted):
            edit.save(self.job/'brief.json', dict(mode='guided', review=True, planOnly=False, references=[], preferences={}, **(dict(directions=wanted) if wanted is not None else {})))
            state = dict(briefHash=edit.digest(self.job/'brief.json'), manifest=edit.digest(self.job/'media.json'), attempts=0, failures=[])
            edit.advance(self.job, state)
            return state['status']
        with patch.object(edit, 'check', lambda: {}), patch.object(edit, 'stage', lambda *a: {}), patch.object(edit, 'study', lambda *a: None):
            self.assertEqual(go(None), 'needs_decisions')          # an older job
            edit.save(self.job/'plan.json', {})
            with self.assertRaisesRegex(ValueError, 'holds no idea'): go(True)
            directions.skip(self.job, 'They told the story in chat')
            with self.assertRaises(KeyError): go(True)              # past the question, into the empty plan
            (self.job/'direction.json').unlink()
            self.put(set_of())
            self.assertEqual(go(True), 'needs_direction')
            self.assertTrue((self.job/'directions-1.html').exists())


if __name__ == '__main__':
    unittest.main()
