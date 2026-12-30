"""Animation written for one film. Each part is a small Remotion component in the parts folder of its job.

parts/<name>.jsx     export default function({frame, width, height, fps, duration, ...props}) and nothing outside the limits
parts/parts.json     {"<name>": {"what": "what moves and why", "from": {"file": "clip.mp4", "at": 3.2} or {"answer": "their own words"},
                      "seconds": 4, "props": {}, "files": ["clip.mp4"], "fonts": ["courier"], "width": 1080, "height": 1920,
                      "over": {"file": "clip.mp4", "start": 3.2}}}      over is what the sample is shown on. It is optional

  python scripts/parts.py JOB                          every part, its limits and what the creator said
  python scripts/parts.py JOB --sample NAME            a small film of the part alone. Show it to them before it is used
  python scripts/parts.py JOB --keep NAME --words "their exact words"
  python scripts/parts.py JOB --drop NAME --words "their exact words"

In stories.json an overlay {"kind": "part", "part": "<name>", "shot": 2, "at": 0, "x": 0, "y": 0} puts it in the film.
A part that they have not kept, or that was changed since, never reaches a storyboard.
"""
import argparse, copy, hashlib, json, os, re, shutil, subprocess, sys, time, uuid
from datetime import datetime, timezone
from pathlib import Path
import intake, sections
from runtime_paths import chrome, fonts, modules, root

NAME = re.compile(r'[a-z][a-z0-9-]*')
FIELDS = {'what', 'from', 'seconds', 'props', 'files', 'fonts', 'width', 'height', 'over'}
SCALE = .5
OWN = ('fonts', 'files', 'props', 'origin')


def read(p, other=None): return json.loads(Path(p).read_text(encoding='utf-8-sig')) if Path(p).is_file() else other
def folder(job): return Path(job)/'parts'
def listed(job): return read(folder(job)/'parts.json', {})
def source(job, name): return folder(job)/(name+'.jsx')


def mark(job, name):
    """Changes with the code, its settings and the pictures it shows."""
    e = listed(job)[name]
    given = json.dumps({k: v for k, v in e.items() if k not in ('what', 'from', 'over')}, sort_keys=True)
    seen = [sections.digest(Path(job)/'assets'/f) for f in e.get('files', []) if (Path(job)/'assets'/f).is_file()]
    return hashlib.sha256('\n'.join([given, source(job, name).read_text(encoding='utf-8-sig'), *seen]).encode()).hexdigest()


def problems(job, name):
    """Why a part cannot be used. Empty when it may."""
    e = listed(job).get(name)
    if not NAME.fullmatch(str(name)): return [f'{name}: a name has small letters, numbers and dashes']
    if not isinstance(e, dict): return [f'{name} is not in parts/parts.json']
    if not source(job, name).is_file(): return [f'parts/{name}.jsx is missing']
    bad, at = [], e.get('from') or {}
    if set(e)-FIELDS: bad.append('parts.json does not know '+', '.join(sorted(set(e)-FIELDS)))
    if not str(e.get('what', '')).strip(): bad.append('say in what, what moves and why')
    # Something that comes from nowhere would suit any film.
    if not (str(at.get('answer', '')).strip() or at.get('file') and isinstance(at.get('at'), (int, float))): bad.append('name the detail of a clip (file and at) or the answer of the creator it comes from')
    if at.get('file') and not (Path(job)/'assets'/at['file']).is_file(): bad.append(f"{at['file']} is not in this job")
    if not isinstance(e.get('seconds'), (int, float)) or not .2 <= e['seconds'] <= 20: bad.append('seconds is 0.2 to 20')
    for f in e.get('files', []):
        if Path(f).name != f or not (Path(job)/'assets'/f).is_file(): bad.append(f'{f} is not in this job')
    r = subprocess.run(['node', 'scripts/parts-check.cjs', str(source(job, name)), json.dumps(e.get('files', []))], cwd=root, capture_output=True, text=True, encoding='utf8', env=dict(os.environ, NODE_PATH=str(modules)))
    if r.returncode: raise ValueError('The check of the parts did not run: '+r.stderr.strip()[-300:])
    return [f'{name}: {x}' for x in bad+json.loads(r.stdout)]


