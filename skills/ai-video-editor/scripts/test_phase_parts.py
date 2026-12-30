"""Better pipeline, Phase 7: animation written for one film."""
import hashlib, json, os, subprocess, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
from PIL import Image
import edit, intake, overlays, parts, sections, sfx, slop, storyboard
from runtime_paths import modules, root

GOOD = """import React from 'react';
import {Picture, between, chance, font} from 'film-helpers';
const DOTS = Array.from({length: 5}, (_, i) => chance(i + 1));
export default function Dots({frame, width, height, word, file}) {
  const far = between(frame, 0, 8);
  return <div style={{position: 'absolute', inset: 0}}>
    <Picture file={file} style={{width: 100, height: 100}}/>
    {DOTS.map((d, i) => <div key={i} style={{position: 'absolute', left: d * (width - 60), top: far * (height - 60), width: 60, height: 60, background: '#c03020'}}/>)}
    <svg xmlns="http://www.w3.org/2000/svg" width={width} height={height}><defs><clipPath id="c"><circle r="9"/></clipPath></defs><g clipPath="url(#c)"/></svg>
    <span style={{fontFamily: font('courier'), fontSize: 40}}>{word}</span>
  </div>;
}
"""
BODY = "import React from 'react';\nexport default function A({frame}) { %s return <div/>; }\n"
BAD = {'network': (BODY % "fetch('x');", 'fetch'), 'address': (BODY % "const a = 'https://a.b/c.png';", 'address'), 'chance': (BODY % 'const a = Math.random();', 'Math.random'), 'hidden chance': (BODY % "const k = 'x', a = Math[k];", 'Math.random'),
       'clock': (BODY % 'const a = Date.now();', 'Date'), 'files': ("import fs from 'fs';\n"+BODY % '', 'imports fs'), 'other film': ("import x from '../../other/parts/x.jsx';\n"+BODY % '', 'imports ../../other'), 'any file': ("import {staticFile} from 'remotion';\n"+BODY % '', 'staticFile'),
       'state': ("import {useState} from 'react';\n"+BODY % '', 'useState'), 'state by name': (BODY % 'React.useState(1);', 'React.useState'), 'window': (BODY % 'window.x = 1;', 'window'), 'later code': (BODY % "import('x');", 'loads code'), 'memory': ("let n = 0;\n"+BODY % 'n += 1;', 'can change'),
       'css': ("import React from 'react';\nexport default () => <div style={{transition: 'all 1s'}}/>;", 'transition'), 'tag': ("import React from 'react';\nexport default () => <img src='a.png'/>;", '<img>'), 'html': ("import React from 'react';\nexport default () => <div dangerouslySetInnerHTML={{__html: 'x'}}/>;", 'dangerously'),
       'unlisted': ("import React from 'react';\nimport {Picture} from 'film-helpers';\nexport default () => <Picture file='b.png'/>;", 'b.png'), 'broken': ('export default (', 'cannot be read'), 'nothing': ('const a = 1;', 'nothing to draw'), 'process': (BODY % 'process.exit();', 'process'), 'eval': (BODY % "eval('1');", 'eval')}


def job(d, **more):
    d = Path(d).resolve()/'v001'
    (d/'parts').mkdir(parents=True); (d/'assets').mkdir()
    Image.new('RGB', (100, 100), '#2040a0').save(d/'assets/a.png')
    (d/'parts/dots.jsx').write_text(GOOD, encoding='utf8')
    intake.save(d/'parts/parts.json', dict(dots=dict({'what': 'Dots fall as the rain in the clip does', 'from': dict(file='a.png', at=0), 'seconds': .4, 'props': dict(word='hi', file='a.png'), 'files': ['a.png'], 'fonts': ['courier'], 'width': 400, 'height': 600}, **more)))
    return d


def layer(**kw): return dict(dict(id='o', sceneId='s', shape='part', part='dots', startFrame=3, durationFrames=12, x=100, y=200), **kw)


class Limits(unittest.TestCase):
    def test_what_is_inside_and_outside(self):
        with tempfile.TemporaryDirectory() as d:
            j = job(d)
            self.assertEqual(parts.problems(j, 'dots'), [])
            js = "const {check}=require('./scripts/parts-check.cjs');console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0,'utf8')).map(s=>check(s,['a.png']))))"
            r = subprocess.run(['node', '-e', js], cwd=root, input=json.dumps([s for s, _ in BAD.values()]), capture_output=True, text=True, encoding='utf8', env=dict(os.environ, NODE_PATH=str(modules)))
            for (name, (_, words)), said in zip(BAD.items(), json.loads(r.stdout), strict=True): self.assertTrue(any(words in x for x in said), f'{name}: {said}')
            (j/'parts/dots.jsx').write_text(BAD['network'][0], encoding='utf8')
            with self.assertRaisesRegex(ValueError, 'fetch'): parts.resolve(dict(motion=[layer()]), j)

    def test_a_part_names_where_it_comes_from(self):
        with tempfile.TemporaryDirectory() as d: self.assertTrue(any('comes from' in x for x in parts.problems(job(d, **{'from': {}}), 'dots')))
        with tempfile.TemporaryDirectory() as d: self.assertTrue(any('not in this job' in x for x in parts.problems(job(d, files=['../secret.png']), 'dots')))


