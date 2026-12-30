"""Finished parts of a film are kept, so a small change does not draw everything again.

The film is split only at plain cuts, where nothing on one side depends on the other. A part is reused when its layers,
clips, size and the drawing code are all the same as before. The sound is always made in one piece. The parts are then
joined without encoding the picture again, so a reused shot is an exact copy of the one already seen.
"""
import copy, hashlib, json, os, shutil, subprocess, uuid
from pathlib import Path
from runtime_paths import home, ff

root = Path(__file__).resolve().parents[1]
store = Path(os.environ.get('VIDEO_SECTIONS') or home/'workspace/sections')   # a test can use its own
_seen = {}


def digest(p):
    s = p.stat()
    k = (str(p), s.st_size, s.st_mtime_ns)
    if k not in _seen: _seen[k] = hashlib.sha256(p.read_bytes()).hexdigest()
    return _seen[k]


def split(t):
    """Frame ranges that can be drawn alone."""
    end = t['project']['durationFrames']
    cuts = {s['startFrame'] for s in t['scenes'][1:] if not s.get('cutEffect') and not s.get('transitionIn')}
    spans = [(s['startFrame'], s['startFrame']+s['durationFrames']) for s in t['scenes']]
    spans += [(l['startFrame'], l['startFrame']+l['durationFrames']) for tr in t['tracks'] if tr['kind'] != 'audio' for l in tr['layers']]
    for g in t.get('groups', []):
        own = [(l['startFrame'], l['startFrame']+l['durationFrames']) for tr in t['tracks'] for l in tr['layers'] if l.get('group') == g['id']]
        spans.append((min(a for a, _ in own), max(b for _, b in own)))
    cuts = sorted(c for c in cuts if 0 < c < end and not any(a < c < b for a, b in spans))
    return list(zip([0, *cuts], [*cuts, end]))


def part(t, a, b):
    """The film from frame a to b as a silent film of its own."""
    p = copy.deepcopy(t)
    if a: p['project'].pop('fadeIn', None)
    if b < t['project']['durationFrames']: p['project'].pop('fadeOut', None)
    p['project']['durationFrames'] = b-a
    p['scenes'] = [s for s in p['scenes'] if a <= s['startFrame'] < b]
    p['tracks'] = [dict(tr, layers=[l for l in tr['layers'] if a <= l['startFrame'] < b]) for tr in p['tracks'] if tr['kind'] != 'audio']
    if p.get('groups'): p['groups'] = [g for g in p['groups'] if any(l.get('group') == g['id'] for tr in p['tracks'] for l in tr['layers'])]
    for x in [*p['scenes'], *(l for tr in p['tracks'] for l in tr['layers'])]: x['startFrame'] -= a
    return p


def key(p, assets, scale, tools):
    files = sorted({l[k] for tr in p['tracks'] for l in tr['layers'] for k in ('file', 'cutout') if l.get(k)} | {f for tr in p['tracks'] for l in tr['layers'] for f in [*l.get('files', []), *([l['mask']['file']] if (l.get('mask') or {}).get('file') else [])]})
    import parts
    own = parts.code(p, assets)
    fonts = sorted(q for q in (assets/'fonts').glob('*') if q.is_file()) if own or any(tr['kind'] == 'text' and tr['layers'] or any((l.get('mask') or {}).get('text') for l in tr['layers']) for tr in p['tracks']) or any((g.get('mask') or {}).get('text') for g in p.get('groups', [])) else []
    look = dict(p, project={k: v for k, v in p['project'].items() if k != 'id'}, scenes=[{k: v for k, v in s.items() if k != 'reason'} for s in p['scenes']])
    made = [json.dumps(look, sort_keys=True), str(scale), json.dumps(tools, sort_keys=True), *(digest(assets/f) for f in files), *(digest(f) for f in fonts), *(digest(root/'engine'/n) for n in ('index.jsx', 'effects.jsx', 'masks.jsx')), digest(root/'scripts/sections.cjs'), *((digest(root/'engine/helpers.jsx'), *(n+digest(f) for n, f in own.items())) if own else ())]
    return hashlib.sha256('\n'.join(made).encode()).hexdigest()[:32]


def render(t, out, scale, assets, env, log, tools, chrome):
    """Draw what is missing, then join. Returns how much was reused."""
    import parts
    store.mkdir(parents=True, exist_ok=True)
    work = out.parent/('parts-'+uuid.uuid4().hex[:8])
    work.mkdir()
    try:
        pieces, files, new = [], [], 0
        for n, (a, b) in enumerate(split(t), 1):
            p = part(t, a, b)
            f = store/(key(p, assets, scale, tools)+'.mp4')
            files.append(f)
            if not f.exists() and f not in [Path(x['keep']) for x in pieces]:
                pieces.append(dict(name=f'part {n}', timeline=p, out=str(store/(uuid.uuid4().hex+'.part.mp4')), keep=str(f)))
                new += b-a
        sound = any(tr['kind'] == 'audio' and tr['layers'] for tr in t['tracks'])
        if sound:
            quiet = dict(t, tracks=[tr for tr in t['tracks'] if tr['kind'] == 'audio'])
            pieces.append(dict(name='sound', timeline=quiet, out=str(work/'sound.wav'), sound=True))
        if pieces:
            (work/'work.json').write_text(json.dumps(dict(assets=str(assets), chrome=str(chrome), scale=scale, pieces=pieces, parts={n: str(f) for n, f in parts.code(t, assets).items()})), encoding='utf8')
            subprocess.run(['node', 'scripts/sections.cjs', str(work/'work.json')], cwd=root, env=env, stdout=log, stderr=subprocess.STDOUT, check=True, timeout=900)
        (work/'list.txt').write_text(''.join(f"file '{f.as_posix()}'\n" for f in files), encoding='utf8')
        extra = ['-i', str(work/'sound.wav'), '-map', '0:v', '-map', '1:a', '-c:a', 'aac', '-b:a', '320k'] if sound else []
        subprocess.run([str(ff), '-y', '-v', 'error', '-f', 'concat', '-safe', '0', '-i', str(work/'list.txt'), *extra, '-c:v', 'copy', '-video_track_timescale', '90000', '-movflags', '+faststart', str(out)], stdout=log, stderr=subprocess.STDOUT, check=True)
        for f in files: os.utime(f)   # last used, for the storage list
        total = t['project']['durationFrames']
        told = dict(parts=len(files), framesDrawn=new, framesReused=total-new)
        log.write(json.dumps(told)+'\n')
        return told
    finally:
        shutil.rmtree(work, ignore_errors=True)