def verdict(job, name):
    """'keep' or 'drop' for exactly this version, or None when they have not seen it."""
    v = read(folder(job)/'verdicts.json', {}).get(name)
    return v['verdict'] if v and v['mark'] == mark(job, name) else None


def used(plan): return list(dict.fromkeys(l['part'] for l in plan['decisions'].get('motion', []) if l.get('shape') == 'part'))


def resolve(d, job):
    """Give every part in the plan its settings from parts.json. Raises when one is outside the limits."""
    mine = [l for l in d.get('motion', []) if l.get('shape') == 'part']
    if not mine: return d
    bad = [x for n in dict.fromkeys(l.get('part') for l in mine) for x in problems(job, n)]
    if bad: raise ValueError('\n'.join(bad))
    d, all_ = copy.deepcopy(d), listed(job)
    for l in d['motion']:
        if l.get('shape') != 'part': continue
        e = all_[l['part']]
        l.update(files=e.get('files', []), fonts=e.get('fonts', []), props=dict(e.get('props', {}), **l.get('props', {})), origin=e['from'].get('answer') or f"{e['from']['file']} at {e['from']['at']:g} s")
        l['version'] = mark(job, l['part'])[:16]        # so that an approved film notices when its drawing was changed
        l.setdefault('width', e.get('width', 1080))
        l.setdefault('height', e.get('height', 1920))
    return d


def waiting(job, plan):
    """What the creator has to see before a storyboard with these parts is shown."""
    if not (names := used(plan)): return None
    said = {n: verdict(job, n) for n in names}
    out = [f'They dropped the part "{n}". Take it out of the plan' for n, v in said.items() if v == 'drop']
    out += [f'They have not seen the part "{n}" as it is now. Show it alone first: python scripts/parts.py "{job}" --sample {n}' for n, v in said.items() if v is None]
    return '\n'.join(out) or None


def code(p, assets):
    """The files that draw the parts of a timeline, by name."""
    names = {l['part'] for tr in p['tracks'] for l in tr['layers'] if l.get('shape') == 'part'}
    return {n: Path(assets).parent/'parts'/(n+'.jsx') for n in sorted(names)}


def alone(job, name, seconds=None, over=True):
    """A timeline with nothing but the part, on the picture it belongs to when there is one."""
    e = listed(job)[name]
    n, W, H = round((seconds or e['seconds'])*30), 1080, 1920
    w, h = e.get('width', W), e.get('height', H)
    layer = dict(id='part', sceneId='s', shape='part', part=name, startFrame=0, durationFrames=n, x=(W-w)/2, y=(H-h)/2, width=w, height=h)
    d = resolve(dict(motion=[layer]), job)
    tracks = [dict(id='motion', kind='graphics', layers=d['motion'])]
    if over and e.get('over'):
        still = Path(e['over']['file']).suffix.lower() in ('.jpg', '.jpeg', '.png', '.webp')
        tracks.insert(0, dict(id='selects', kind='visual', layers=[dict(id='under', sceneId='s', file=e['over']['file'], startFrame=0, durationFrames=n, objectFit='cover', **({} if still else {'sourceStartFrame': round(e['over'].get('start', 0)*30)}))]))
    return dict(version=1, project=dict(id='part-'+name, width=W, height=H, fps=30, durationFrames=n, background='#14140f'), scenes=[dict(id='s', startFrame=0, durationFrames=n)], tracks=tracks)


def tools(job): return dict(os.environ, NODE_PATH=str(modules), TEMP=str(job), TMP=str(job))


def tidy(work):
    """Remove a work folder. The browser may hold a file for a moment after it was closed."""
    for _ in range(40):
        shutil.rmtree(work, ignore_errors=True)
        if not Path(work).exists(): return
        time.sleep(.25)


def lettering(job):
    """The typefaces lie in the job already once it was staged. A sample may come before that."""
    import typefaces
    to = Path(job)/'assets/fonts'
    to.mkdir(parents=True, exist_ok=True)
    for src in [fonts/'georgia.ttf', fonts/'arialbd.ttf', *map(typefaces.path, typefaces.ALL)]:
        if not (to/src.name).exists(): shutil.copyfile(src, to/src.name)


