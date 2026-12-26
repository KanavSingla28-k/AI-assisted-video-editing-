"""Upgrade Phase 5: the independent story review must be complete, about this film, and answered."""
import copy, unittest
import critique

GOOD = dict(preview='h', asked=list(critique.ASKS), oneLine='x', judged={k: dict(verdict='works', saw='x', at=[1]) for k in critique.ASKS}, best='x',
            points=[dict(time=1, severity='serious', what='w', why='y', suggestion='s'), dict(time=2, severity='minor', what='w', why='y', suggestion='s')])


class Critique(unittest.TestCase):
    def test_a_reviewer_may_send_the_whole_form_back(self):
        inner = dict(oneLine='x')
        self.assertEqual(critique.unwrap(inner, 'abc'), inner)
        self.assertEqual(critique.unwrap(dict(preview='abc', questions={}, reply=inner), 'abc'), inner)
        with self.assertRaisesRegex(ValueError, 'different preview'): critique.unwrap(dict(preview='old', reply=inner), 'abc')

    def test_complete(self):
        self.assertEqual(critique.problems(GOOD, 'h'), [])

    def test_refusals(self):
        def wrong(f):
            r = copy.deepcopy(GOOD)
            f(r)
            return ' '.join(critique.problems(r, 'h'))
        self.assertIn('missing', critique.problems(None, 'h')[0])
        self.assertIn('different preview', critique.problems(GOOD, 'other')[0])
        self.assertIn('Not judged: hook', wrong(lambda r: r['judged'].pop('hook')))
        self.assertIn('Not judged: story', wrong(lambda r: r['judged']['story'].update(verdict='good')))
        self.assertIn('Not judged: own', wrong(lambda r: r['judged'].pop('own')))
        self.assertNotIn('own', wrong(lambda r: (r.pop('asked'), r['judged'].pop('own'))))   # an older review
        self.assertIn('Point 1 needs', wrong(lambda r: r['points'][0].update(why='')))
        self.assertIn('no serious point', wrong(lambda r: (r['judged']['story'].update(verdict='fails'), r['points'].pop(0))))

    def test_serious_points_need_an_answer(self):
        r = copy.deepcopy(GOOD)
        self.assertEqual(len(critique.unanswered(r)), 1)
        r['points'][0]['answer'] = 'The creator chose this'
        self.assertEqual(critique.unanswered(r), [])


if __name__ == '__main__':
    unittest.main()
