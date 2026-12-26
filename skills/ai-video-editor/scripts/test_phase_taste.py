"""The profile in a film: the request comes first, rules are answered, quotes are real, and old jobs never notice it."""
import copy, json, unittest
from pathlib import Path
from unittest.mock import patch
import creator, critique, directions, edit, references, storyboard, talk, taste
import test_phase_creator as profiles
import test_phase_directions as ways

T = lambda k, level='habit', **more: dict(dict(id=k, area='feeling', text=f'Trait {k}', kind='like', level=level, when=[]), **more)
MINE = dict(version=3, traits=[T('t1', 'rule'), T('t2'), T('t3', when=['talking']), T('t4', 'hint'), T('t5', 'rule', kind='avoid', text='Flashes'), T('t6', when=['travel'], part='joins', set=dict(use=['dissolve']))],
            moods=dict(nostalgic=1, warm=.5), love=[], no=[])
GOOD = dict(kind=['everyday'], uses=dict(t1='The empty chair at the end', t2='One lamp'), aside=dict(t5=dict(said='with flashes please')))


class Taste(unittest.TestCase):
    def bad(self, change=lambda d: None, full=True, said=('a film with flashes please',), **more):
        d = copy.deepcopy(GOOD)
        change(d)
        return ' '.join(taste.problems(d, MINE, said, full, **more))

    def test_every_trait_that_counts_is_answered(self):
        self.assertEqual(self.bad(), '')
        self.assertEqual(taste.problems(None, None), [])                                        # a job without a profile
        self.assertIn('write taste', ' '.join(taste.problems(None, MINE)))
        self.assertIn('use or set aside t1', self.bad(lambda d: d['uses'].pop('t1'), False))      # rules always
        self.assertIn('use or set aside t2', self.bad(lambda d: d['uses'].pop('t2')))             # habits in the film that is made
        self.assertEqual(self.bad(lambda d: d['uses'].pop('t2'), False), '')
        self.assertIn('t3 is only for talking', self.bad(lambda d: d['uses'].update(t3='x')))
        self.assertIn('use or set aside t3', self.bad(lambda d: d.update(kind=['talking'])))
        self.assertIn('no t9', self.bad(lambda d: d['uses'].update(t9='x')))
        self.assertIn('both used and set aside', self.bad(lambda d: d['aside'].update(t2='x')))
        self.assertIn('taste.kind', self.bad(lambda d: d.update(kind=['holiday'])))

    def test_a_rule_gives_way_only_to_the_request_or_the_clips(self):
        self.assertIn('is a rule of theirs', self.bad(lambda d: d['aside'].update(t5='It looked better')))
        self.assertIn('they never said', self.bad(lambda d: d['aside'].update(t5=dict(said='no warmth'))))
        self.assertIn('they never said', self.bad(said=('a film with flash',)))
        self.assertEqual(self.bad(lambda d: d['aside'].update(t5=dict(clips='Nothing here can flash'))), '')

    def test_claimed_joins_are_there(self):
        change = lambda d: (d.update(kind=['travel']), d['uses'].update(t6='Soft joins'))
        self.assertIn('none of these joins', self.bad(change, joins=['whip']))
        self.assertEqual(self.bad(change, joins=['dissolve']), '')

    def test_the_page_uses_the_words_of_the_profile(self):
        p = taste.record(GOOD, MINE)['profile']
        text = storyboard.profile(p, lambda s: str(s))
        self.assertLess(text.index('Always:'), text.index('Usually:'))
        self.assertIn('Trait t1', text)
        self.assertIn('You said: "with flashes please"', text)
        self.assertEqual(storyboard.profile(None, str), '')