class Kept(unittest.TestCase):
    def test_only_what_they_kept_goes_on(self):
        with tempfile.TemporaryDirectory() as d:
            j, plan = job(d), dict(decisions=dict(motion=[layer()]))
            self.assertIn('have not seen', parts.waiting(j, plan))
            with self.assertRaisesRegex(ValueError, 'not seen'): parts.judge(j, 'dots', 'keep', 'yes')
            (j/'parts/dots-sample.mp4').write_bytes(b'x')
            with self.assertRaisesRegex(ValueError, 'exact words'): parts.judge(j, 'dots', 'keep', ' ')
            parts.judge(j, 'dots', 'keep', 'I like the dots')
            self.assertIsNone(parts.waiting(j, plan))
            (j/'parts/dots.jsx').write_text(GOOD.replace('60', '70'), encoding='utf8')
            self.assertIn('as it is now', parts.waiting(j, plan))
            parts.judge(j, 'dots', 'drop', 'no')
            self.assertIn('dropped', parts.waiting(j, plan))
        self.assertIsNone(parts.waiting(Path('nowhere'), dict(decisions=dict(motion=[]))))


class Film(unittest.TestCase):
    def test_overlay_to_timeline(self):
        c = dict(shots=[dict(moment='m', **{'in': 0, 'out': 2})], overlays=[dict(id='o', shot=1, at=.1, kind='part', part='dots', x=100, y=200, width=400, height=600, until=dict(shot=1, at=.5))])
        l = overlays.build(c, [0, 60], ['s'])['motion'][0]
        self.assertEqual((l['shape'], l['part'], l['startFrame'], l['durationFrames']), ('part', 'dots', 3, 12))
        with tempfile.TemporaryDirectory() as d:
            j = job(d)
            m = parts.resolve(dict(motion=[l]), j)['motion'][0]
            self.assertEqual((m['files'], m['props']['word'], m['origin']), (['a.png'], 'hi', 'a.png at 0 s'))
            t = dict(selects=[dict(id='v', sceneId='s', file='a.png', startFrame=0, durationFrames=60)], layout=[], motion=[m], type=[], mix=[], board=[dict(id='s', startFrame=0, durationFrames=60)], joins=[])
            (j/'parts/dots.jsx').write_text(GOOD+'\n// changed', encoding='utf8')
            self.assertNotEqual(parts.resolve(dict(motion=[l]), j)['motion'][0]['version'], m['version'])
            made, _ = edit.compile_edit(t, dict(id='x', width=1080, height=1920, fps=30, durationFrames=60), {'a.png': dict(kind='still')}, j)
            self.assertIn("begins", [x['what'] for x in sfx.moments(dict(decisions=t, project=dict(durationFrames=60, fps=30)))][0])
            self.assertTrue(slop.surface(made)['device'].startswith('animation dots'))
            many = dict(made, scenes=[dict(id=f's{i}', startFrame=60*i, durationFrames=60) for i in range(8)], project=dict(made['project'], durationFrames=480), tracks=[dict(id='motion', kind='graphics', layers=[dict(m, id=f'o{i}', sceneId=f's{i}', startFrame=60*i) for i in range(8)])])
            self.assertIn('M7', [x['rule'] for x in slop.judge(many)])

    def test_two_renders_are_identical_and_the_storyboard_shows_the_same(self):
        with tempfile.TemporaryDirectory() as d:
            j, got = job(d), []
            for n in 'ab':
                with patch.object(sections, 'store', Path(d)/n): got.append(hashlib.sha256(parts.sample(j, 'dots').read_bytes()).hexdigest())
            self.assertEqual(*got)
            l = parts.resolve(dict(motion=[layer(startFrame=0)]), j)['motion'][0]
            self.assertEqual(len(parts.frames(j, l)), 12)
            t = dict(project=dict(width=1080, height=1920, fps=30, durationFrames=12), tracks=[dict(kind='graphics', layers=[dict(l, x=340, y=660)])], scenes=[])
            page = np.asarray(storyboard.overlays(Image.new('RGB', (540, 960), '#14140f'), t, 6, j/'assets')).astype(int)
            import gates
            real = gates.read(parts.folder(j)/'dots-sample.mp4', (540, 960))[6].astype(int)
            self.assertLess(np.abs(page-real).mean(), 1.5)
            self.assertGreater(np.abs(real-real[0, 0]).max(), 100)

    def test_a_changed_part_is_drawn_again(self):
        with tempfile.TemporaryDirectory() as d:
            j = job(d)
            one = sections.key(parts.alone(j, 'dots'), j/'assets', .5, {})
            (j/'parts/dots.jsx').write_text(GOOD+'\n// changed', encoding='utf8')
            self.assertNotEqual(one, sections.key(parts.alone(j, 'dots'), j/'assets', .5, {}))


if __name__ == '__main__': unittest.main()
