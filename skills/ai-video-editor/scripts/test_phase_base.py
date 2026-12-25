"""Upgrade Phase 0: phone media intake, independent dependencies and the media guard."""
import json, subprocess, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
import intake, media_guard, runtime_paths
from runtime_paths import root, ff


def make(out, *args):
    subprocess.run([str(ff), '-v', 'error', '-y', *map(str, args), str(out)], check=True)


class Intake(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name).resolve()
        self.raw = self.dir/'raw'
        self.raw.mkdir()
        for name, value in [('store', self.dir/'store'), ('registry', self.dir/'sources.json')]:
            p = patch.object(intake, name, value)
            p.start()
            self.addCleanup(p.stop)

    def clip(self, name, *extra, source='testsrc2=size=320x180:rate=60:duration=1'):
        make(self.raw/name, '-f', 'lavfi', '-i', source, '-f', 'lavfi', '-i', 'sine=duration=1', *extra)
        return self.raw/name

    def test_dependable_media_is_untouched(self):
        self.clip('a.mp4', '-c:v', 'libx264', '-pix_fmt', 'yuv420p')
        folder, info = intake.prepare(self.raw)
        self.assertEqual((folder, info['converted']), (self.raw, 0))

    def test_uneven_frames_and_cache(self):
        src = self.clip('a.mov', '-vf', "select='not(eq(mod(n,7),3))'", '-fps_mode', 'vfr', '-c:v', 'libx265', '-x265-params', 'log-level=error', '-pix_fmt', 'yuv420p')
        before = intake.digest(src)
        folder, info = intake.prepare(self.raw)
        m = info['media'][0]
        self.assertTrue({'codec hevc', 'uneven frame rate'} <= set(m['changes']))
        self.assertEqual((m['after']['nominalFps'], m['after']['uneven'], m['after']['audio']), (60, False, True))
        self.assertEqual(intake.digest(src), before)
        with patch.object(intake, 'convert', side_effect=AssertionError('cache missed')):
            self.assertEqual(intake.prepare(self.raw)[0], folder)
        (folder/m['working']).write_bytes(b'damaged')
        self.assertEqual(intake.prepare(self.raw)[1]['media'][0]['after']['codec'], 'h264')

    def test_long_last_frame(self):
        self.clip('a.mov', '-vf', "select='lt(n,50)+eq(n,59)'", '-fps_mode', 'vfr', '-c:v', 'libx265', '-x265-params', 'log-level=error', '-pix_fmt', 'yuv420p')
        m = intake.prepare(self.raw)[1]['media'][0]
        self.assertLess(abs(m['after']['seconds']-m['before']['seconds']), .035)

    def test_rotation(self):
        # Red on the left of the stored picture must end at the top after a quarter turn.
        plain = self.dir/'plain.mp4'
        make(plain, '-f', 'lavfi', '-i', 'color=red:size=160x180:rate=30:duration=0.5', '-f', 'lavfi', '-i', 'color=blue:size=160x180:rate=30:duration=0.5',
             '-filter_complex', 'hstack', '-c:v', 'libx264', '-pix_fmt', 'yuv420p')
        make(self.raw/'r.mp4', '-display_rotation', '-90', '-i', plain, '-c', 'copy')
        folder, info = intake.prepare(self.raw)
        self.assertEqual(info['media'][0]['after']['size'], [180, 320])
        make(self.dir/'f.png', '-i', folder/'r.mp4', '-frames:v', '1')
        with Image.open(self.dir/'f.png') as im:
            top, bottom = im.convert('RGB').getpixel((90, 40)), im.convert('RGB').getpixel((90, 280))
        self.assertGreater(top[0], 200)
        self.assertGreater(bottom[2], 200)

    def test_hdr(self):
        self.clip('h.mov', '-vf', 'format=yuv420p10le', '-c:v', 'libx265', '-x265-params', 'log-level=error:colorprim=bt2020:transfer=arib-std-b67:colormatrix=bt2020nc',
                  '-color_trc', 'arib-std-b67', '-color_primaries', 'bt2020', '-colorspace', 'bt2020nc')
        m = intake.prepare(self.raw)[1]['media'][0]
        self.assertIn('HDR colour', m['changes'])
        self.assertEqual((m['after']['transfer'], m['after']['pixels']), ('bt709', 'yuv420p'))

    def test_problems_are_reported(self):
        with self.assertRaisesRegex(ValueError, 'No supported media'):
            intake.prepare(self.raw)
        (self.raw/'broken.mp4').write_bytes(b'not a video')
        with self.assertRaisesRegex(ValueError, 'broken.mp4'):
            intake.prepare(self.raw)

    def test_same_names_do_not_collide(self):
        for folder in ('one', 'two'):
            (self.raw/folder).mkdir()
        self.clip('one/a.mov', '-c:v', 'libx265', '-x265-params', 'log-level=error', '-pix_fmt', 'yuv420p')
        self.clip('two/a.mov', '-c:v', 'libx265', '-x265-params', 'log-level=error', '-pix_fmt', 'yuv420p', source='color=red:size=320x180:rate=30:duration=1')
        folder, info = intake.prepare(self.raw)
        self.assertEqual(len({m['working'] for m in info['media']}), 2)
        self.assertEqual(len(list(folder.iterdir())), 2)


