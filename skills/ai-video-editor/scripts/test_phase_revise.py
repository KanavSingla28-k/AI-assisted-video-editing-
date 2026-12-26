"""Upgrade Phase 5: a revision changes what was asked and nothing else."""
import copy, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import edit, effects, revise, steady, storyboard


def film():
    """Four one-second shots, a song under all of them, text in the third and a leak into the fourth."""
    board = [dict(id=f's{i}', startFrame=30*i, durationFrames=30) for i in range(4)]
    clip = lambda i, **k: dict(dict(id=f's{i}-v', sceneId=f's{i}', file=f'{i}.mp4', startFrame=30*i, durationFrames=30, sourceStartFrame=100), **k)
    d = dict(selects=[clip(i) for i in range(4)], influence=[], listening=[dict(file='x')], layout=[], motion=[], board=board,
             type=[dict(id='title', sceneId='s2', text='Hi', startFrame=65, durationFrames=20, keyframes=dict(opacity=[dict(frame=0, value=0), dict(frame=10, value=1)]))],
             mix=[dict(id='song', sceneId='s0', file='song.mp3', startFrame=0, durationFrames=120, sourceStartFrame=50, volume=1, keyframes=dict(volume=[dict(frame=0, value=1), dict(frame=90, value=.5)])), clip(1, id='s1-a', volume=.5)],
             joins=[dict(sceneId='s3', type='leak', reason='x', fallback='cut')],
             treatment=[dict(title='T'), dict(effects=[dict(sceneId='s3', type='leak')]), dict(shots=[dict(sceneId=b['id'], what='w', job='j', joins='old words') for b in board])])
    return dict(project=dict(id='f', width=1080, height=1920, fps=30, durationFrames=120), decisions=d)


def look(plan, name, track='selects'):
    l = next(l for l in plan['decisions'][track] if l['id'] == name)
    return l['startFrame'], l['durationFrames'], l.get('sourceStartFrame')