def sample(job, name):
    job = Path(job).resolve()
    bad = problems(job, name)
    if bad: raise ValueError('\n'.join(bad))
    lettering(job)
    out = folder(job)/f'{name}-sample.mp4'
    out.unlink(missing_ok=True)
    with out.with_suffix('.log').open('w') as log: sections.render(alone(job, name), out, SCALE, job/'assets', tools(job), log, {}, chrome)
    return out


def frames(job, layer):
    """The part drawn by the real engine, one see-through picture for each frame. Made once and kept."""
    job = Path(job).resolve()
    p = dict(version=1, project=dict(id='part', width=round(layer['width']/4)*4, height=round(layer['height']/4)*4, fps=30, durationFrames=layer['durationFrames'], background='transparent'), scenes=[dict(id='s', startFrame=0, durationFrames=layer['durationFrames'])],
             tracks=[dict(id='motion', kind='graphics', layers=[dict({k: layer[k] for k in ('part', 'shape', 'durationFrames', 'width', 'height', *OWN) if k in layer}, id='part', sceneId='s', startFrame=0, x=0, y=0)])])
    to = folder(job)/'frames'/sections.key(p, job/'assets', SCALE, {})
    if not to.is_dir():
        lettering(job)
        work = folder(job)/('work-'+uuid.uuid4().hex[:8])
        (work/'out').mkdir(parents=True)
        try:
            piece = dict(name=layer['part'], timeline=p, out=str(work/'out'), frames=True)
            (work/'work.json').write_text(json.dumps(dict(assets=str(job/'assets'), chrome=str(chrome), scale=SCALE, parts={n: str(f) for n, f in code(p, job/'assets').items()}, pieces=[piece])), encoding='utf8')
            r = subprocess.run(['node', 'scripts/sections.cjs', str(work/'work.json')], cwd=root, env=tools(work.resolve()), capture_output=True, text=True, encoding='utf8', errors='replace', timeout=600)
            if r.returncode: raise ValueError(f"The part {layer['part']} could not be drawn: {r.stderr.strip()[:600]}")
            to.parent.mkdir(exist_ok=True)
            (work/'out').rename(to)
        finally: tidy(work)
    return sorted(to.glob('*.png'))


def picture(job, layer, at):
    from PIL import Image
    all_ = frames(job, layer)
    return Image.open(all_[min(max(0, at), len(all_)-1)]).convert('RGBA')


def judge(job, name, said, words):
    if not words.strip(): raise ValueError('Give their exact words with --words')
    if name not in listed(job): raise ValueError(f'{name} is not in parts/parts.json')
    if not (folder(job)/f'{name}-sample.mp4').is_file(): raise ValueError('They have not seen it yet. Make the sample first')
    all_ = read(folder(job)/'verdicts.json', {})
    all_[name] = dict(verdict=said, words=words.strip(), mark=mark(job, name), time=datetime.now(timezone.utc).isoformat())
    intake.save(folder(job)/'verdicts.json', all_)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('job', type=Path)
    for k in ('sample', 'keep', 'drop'): p.add_argument('--'+k)
    p.add_argument('--words', default='')
    a = p.parse_args()
    job = a.job.resolve()
    if a.sample: print(sample(job, a.sample))
    elif a.keep or a.drop:
        judge(job, a.keep or a.drop, 'keep' if a.keep else 'drop', a.words)
        print('Recorded')
    else:
        for n, e in listed(job).items():
            bad = problems(job, n)
            print(f"{n}: {e.get('what', '')}\n  "+('\n  '.join(bad) if bad else 'Inside the limits')+f"\n  {dict(keep='They kept it', drop='They dropped it').get(verdict(job, n) if not bad else None, 'They have not judged this version')}")
        if not listed(job): print('This job has no parts')


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'): sys.stdout.reconfigure(encoding='utf8')
    try: main()
    except (ValueError, OSError, subprocess.SubprocessError) as e: sys.exit(str(e))