class Base(unittest.TestCase):
    @unittest.skipUnless((root/'workspace').is_dir(), 'only for the development folder')
    def test_no_borrowed_dependencies(self):
        self.assertTrue(runtime_paths.modules.is_relative_to(root))
        for f in ['scripts/runtime_paths.py', 'scripts/render-timeline.ps1']:
            self.assertNotIn('First'+'Reel', (root/f).read_text(encoding='utf8'))

    def test_guard_commands(self):
        src = Path('C:/footage/college trip')
        cases = {
            'rm "C:/footage/college trip/a.mp4"': True,
            'cd "/c/footage/college trip" && rm *.mp4': True,
            'rm -rf /c/footage': True,
            'Remove-Item -Recurse "C:\\footage\\college trip"': True,
            'mv "C:/footage/college trip/a.mp4" D:/x.mp4': True,
            'echo x > "C:/footage/college trip/a.mp4"': True,
            'ffmpeg -y -i in.mp4 "C:/footage/college trip/a.mp4"': True,
            'find "C:/footage/college trip" -name "*.mp4" -delete': True,
            'cp other.mp4 "C:/footage/college trip/a.mp4"': True,
            'rm -r public': True,
            'rm workspace/jobs/x/v001/state.json': True,
            'cp "C:/footage/college trip/a.mp4" D:/work/a.mp4': False,
            'ls "C:/footage/college trip"': False,
            'ffmpeg -i "C:/footage/college trip/a.mp4" D:/work/a.mp4 2>&1': False,
            'python scripts/edit.py --raw "C:/footage/college trip" --brief "remove the boring parts"': False,
            'git rm --cached notes.md': False,
            'rm D:/work/a.mp4': False,
            'npx remotion render engine/index.jsx TimelineVideo out.mp4': True,
            'powershell -File scripts/render-timeline.ps1 -Timeline x.json': True,
            'cat scripts/render-timeline.ps1': False,
            'python scripts/edit.py --resume workspace/jobs/x/v001': False,
            'echo done > notes.txt': False,
        }
        with patch.object(media_guard, 'sources', return_value=[src.resolve()]):
            for command, blocked in cases.items():
                with self.subTest(command=command):
                    self.assertEqual(media_guard.protected(dict(cwd=str(runtime_paths.home), tool_input=dict(command=command))), blocked)

    def test_guard_process(self):
        for command, code in [('rm -r public', 2), ('git status', 0)]:
            event = json.dumps(dict(cwd=str(runtime_paths.home), tool_name='Bash', tool_input=dict(command=command)))
            r = subprocess.run(['python', str(root/'scripts/media_guard.py')], input=event, text=True, capture_output=True)
            self.assertEqual(r.returncode, code)

    @unittest.skipUnless((root/'.claude/settings.json').exists(), 'only for the development folder')
    def test_guard_is_registered(self):
        rule = json.loads((root/'.claude/settings.json').read_text(encoding='utf8'))['hooks']['PreToolUse'][0]
        self.assertEqual(set(rule['matcher'].split('|')), {'Write', 'Edit', 'Bash', 'PowerShell'})


if __name__ == '__main__':
    unittest.main()
