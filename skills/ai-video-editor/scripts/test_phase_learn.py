"""Learning from finished films: only their words count, one film is one step, and an export never fails because of it."""
import io, json, unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
import creator, edit, learn
import test_phase_creator as profiles

LATER = (datetime.now(timezone.utc)+timedelta(hours=1)).isoformat()
PACE = dict(area='pace', text='Holds the last picture', said=['hold the last picture longer'])


class Learn(profiles.Creator):
    def setUp(self):
        super().setUp()
        self.jobs, self.reviews = self.tmp/'jobs', self.tmp/'reviews'
        for n, v in (('jobs', self.jobs), ('reviews', self.reviews)):
            p = patch.object(learn, n, v)
            p.start()
            self.addCleanup(p.stop)
        creator.commit(self.base, self.p(), 'A first version')

    def job(self, name, *notes, request='make a video', clips=None, export=True, time=LATER, parent=None, words='Approve preview 1', **brief):
        j = self.jobs/name/'v001'
        j.mkdir(parents=True)
        edit.save(j/'brief.json', dict(dict(request=request, review=True), **brief))
        edit.save(j/'media.json', [dict(role='raw', kind='video', sha256=c) for c in clips or [name]])
        edit.save(j/'plan.json', dict(decisions=dict(treatment=[dict(title='Film '+name)])))
        edit.save(j/'state.json', dict(encoded='p-'+name))
        edit.save(j/'approvals.json', dict(storyboard=dict(words='Approve storyboard 1', time=time), preview=dict(words=words, time=time, sha256='p-'+name)))
        if parent: edit.save(j/'revision.json', dict(parent=str(parent), words=brief.get('change', 'x')))
        (j/'notes.jsonl').write_text(''.join(json.dumps(dict(storyboard=1, words=w))+'\n' for w in notes), encoding='utf8')
        if export: edit.save(j/'master-qa.json', {})
        return j

    def waits(self): return learn.waiting(self.base, self.p())
    def learn(self, name, *traits, consent='', **left): return learn.apply(self.base, self.p(), dict(film=name, traits=list(traits), left=left), consent)
    def trait(self, text='Holds the last picture'): return next((t for t in self.p()['traits'] if t['text'] == text), None)

    def test_only_words_of_an_exported_film_count(self):
        self.job('aaaa', 'hold the last picture longer', 'Yes, go ahead', export=False)
        self.assertEqual(self.waits(), [])
        self.job('bbbb', 'hold the last picture longer', 'Yes, go ahead')
        x, = self.waits()
        self.assertEqual([e['words'] for e in x['evidence']], ['hold the last picture longer'])
        self.job('cccc', 'never do that', time='2020-01-01T00:00:00+00:00')                       # before there was a profile
        self.job('dddd', 'never do that', noProfile=True)
        self.job('eeee', 'never do that', client='Somebody Else')
        self.job('ffff', 'never do that', review=False)
        self.assertEqual([x['id'] for x in self.waits()], ['bbbb'])

    def test_earlier_copies_of_a_film_count(self):
        """New artwork starts a new job. What was said about the job before it is still about this film."""
        import os
        for i, (n, note, more) in enumerate((('aaaa', 'make the blow dramatic', {}), ('bbbb', 'never do that', dict(raw='other folder')), ('cccc', 'never do that', dict(request='another film')), ('dddd', 'hold the last picture longer', {}), ('eeee', 'never do that', {}))):
            j = self.job(n, note, export=n == 'dddd', clips=[n], **dict(dict(raw='one folder', request='a film of the fair'), **more))
            os.utime(j/'brief.json', (1000+i, 1000+i))
        x, = self.waits()                                                                          # eeee is a later try, not a part of this film
        self.assertEqual([(e['words'], e['about']) for e in x['evidence'] if e['about'] != 'their request'], [('make the blow dramatic', 'storyboard 1'), ('hold the last picture longer', 'storyboard 1')])

    def test_one_film_is_one_version_and_one_step(self):
        first = self.job('aaaa', 'hold the last picture longer')
        v = self.p()['version']
        self.learn('aaaa', PACE)
        self.assertEqual((self.p()['version'], self.trait()['level'], self.waits()), (v+1, 'hint', []))
        self.assertIn('hold the last picture longer" (your film Film aaaa)', self.md())
        # A version of the same film, and a new film of the same clips, bring no second film.
        self.job('bbbb', 'hold the last picture longer please', parent=first, change='hold the last picture longer now')
        self.job('cccc', 'yes hold the last picture longer', clips=['aaaa'])
        x, = self.waits()
        self.learn(x['id'], dict(id=self.trait()['id'], said=['hold the last picture longer now']), **{e['id']: 'the same wish' for e in x['evidence']})
        self.assertEqual(self.trait()['level'], 'hint')
        self.job('dddd', 'Hold the last picture longer, thanks')
        self.learn('dddd', dict(id=self.trait()['id'], said=['Hold the last picture longer']))
        self.assertEqual(self.trait()['level'], 'habit')

    def test_what_is_refused(self):
        self.job('aaaa', 'hold the last picture longer', 'Go ahead, but the words are too small')
        for want, traits, left in (
                ('never said', [dict(PACE, said=['hold it for ever'])], {}),
                ('is a yes', [dict(PACE, said=['Go ahead'])], {}),
                ('e2: use it', [PACE], {}),
                ('for all films', [dict(PACE, always=True)], dict(e2='x')),
                ('no such trait', [dict(id='t99', said=['hold the last picture longer'])], dict(e2='x')),
                ('needs their words', [dict(PACE, said=[])], dict(e2='x')),
                ('there is no e7', [PACE], dict(e2='x', e7='x'))):
            v = self.p()['version']
            with self.assertRaisesRegex(ValueError, want): self.learn('aaaa', *traits, **left)
            self.assertEqual(self.p()['version'], v)

    def test_a_rule_comes_from_their_words(self):
        self.job('aaaa', 'Always hold the last picture longer')
        self.learn('aaaa', dict(PACE, said=['Always hold the last picture longer'], always=True))
        self.assertEqual(self.trait()['level'], 'rule')

    def test_films_against_a_trait_lower_it_slowly(self):
        self.job('aaaa', 'Always hold the last picture longer')
        self.learn('aaaa', dict(PACE, said=['Always hold the last picture longer'], always=True))
        k = self.trait()['id']
        for name, level in (('bbbb', 'rule'), ('cccc', 'habit'), ('dddd', 'habit')):
            self.job(name, 'end it sooner')
            self.learn(name, dict(id=k, against=['end it sooner']))
            self.assertEqual(self.trait()['level'], level, name)
        self.job('eeee', 'never hold the end')
        self.learn('eeee', dict(id=k, against=['never hold the end'], always=True))
        self.assertIsNone(self.trait())
        self.assertIn('Holds the last picture', [t['text'] for t in self.p()['dropped']])

    def test_they_can_be_asked_first(self):
        p = self.p()
        p['automatic'] = False
        edit.save(self.base/'profile.json', p)
        self.job('aaaa', 'hold the last picture longer')
        with self.assertRaisesRegex(ValueError, 'asked before'): self.learn('aaaa', PACE)
        self.learn('aaaa', PACE, consent='yes, add it')
        self.assertEqual(self.trait()['level'], 'hint')

    def test_undo_keeps_what_was_heard(self):
        self.job('aaaa', 'hold the last picture longer')
        self.learn('aaaa', PACE)
        creator.undo(self.base, self.p(), None, 'undo that')
        self.assertIsNone(self.trait())
        self.assertEqual(self.waits(), [])                                                       # it does not come back by itself

    def test_their_answer_waits_even_when_the_job_is_gone(self):
        self.job('aaaa')
        self.assertEqual(self.waits(), [])
        v = self.p()['version']
        with self.assertRaisesRegex(ValueError, 'no taste'): learn.answer(self.base, self.p(), 'aaaa', 'yes great')
        learn.answer(self.base, self.p(), 'aaaa', 'The slow ending felt like me')
        with patch.object(learn, 'jobs', self.tmp/'nowhere'):
            x, = self.waits()
            self.assertEqual(x['evidence'][0]['words'], 'The slow ending felt like me')
            self.learn('aaaa', dict(PACE, said=['The slow ending felt like me']))
            self.assertEqual((self.waits(), self.p()['version']), ([], v+1))

    def test_an_export_never_fails_because_of_it(self):
        out = io.StringIO()
        self.job('aaaa', 'hold the last picture longer')
        learn.remind(out=out)
        self.assertIn('can teach their profile (1 things', out.getvalue())
        (self.base/'profile.json').write_text('broken', encoding='utf8')
        learn.remind(out=out)
        self.assertIn('The film is exported', out.getvalue())

    def test_a_client_teaches_only_their_own(self):
        other = creator.folder('Some Shop')
        other.mkdir()
        creator.start(other, 'yes', 'Some Shop', True)
        creator.commit(other, creator.load(other), 'A first version')
        self.job('aaaa', 'hold the last picture longer', client='some  shop')
        self.assertEqual(self.waits(), [])
        self.assertEqual(len(learn.left('Some Shop')[0]), 1)
        out = io.StringIO()
        learn.remind(preview='p-aaaa', out=out)
        self.assertIn('--client "some  shop"', out.getvalue())

    def test_a_film_exported_from_a_review(self):
        self.job('aaaa', export=False)
        r = self.reviews/'one'
        (r/'masters/v002').mkdir(parents=True)
        (r/'masters/v002/master.mp4').write_bytes(b'x')
        edit.save(r/'history.json', dict(versions=dict(v001=dict(preview='p-aaaa', parent=None), v002=dict(parent='v001', preview='q', feedback='make the last words smaller', accepted=dict(words='Approve', time=LATER))), events=[dict(action='export', version='v002')]))
        self.assertEqual([e['words'] for e in self.waits()[0]['evidence']], ['make the last words smaller'])


for name in [n for n in dir(profiles.Creator) if n.startswith('test_')]: setattr(Learn, name, None)


if __name__ == '__main__':
    unittest.main()
