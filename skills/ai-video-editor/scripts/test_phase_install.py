"""The installer: nothing without a yes, only what is missing, one failure does not stop the rest. Nothing is downloaded here."""
import contextlib, hashlib, io, tempfile, unittest
from pathlib import Path
from unittest import mock
import get_models, install


class Install(unittest.TestCase):
    def setUp(self):
        self.got, self.here = [], {'a'}
        def part(n, fail=False):
            def get():
                self.got.append(n)
                if fail: raise ValueError('no connection')
                self.here.add(n)
            return (f'does {n}', 1, 'example.org, MIT', lambda: n in self.here, get)
        self.parts = dict(a=part('a'), b=part('b', True), c=part('c'))

    def go(self, *args):
        out = io.StringIO()
        with mock.patch.object(install, 'PARTS', self.parts), mock.patch('sys.argv', ['install.py', *args]), contextlib.redirect_stdout(out), \
                mock.patch.object(install.subprocess, 'run', side_effect=lambda c, **k: mock.Mock(returncode=c[-1] not in self.here)):
            try: install.main()
            except SystemExit as e: out.write(str(e))
        return out.getvalue()

    def test_a_list_downloads_nothing(self):
        said = self.go()
        self.assertEqual(self.got, [])
        self.assertIn('Missing: 2 parts', said)
        self.assertEqual(self.go('c'), said)                    # naming a part is not a yes

    def test_only_what_is_missing_and_a_failure_does_not_stop_the_rest(self):
        self.assertIn('Not installed: b', self.go('--yes'))
        self.assertEqual(self.got, ['b', 'c'])
        self.go('--yes', 'c')
        self.assertEqual(self.got, ['b', 'c'])                  # what is here is left alone

    def test_unknown_parts_and_a_full_disk(self):
        self.assertIn('Unknown part', self.go('--yes', 'x'))
        with mock.patch.object(install.shutil, 'disk_usage', return_value=mock.Mock(free=1e6)): self.assertIn('must be free', self.go('--yes'))
        self.assertEqual(self.got, [])

    def test_a_file_that_does_not_match_is_thrown_away(self):
        with tempfile.TemporaryDirectory() as t, mock.patch.object(get_models.urllib.request, 'urlopen', side_effect=lambda *a, **k: io.BytesIO(b'x')), contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(ValueError, 'fingerprint'): get_models.download('https://x.org/f', Path(t)/'f', '0'*64)
            self.assertEqual(list(Path(t).iterdir()), [])
            get_models.download('https://x.org/f', Path(t)/'f', hashlib.sha256(b'x').hexdigest())
            self.assertTrue((Path(t)/'f').is_file())

    def test_every_package_has_one_exact_version(self):
        for n in ('hearing', 'words'):
            for l in (install.paths.root/f'requirements/{n}.txt').read_text(encoding='utf8').splitlines():
                self.assertRegex(l, r'^(--extra-index-url https://\S+|[\w.-]+==[\w.+]+|[\w.-]+ @ https://\S+/[0-9a-f]{40}\.zip)$')


if __name__ == '__main__': unittest.main()