class InAJob(ways.Directions):
    """The direction page of generated clips, once with each of two people behind it."""
    def brief(self, profile=None, request='make a video'):
        edit.save(self.job/'brief.json', dict(request=request, **(dict(profile=profile) if profile else {})))

    def order(self, profile=None, request='make a video'):
        self.brief(profile, request)
        with patch.object(directions, 'recent', lambda: []): return [x['recipe']['id'] for x in directions.match(self.job)[0]]

    def test_two_people_get_other_ideas_and_the_request_beats_both(self):
        book = directions.recipes()
        plain = self.order()
        moods = {k: book[k]['moods'] for k in plain}
        a, z = plain[0], next(k for k in reversed(plain) if not set(moods[k]) & set(moods[plain[0]]))
        person = lambda k, **more: dict(MINE, moods={m: 1 for m in moods[k]}, **more)
        one, two = self.order(person(a)), self.order(person(z))
        self.assertTrue(set(moods[one[0]]) & set(moods[a]) and set(moods[two[0]]) & set(moods[z]))
        self.assertNotEqual(one[0], two[0])
        word = next(w for w in moods[a] if w not in moods[z])
        self.assertIn(word, moods[self.order(person(z), f'make a {word} video')[0]])
        self.assertEqual(plain, self.order())                                                    # nobody's profile, nothing changes
        self.assertTrue(all(-.3 <= taste.near(dict(MINE, love=[1], no=[2], moods={m: 1 for m in 'abc'}), 'abc', f)[0] <= 1.6 for f in ([], [1], [1, 2])))

    def test_directions_answer_the_profile(self):
        self.brief(MINE)
        self.assertIn('Direction 1: write taste', self.bad())
        def fill(d):
            for x in d['directions']: x['taste'] = dict(kind=['everyday'], uses=dict(t1='The lamp'), aside=dict(t5=dict(clips='Nothing flashes')))
        self.assertEqual(self.bad(fill), '')
        def cold(i): return lambda d: (fill(d), d['directions'][i]['taste'].update(uses={}, aside=dict(t1=dict(clips='c'), t5=dict(clips='c'))))
        self.assertIn('show at least one trait', self.bad(cold(0)))
        self.assertEqual(self.bad(cold(1)), '')                                                  # the surprise may leave them behind
        data = ways.set_of()
        fill(data)
        self.put(data)
        page = (self.job/directions.offer(self.job)['file']).read_text(encoding='utf8')
        self.assertIn('From your profile', page)
        self.assertIn('Always: Trait t1. Here: The lamp', page)

    def test_a_plan_must_say_it(self):
        plan = dict(decisions=dict(treatment=[]))
        self.brief()
        taste.kept(self.job, plan)
        self.brief(MINE, 'with flashes please')
        with self.assertRaisesRegex(ValueError, 'says nothing'): taste.kept(self.job, plan)
        plan['decisions']['treatment'] = [taste.record(copy.deepcopy(GOOD), MINE)]
        plan['decisions']['treatment'][0]['profile']['uses'][0]['text'] = 'Something they never said'
        taste.kept(self.job, plan)
        self.assertEqual(plan['decisions']['treatment'][0]['profile']['uses'][0]['text'], 'Trait t1')
        plan['decisions']['treatment'][0]['profile']['given']['uses'].pop('t2')
        with self.assertRaisesRegex(ValueError, 't2'): taste.kept(self.job, plan)

    def test_the_library_search_leans_a_little(self):
        card = lambda i, mood, words=(): dict(id=i, usable=True, moods=[mood], requests=list(words), idea='a road', look='', needs='', shape=[], fits='yes', sure='high')
        have = {'1': card(1, 'dark'), '2': card(2, 'nostalgic'), '3': card(3, 'dark', ['travel'])}
        ids = lambda **k: [c['id'] for c in references.search('road travel', have, **k)]
        self.assertEqual(ids(near=lambda c: taste.near(MINE, c['moods'], [c['id']])[0]), [3, 2, 1])


for name in [n for n in dir(ways.Directions) if n.startswith('test_')]: setattr(InAJob, name, None)      # those run in their own file


class FromTheProfile(profiles.Creator):
    def test_a_job_keeps_a_small_copy(self):
        self.assertIsNone(taste.take())                                                          # nothing answered yet
        self.draft(profiles.SEEN, profiles.SAID)
        p = taste.take()
        self.assertEqual({t['level'] for t in p['traits']}, {'hint'})
        self.assertFalse({'said', 'seen'} & {k for t in p['traits'] for k in t})
        self.assertNotIn('I love how still', json.dumps(p))
        self.assertIsNone(taste.take('Somebody else'))                                           # a client never gets the creator's taste

    def test_the_reviewer_is_not_told(self):
        source = Path(critique.__file__).read_text(encoding='utf8')
        self.assertIn("load(job/'brief.json')['request']", source)
        self.assertEqual(source.count('brief.json'), 1)
        self.assertNotIn('taste', source)


for name in [n for n in dir(profiles.Creator) if n.startswith('test_')]: setattr(FromTheProfile, name, None)


if __name__ == '__main__':
    unittest.main()