class Revise(unittest.TestCase):
    def go(self, *ops, plan=None, locks=()):
        before = plan or film()
        keep = copy.deepcopy(before)
        out = revise.revise(before, list(ops), locks)
        self.assertEqual(before, keep)
        d = out[0]['decisions']
        at = 0
        for s in d['board']:
            j = next((j for j in d['joins'] if j['sceneId'] == s['id']), {})
            self.assertEqual(s['startFrame'], at-j.get('overlapFrames', 0))
            at = s['startFrame']+s['durationFrames']
        self.assertEqual(at, out[0]['project']['durationFrames'])
        for t in revise.TRACKS:
            self.assertTrue(all(l['startFrame']+l['durationFrames'] <= at for l in d[t]))
        return out

    def test_trim_both_ends(self):
        p, told = self.go(dict(shot='s1', trim=dict(head=5, tail=7)))
        self.assertEqual(look(p, 's1-v'), (30, 18, 105))
        self.assertEqual(look(p, 's1-a', 'mix'), (30, 18, 105))
        self.assertEqual(look(p, 's2-v'), (48, 30, 100))
        self.assertEqual(look(p, 'title', 'type'), (53, 20, None))
        self.assertEqual(look(p, 'song', 'mix'), (0, 108, 50))
        self.assertEqual(p['decisions']['mix'][0]['keyframes']['volume'][1]['frame'], 78)
        self.assertEqual((told['changed'], told['unchanged'], told['seconds']), (['s1'], ['s0', 's2', 's3'], [4, 3.6]))
        self.assertIn('song.mp3 runs under several shots. From s2 on', told['notes'][0])

    def test_adding_footage_back(self):
        p, _ = self.go(dict(shot='s1', trim=dict(head=-10, tail=-5)))
        self.assertEqual((look(p, 's1-v'), look(p, 's2-v')), ((30, 45, 90), (75, 30, 100)))
        with self.assertRaisesRegex(ValueError, 'no earlier footage'):
            self.go(dict(shot='s1', trim=dict(head=-101)))

    def test_moving_picture_keeps_its_path(self):
        f = film()
        f['decisions']['selects'][1]['keyframes'] = dict(x=[dict(frame=0, value=0), dict(frame=20, value=200)])
        p, _ = self.go(dict(shot='s1', trim=dict(head=5, tail=15)), plan=f)
        self.assertEqual([(k['frame'], k['value']) for k in p['decisions']['selects'][1]['keyframes']['x']], [(0, 50), (9, 150)])

    def test_remove_shot(self):
        p, told = self.go(dict(shot='s2', remove=True))
        self.assertEqual([s['id'] for s in p['decisions']['board']], ['s0', 's1', 's3'])
        self.assertEqual((p['decisions']['type'], look(p, 'song', 'mix')), ([], (0, 90, 50)))
        self.assertTrue(any('s3 now follows s1' in n for n in told['notes']))

    def test_remove_opening_keeps_the_song(self):
        p, _ = self.go(dict(shot='s0', remove=True))
        self.assertEqual((look(p, 'song', 'mix'), look(p, 's1-v')), ((0, 90, 50), (0, 30, 100)))
        self.assertEqual(p['decisions']['mix'][0]['sceneId'], 's1')

    def test_effect_becomes_a_cut(self):
        p, told = self.go(dict(shot='s3', join='cut', say='new words'))
        d = p['decisions']
        self.assertEqual((d['joins'], d['treatment'][1]['effects'], d['treatment'][2]['shots'][3]['joins']), ([], 'none, straight cuts only', 'new words'))
        self.assertEqual((d['selects'], told['changed']), (film()['decisions']['selects'], ['s2', 's3']))
        with self.assertRaisesRegex(ValueError, 'already starts with a plain cut'):
            self.go(dict(shot='s1', join='cut'))

    def test_dissolve_becomes_a_cut_without_moving_the_rest(self):
        f = film()
        d = f['decisions']
        for s in d['board'][2:]: s['startFrame'] -= 10
        for t in ('selects', 'type'):
            for l in d[t]:
                if l['startFrame'] >= 60: l['startFrame'] -= 10
        d['mix'][0]['durationFrames'] = f['project']['durationFrames'] = 110
        d['joins'] = [dict(sceneId='s2', type='dissolve', overlapFrames=10)]
        p, _ = self.go(dict(shot='s2', join='cut'), plan=f)
        self.assertEqual((look(p, 's1-v'), look(p, 's2-v'), p['project']['durationFrames']), ((30, 20, 100), (50, 30, 100), 110))

    def test_steadied_and_speed_shot(self):
        f = film()
        e = dict(sceneId='s1', file='1.mp4', start=2.0, frames=30, size=[1080, 1920], closer=1, focus=[[2, .5, .5]], speed=[[2, 2]], sound='air')
        f['steady'] = [e]
        f['decisions']['selects'][1].update(file=steady.name(e), sourceStartFrame=0)
        f['decisions']['mix'][1].update(file=steady.sound_name(e), sourceStartFrame=0)
        p, _ = self.go(dict(shot='s1', trim=dict(head=6)), plan=f)
        new = p['steady'][0]
        self.assertEqual((round(new['start'], 2), new['frames']), (2.4, 24))
        self.assertEqual((p['decisions']['selects'][1]['file'], look(p, 's1-v')), (steady.name(new), (30, 24, 0)))
        self.assertEqual(p['decisions']['mix'][1]['file'], steady.sound_name(new))

    def test_replace_look_and_sound(self):
        p, _ = self.go(dict(shot='s1', replace=dict(file='z.mp4', start=2, what='Z')), dict(shot='s0', filter='contrast(1.1)'))
        d = p['decisions']
        self.assertEqual((d['selects'][1]['file'], look(p, 's1-v'), [l['id'] for l in d['mix']]), ('z.mp4', (30, 30, 60), ['song']))
        self.assertEqual((d['treatment'][2]['shots'][1]['what'], d['selects'][0]['filter']), ('Z', 'contrast(1.1)'))
        p, _ = self.go(dict(shot='s1', volume=.2))
        self.assertEqual([l['volume'] for l in p['decisions']['mix']], [1, .2])

    def test_untouched_effect_is_not_measured_again(self):
        leak = dict(type='leak', before=12, after=16, strength=.7, side='left', seed=1, color='#fff', color2='#fff')
        t = dict(scenes=[dict(id='s0'), dict(id='s1'), dict(id='s2'), dict(id='s3', cutEffect=leak)])
        project = dict(width=1080, height=1920, fps=30)
        for ops, removed, keeps in [([dict(shot='s2', trim=dict(head=5))], set(), True), ([dict(shot='s2', remove=True)], {'s2'}, False), ([dict(shot='s2', filter='contrast(1.1)')], set(), False)]:
            p = revise.pin(self.go(*ops)[0], t, ops, removed)
            self.assertEqual('keep' in p['decisions']['joins'][0], keeps)
        p = revise.pin(self.go(dict(shot='s1', trim=dict(tail=5)))[0], t, [dict(shot='s1')], set())
        self.assertEqual(effects.resolve(p['decisions'], Path('no-files-needed'), project)[0]['effect'], leak)

    def test_closer_view(self):
        p, told = self.go(dict(shot='s1', frame=dict(scale=1.5, x=-200, y=400)))
        l = next(l for l in p['decisions']['selects'] if l['id'] == 's1-v')
        self.assertEqual([l['keyframes'][k][0]['value'] for k in ('scale', 'x', 'y')], [1.5, -200, 400])
        self.assertEqual(told['unchanged'], ['s0', 's2', 's3'])
        for f, why in ((dict(scale=1.2, x=-200, y=0), 'empty edge'), (dict(scale=2.5, x=0, y=0), 'scale')):
            with self.assertRaisesRegex(ValueError, why): self.go(dict(shot='s1', frame=f))

    def test_trimmed_sound_gets_soft_edges(self):
        p, _ = self.go(dict(shot='s1', trim=dict(tail=5)))
        l = next(l for l in p['decisions']['mix'] if l['id'] == 's1-a')
        self.assertEqual((l.get('entrance'), l['exit']['durationFrames']), (None, 3))

    def test_sound_overlaps_where_both_sides_were_trimmed(self):
        f = film()
        f['decisions']['mix'].append(dict(id='s2-a', sceneId='s2', file='1.mp4', startFrame=60, durationFrames=30, sourceStartFrame=130, volume=.5))
        p, _ = self.go(dict(shot='s1', trim=dict(tail=10)), dict(shot='s2', trim=dict(head=5)), plan=f)
        by = {l['id']: l for l in p['decisions']['mix']}
        self.assertEqual((look(p, 's1-a', 'mix'), look(p, 's1-a-out', 'mix'), look(p, 's2-a', 'mix')), ((30, 20, 100), (50, 4, 120), (50, 25, 135)))
        self.assertNotIn('exit', by['s1-a'])
        self.assertEqual(by['s1-a-out']['exit']['durationFrames'], 4)

    def test_storyboard_names_a_changed_view(self):
        row = lambda s, f='': dict(file='a', title='T', id='a', n=1, frames=30, source=[0, 1], enter='', steadied=False, sound=[], speed=[], extra=[], look=storyboard.look(dict(filter=f, keyframes=dict(scale=[dict(frame=0, value=s)]))))
        self.assertIn('view closer (1.3x to 1.7x)', storyboard.changes([row(1.3)], [row(1.7)])[0])
        self.assertIn('colour changed', storyboard.changes([row(1.3)], [row(1.3, 'contrast(1.1)')])[0])
        self.assertIn('No change', storyboard.changes([row(1.3)], [row(1.3)])[0])

    def test_storyboard_names_a_new_crop_on_a_steadied_shot(self):
        made = lambda c, x: dict(closer=c, focus=[[0, x, .5]])
        row = lambda m: dict(file='a', title='T', id='a', n=1, frames=30, source=[0, 1], enter='', steadied=True, sound=[], speed=[], extra=[], look=storyboard.look({}, m))
        self.assertIn('view wider (1.4x to 1.3x)', storyboard.changes([row(made(1.4, .5))], [row(made(1.3, .5))])[0])
        self.assertIn('view shifted', storyboard.changes([row(made(1.4, .5))], [row(made(1.4, .6))])[0])
        self.assertIn('No change', storyboard.changes([row(made(1.4, .5))], [row(made(1.4, .5))])[0])
        self.assertIn('No change', storyboard.changes([row(None)], [row(made(1.4, .5))])[0])

    def test_new_order(self):
        f = film()
        p, told = revise.reorder(f, ['s2', 's0', 's1', 's3'])
        self.assertEqual(f, film())
        self.assertEqual([x['id'] for x in p['decisions']['board']], ['s2', 's0', 's1', 's3'])
        self.assertEqual([look(p, n)[0] for n in ('s2-v', 's0-v', 's1-v', 's3-v')], [0, 30, 60, 90])
        self.assertEqual((look(p, 'title', 'type')[0], look(p, 's1-a', 'mix')[0], look(p, 'song', 'mix')), (5, 60, (0, 120, 50)))
        self.assertEqual(p['decisions']['joins'], [])      # another shot now comes before the leak
        self.assertIn('leak into s3 is gone', ' '.join(told['notes']))
        q, _ = revise.reorder(f, ['s1', 's0', 's2', 's3'])
        self.assertEqual(len(q['decisions']['joins']), 1)
        for bad, why in ((['s0', 's1'], 'every shot'), (['s0', 's1', 's2', 's3'], 'already')):
            with self.assertRaisesRegex(ValueError, why): revise.reorder(f, bad)
        with self.assertRaisesRegex(ValueError, 'locked'): revise.reorder(f, ['s1', 's0', 's2', 's3'], ['s0'])
        f['decisions']['type'][0].update(startFrame=50, durationFrames=20)
        with self.assertRaisesRegex(ValueError, 'separated'): revise.reorder(f, ['s2', 's0', 's1', 's3'])

    def test_marked_moment_moves_with_a_trim(self):
        f = film()
        f['decisions']['type'][0]['follow'] = dict(at=.5, box=[0, 0, .5, .5])
        p, _ = self.go(dict(shot='s2', trim=dict(head=3)), plan=f)
        self.assertAlmostEqual(p['decisions']['type'][0]['follow']['at'], .4)

    def test_refusals(self):
        for ops, locks, words in [([dict(shot='s1', trim=dict(tail=3))], ['s1'], 'locked'), ([dict(shot='s3', join='cut')], ['s2'], 'end of s2'), ([dict(shot='s9', remove=True)], [], 'Unknown shot'),
                                  ([dict(shot='s1', trim=dict(tail=27))], [], 'fifth of a second'), ([dict(shot='s1', trim=dict(tail=1), remove=True)], [], 'one change at a time'), ([dict(shot='s0', join='cut')], [], 'nothing before'),
                                  ([], [], 'No change'), ([dict(shot='s0', volume=1)], [], 'no sound of its own'), ([dict(shot='s1', trim=dict(tail=0))], [], 'whole frames')]:
            with self.subTest(words=words), self.assertRaisesRegex(ValueError, words):
                self.go(*ops, locks=locks)

    def test_a_slip_is_caught(self):
        f = film()
        def slip(plan, name, own=revise.own):
            o = own(plan, name)
            if plan is not f and name == 's0': o['layers'][0][1]['filter'] = 'blur(1px)'
            return o
        with patch.object(revise, 'own', slip), self.assertRaisesRegex(ValueError, 's0 would change although nobody asked'):
            self.go(dict(shot='s1', trim=dict(tail=3)), plan=f)

    def test_fork_leaves_the_first_job_alone(self):
        with tempfile.TemporaryDirectory(dir=edit.home/'workspace') as tmp, patch.object(edit, 'jobs', Path(tmp)):
            job = Path(tmp)/'one'/'v001'
            (job/'assets').mkdir(parents=True)
            (job/'assets/1.mp4').write_bytes(b'x')
            for n in ('brief.json', 'media.json'): edit.save(job/n, [])
            edit.save(job/'state.json', dict(manifest=edit.digest(job/'media.json'), briefHash=edit.digest(job/'brief.json'), status='technical_pass', preview='p.mp4', encoded='h', attempts=2))
            edit.save(job/'approvals.json', dict(preview=dict(words='yes')))
            files = {p: edit.digest(p) for p in job.rglob('*') if p.is_file()}
            new = revise.fork(job, film(), 'shorter', [1], {'s1'}, {})
            self.assertEqual(files, {p: edit.digest(p) for p in job.rglob('*') if p.is_file()})
            self.assertFalse((new/'approvals.json').exists())
            self.assertEqual((edit.load(new/'state.json')['attempts'], edit.load(new/'revision.json')['locks']), (0, ['s1']))


if __name__ == '__main__':
    unittest.main()
