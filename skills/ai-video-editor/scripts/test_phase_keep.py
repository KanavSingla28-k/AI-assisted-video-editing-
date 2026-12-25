"""Upgrade Phase 5: reused sections, the delivery package's lists, and the storage list."""
import copy, json, os, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import deliver, sections, storage


def film():
    """Four shots. A leak joins the second and third, and a title lies over the last cut."""
    s = [dict(id=f's{i}', startFrame=30*i, durationFrames=30) for i in range(4)]
    s[2]['cutEffect'] = dict(type='leak', before=12, after=16)
    v = [dict(id=f'v{i}', sceneId=f's{i}', startFrame=30*i, durationFrames=30, file=f'{i}.mp4', sourceStartFrame=5) for i in range(4)]
    return dict(project=dict(id='f', width=1080, height=1920, fps=30, durationFrames=120), scenes=s, tracks=[dict(id='v', kind='visual', layers=v), dict(id='t', kind='text', layers=[]), dict(id='a', kind='audio', layers=[dict(id='song', startFrame=0, durationFrames=120, file='song.mp3')])])


class Sections(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.assets = Path(d.name)
        for i in range(4): (self.assets/f'{i}.mp4').write_bytes(bytes([i]))

    def keys(self, t, scale=.5):
        return [sections.key(sections.part(t, a, b), self.assets, scale, {}) for a, b in sections.split(t)]

    def test_splits_only_where_nothing_crosses(self):
        t = film()
        self.assertEqual(sections.split(t), [(0, 30), (30, 90), (90, 120)])
        t['tracks'][1]['layers'].append(dict(id='x', sceneId='s2', startFrame=80, durationFrames=20))
        self.assertEqual(sections.split(t), [(0, 30), (30, 120)])
        t['scenes'][1]['transitionIn'] = dict(type='dissolve', overlapFrames=8)
        self.assertEqual(sections.split(t), [(0, 120)])

    def test_every_frame_and_layer_once(self):
        t = film()
        ps = [sections.part(t, a, b) for a, b in sections.split(t)]
        self.assertEqual(sum(p['project']['durationFrames'] for p in ps), 120)
        self.assertEqual([l['id'] for p in ps for tr in p['tracks'] for l in tr['layers']], ['v0', 'v1', 'v2', 'v3'])
        self.assertEqual(ps[2]['tracks'][0]['layers'][0]['startFrame'], 0)

    def test_only_the_changed_part_is_new(self):
        t, before = film(), self.keys(film())
        later = copy.deepcopy(t)
        later['tracks'][0]['layers'][0]['filter'] = 'contrast(1.1)'
        self.assertEqual([a == b for a, b in zip(before, self.keys(later))], [False, True, True])
        moved = copy.deepcopy(t)   # first shot ten frames shorter, so the rest starts earlier
        for x in [*moved['scenes'], *moved['tracks'][0]['layers']]:
            if x['startFrame']: x['startFrame'] -= 10
            else: x['durationFrames'] -= 10
        moved['project']['durationFrames'] -= 10
        self.assertEqual([a == b for a, b in zip(before, self.keys(moved))], [False, True, True])
        self.assertFalse(set(before) & set(self.keys(t, 1)))
        (self.assets/'3.mp4').write_bytes(b'another clip')
        self.assertEqual([a == b for a, b in zip(before, self.keys(t))], [True, True, False])


class Storage(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        r = self.root = Path(d.name).resolve()
        for n, v in dict(root=r, home=r, jobs=r/'workspace/jobs', reviews=r/'workspace/reviews', listed=r/'workspace/storage.json').items():
            p = patch.object(storage, n, v)
            p.start()
            self.addCleanup(p.stop)
        self.a = self.job('approved', 'samples/x.mp4', 'technical_pass', approvals=dict(preview=dict(words='yes')), revision=dict(parent=str(r/'workspace/jobs/first/v001')))
        self.job('first', 'mine/a.mp4', 'technical_pass')
        self.job('waiting', 'mine/a.mp4', 'awaiting_storyboard_approval')
        self.job('sample', 'samples/x.mp4', 'technical_pass')
        self.job('try', 'mine/a.mp4', 'technical_pass')
        (r/'workspace/protected-sources.json').write_text(json.dumps([str(r/'mine')]))

    def job(self, name, clip, status, **files):
        j = self.root/'workspace/jobs'/name/'v001'
        j.mkdir(parents=True)
        clip = self.root/clip if not clip.startswith('samples') else self.root/'video editing automation'/clip
        for n, v in dict(state=dict(status=status), media=[dict(file=str(clip))], brief=dict(request=name), **files).items(): (j/(n+'.json')).write_text(json.dumps(v))
        return j

    def test_keeps_what_matters(self):
        got = {(x['kind'], Path(x['path']).name) for x in storage.items()}
        self.assertEqual(got, {('tests', 'sample'), ('tries', 'try')})

    def test_only_a_true_copy_is_a_second_copy(self):
        m = self.root/'workspace/reviews/film/masters/v002'
        m.mkdir(parents=True)
        for n, b in dict(master=b'one', same=b'one', other=b'two').items(): (m/(n+'.mp4')).write_bytes(b)
        self.assertEqual([Path(x['path']).name for x in storage.items() if x['kind'] == 'doubles'], ['same.mp4'])

    def test_clearing_needs_words_a_list_and_no_change(self):
        with self.assertRaisesRegex(ValueError, 'words'): storage.clear([1], ' ')
        with self.assertRaisesRegex(ValueError, 'fresh list'): storage.clear([1], 'yes')
        found = storage.groups()
        storage.save(storage.listed, dict(groups=found))
        n = next(g['number'] for g in found if g['kind'] == 'tests')
        with self.assertRaisesRegex(ValueError, 'not on the list'): storage.clear([99], 'yes')
        extra = self.root/'workspace/jobs/sample/new.txt'
        extra.write_text('x')
        with patch.object(storage, 'recycle') as bin:
            with self.assertRaisesRegex(ValueError, 'changed since'): storage.clear([n], 'yes')
            bin.assert_not_called()
            extra.unlink()
            with self.assertRaisesRegex(ValueError, '0 of 1 moved'): storage.clear([n], 'yes')
            self.assertEqual([Path(p).name for p in bin.call_args[0][0]], ['sample'])

    def test_originals_are_never_safe_to_clear(self):
        for p in ('mine', 'mine/a.mp4', '.', 'workspace', 'workspace/jobs', 'workspace/intake', 'output', 'scripts'):
            self.assertFalse(storage.safe(self.root/p), p)
        self.assertTrue(storage.safe(self.root/'workspace/jobs/try'))


class Package(unittest.TestCase):
    def test_permission_comes_from_the_assets_file(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d)/'ASSETS.md').write_text('| Asset | Source | Permission |\n|---|---|---|\n| Clips | Creator, `Videos/party` | Ask first |\n', encoding='utf8')
            with patch.object(deliver, 'home', Path(d)):
                self.assertEqual(list(deliver.permissions([os.path.join('C:', 'Videos', 'party', 'a.mp4'), os.path.join('C:', 'Videos', 'other', 'b.mp4')]).values()), ['Ask first', 'NOT RECORDED in ASSETS.md'])

    def test_unknown_film_is_refused(self):
        with self.assertRaisesRegex(ValueError, 'not in output'): deliver.main('no such film')


if __name__ == '__main__':
    unittest.main()
