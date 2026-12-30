"""The sound designer. Runs on a job that has a plan.json, before its storyboard is shown.

  python scripts/sfx.py JOB --moments                 1 find every moment that could use a sound, from the plan itself
  python scripts/sfx.py JOB --search                  2 look for free sounds on Openverse. Lists them, downloads nothing
  python scripts/sfx.py JOB --fetch --words "..."     2 download the listed candidates, after the person agreed
  python scripts/sfx.py JOB --make ID "a soft pop"    3 make a new sound with Earshot, when none of the found ones is good
  python scripts/sfx.py JOB --listen                  3 let Earshot hear every candidate
  python scripts/sfx.py JOB --place                   4 put the picked sounds into plan.json, below the voice
  python scripts/sfx.py JOB --check                   5 after the preview: is each sound on its frame, and under the voice?
  python scripts/sfx.py JOB --report                  6 every sound with its source and licence, and what was left empty
  python scripts/sfx.py JOB --skip "why"              this film needs no chosen sounds. The storyboard shows the reason
  python scripts/sfx.py --tools                       what is connected

The controller shows no storyboard until --place or --skip has been run and still fits the plan.

Decisions are kept in understanding/sfx.json. For each moment Claude may change search, want, strength, align (hit or peak),
long, gain (dB the creator asked for, such as -5 for quieter), use with why, and writes pick. keep: true leaves the sound the plan already has.

Three limits keep a film from sounding busy or repetitive: how many sounds in all, how many of one sort, and no sound that one of
the last films used. more in sfx.json (the person's own words asking for more) lifts the first two. again on a moment (a reason)
allows a sound from a recent film.

Openverse needs no key and allows 10 searches a day without one, so moments share searches and answers are kept.
Nothing is picked unheard: --place refuses a sound that Earshot has not judged. Earshot runs on this computer.
"""
import argparse, collections, hashlib, json, math, os, re, subprocess, sys, time, urllib.error, urllib.parse, urllib.request, wave
from pathlib import Path
import numpy as np
import intake
from overlays import SOUNDS
from runtime_paths import ff, home, root

HZ, FPS = 48000, 30
API = 'https://api.openverse.org/v1/audio/'
AGENT = 'video-editor-sfx/1.0'
LICENCES = {'cc0': 'CC0', 'pdm': 'Public domain', 'by': 'CC BY'}      # may be cut, mixed and used in paid work. CC BY needs a credit
LIBRARY = home/'workspace/sfx'
GAP = 15                # frames. Two sounds closer than half a second: only the stronger one stays
MOST, LONG, REACH = 2., 10., 5.    # seconds: a normal effect, a moment that needs longer, the longest file worth trimming
BIGGEST = 5_000_000     # bytes
EACH = 3                # candidates for a moment
UNDER, QUIET = 6., 3.   # dB below the voice, and further below while somebody speaks
EVERY = 1.5             # seconds of film for each sound, on average
LATELY = 5              # films whose sounds are not used again
SORTS = (('whoosh', r'whoosh|swoosh|swish|swipe|wind|rush of air'), ('impact', r'impact|thud|thump|boom|hit\b|punch|slam|drum'), ('click', r'click|key press|keyboard|typing|shutter|switch|tap\b|tick'), ('pop', r'pop\b|bubble|plop'), ('paper', r'paper|page|pencil|pen\b|marker|writing'))
STEP = {3: 0., 2: -2., 1: -4.}
GOOD = ('strong', 'plausible')
MUSIC = .35             # Earshot's chance of music in a clip. Measured on ten films' clips: songs in the background .38 to .67, one missed at .20
FAR = 15                # dB. Music this far under other music is not noticed
FAINT = 1.              # dB. A sound that rises less than this out of the film may be lost. True of both sounds lost in the refused film, and of one in 15 in two approved films

# what happens: words to search with, what Earshot should hear (it knows these words, tried 2026-12-26), how strong it is, and which part of the sound meets the frame
KINDS = {
    'big': ('low impact', 'a punchy impact hit', 3, 'hit'),
    'text': ('soft pop', 'a bubble pop', 2, 'hit'),
    'word': ('soft click', 'a soft key press', 1, 'hit'),
    'write': ('pencil writing', 'a pencil writing on paper', 2, 'hit'),
    'draw': ('marker stroke', 'a pencil writing on paper', 2, 'hit'),
    'card': ('paper slide', 'a page being turned', 2, 'hit'),
    'image': ('camera shutter', 'a camera shutter click', 2, 'hit'),
    'whip': ('whoosh short', 'a fast whoosh', 3, 'peak'),
    'zoom': ('whoosh deep', 'a deep whoosh', 3, 'peak'),
    'flash': ('camera flash', 'a camera flash firing', 2, 'peak'),
    'leak': ('soft whoosh', 'a gust of wind rushing past', 1, 'peak'),
    'object': ('swish', 'a fast whoosh', 2, 'peak'),
    'wipe': ('swipe', 'a fast whoosh', 2, 'peak'),
    'brush': ('paint brush stroke', 'a brush painting on canvas', 2, 'hit'),
}
BUILT = {'swoosh.wav': 'whip', 'impact.wav': 'big', 'click.wav': 'word', 'pop.wav': 'text', 'glitch.wav': None, 'slash.wav': None}


def read(p): return json.loads(p.read_text(encoding='utf-8-sig'))
def clock(f): return f'{int(f/FPS//60)}:{f/FPS % 60:05.2f}'
def db(v): return 20*math.log10(max(float(v), 1e-9))


# Step 1: the moments

def moments(plan):
    """Every place where something arrives, with the sounds the plan already has there."""
    d, out = plan['decisions'], []
    def add(id, frame, scene, kind, what):
        search, want, strength, align = KINDS[kind]
        out.append(dict(id=id, frame=frame, at=clock(frame), scene=scene, what=what, kind=kind, strength=strength, search=search, want=want, align=align, now=[], use=True))
    for l in d.get('type', []):
        if l['id'].startswith(('caption-', 'round-')): continue        # the voice carries captions, and a travelling line is one event
        add('text:'+l['id'], l['startFrame'], l['sceneId'], 'big' if l.get('behind') else 'word' if l['id'].startswith('word-') else 'text', f'"{l["text"]}" appears')
        kin = [x for x in d['type'] if x['id'].startswith('word-') and x['id'].rsplit('-', 1)[0] == l['id'].rsplit('-', 1)[0]]
        ink = collections.Counter(x.get('color') for x in kin).most_common(1)
        if l['id'].startswith('word-') and (l.get('font') == 'italic' or len(kin) > 2 and l.get('color') != ink[0][0]): out[-1]['strength'] = 2        # the word that is stressed
    for l in [*d.get('motion', []), *d.get('layout', [])]:
        shape = l.get('shape')
        if shape == 'part':
            add('graphic:'+l['id'], l['startFrame'], l['sceneId'], 'image', f"the animation {l['part']} begins")
            continue
        kind = 'write' if shape == 'pen' and l.get('text') else 'draw' if l.get('entrance', {}).get('preset') == 'draw' else 'card' if shape in ('card', 'paint', 'circle') else 'draw' if shape else 'image'
        add('graphic:'+l['id'], l['startFrame'], l['sceneId'], kind, f"{'a drawn line' if shape == 'pen' and not l.get('text') else 'handwriting' if shape == 'pen' else shape or l.get('file')} appears")
    starts = {s['id']: s['startFrame'] for s in d['board']}
    for j in d.get('joins', []):
        kind = j.get('type')
        if kind not in KINDS: continue        # a dissolve, a fade and a matched cut are meant to pass unnoticed
        add('join:'+j['sceneId'], starts[j['sceneId']]+j.get('overlapFrames', 0)//2, j['sceneId'], kind, f'{kind} into {j["sceneId"]}')
    for l in d.get('mix', []):
        if l.get('file') not in BUILT: continue
        near = min(out, key=lambda m: (abs(m['frame']-l['startFrame']), -m['strength']), default=None)
        if near and abs(near['frame']-l['startFrame']) <= 9: near['now'].append(l['id'])
        else:
            add('sound:'+l['id'], l['startFrame'], l['sceneId'], BUILT[l['file']] or 'text', f"{l['file'][:-4]} already in the plan")
            if l['file'] == 'glitch.wav': out[-1].update(search='glitch short', want='a short digital glitch')
            if l['file'] == 'slash.wav': out[-1].update(search='sword slash', want='a sword slash')
            out[-1]['strength'] = min(2, out[-1]['strength'])
            out[-1]['now'].append(l['id'])
    for m in out:
        if m['kind'] == 'word' and m['strength'] == 1 and not m['now'] and m['id'].startswith('text:'): m.update(use=False, why='an ordinary word, which the voice already carries')
    return space(sorted(out, key=lambda m: m['frame']))


def space(ms):
    """The strongest moments stay, and whatever lies within half a second of one gives way."""
    stay = []
    for m in sorted((m for m in ms if m['use']), key=lambda m: (-m['strength'], m['frame'])):
        near = next((s for s in stay if abs(s['frame']-m['frame']) < GAP), None)
        if near: m.update(use=False, why=f"less than half a second from {near['id']}, which is stronger")
        else: stay.append(m)
    return ms


def sort(m):
    """What a listener would call it. Four different recordings of a key press still sound like the same thing four times."""
    return next((name for name, said in SORTS if re.search(said, m['want'].lower())), m['want'].lower())


def most(seconds):
    """How many sounds a film of this length carries, and how many of one sort."""
    return max(3, round(seconds/EVERY)), 3+max(0, math.ceil((seconds-15)/10))


def limit(ms, seconds):
    """The weakest moment of whatever is too many gives way, and of equals the one that stands closest between two others."""
    total, each = most(seconds)
    while True:
        live = sorted((m for m in ms if m['use']), key=lambda m: m['frame'])
        full = [k for k in dict.fromkeys(map(sort, live)) if sum(sort(m) == k for m in live) > each]
        if not full and len(live) <= total: return ms
        near = [m for m in live if not full or sort(m) in full]
        free = [m for m in near if not (m.get('mine') or m.get('keep') or m.get('added'))]
        if not free: return ms        # only what was decided by hand is left, and place() says so
        def room(m):       # from the sound before it to the one after. The first and the last have open space beside them
            i = near.index(m)
            return near[i+1]['frame']-near[i-1]['frame'] if 0 < i < len(near)-1 else 1e9
        m = min(free, key=lambda m: (m['strength'], room(m), m['frame']))
        m.update(use=False, why=f"one {sort(m)} sound too many: {each} of a sort are enough for this length" if full else f'one sound too many: {total} are enough for this length')


def root_of(job):
    """The first version of a film. Its revisions are the same film."""
    seen = set()
    while (job/'revision.json').exists() and job not in seen:
        seen.add(job)
        job = Path(read(job/'revision.json')['parent'])
    return job


def recent(job, jobs=None):
    """Sounds in the last films that were approved, by Openverse id and by file, and the film each was in."""
    films, own = {}, root_of(job)
    for p in (jobs or home/'workspace/jobs').glob('*/v*/approvals.json'):
        if (p.parent/'plan.json').exists() and 'preview' in read(p):
            r = root_of(p.parent)
            if r != own: films.setdefault(r, []).append((read(p)['preview'].get('time', ''), p.parent))
    lib, out = index(), {}
    for versions in sorted(films.values(), key=max, reverse=True)[:LATELY]:
        for _, j in versions:
            for l in read(j/'plan.json')['decisions'].get('mix', []):
                f = str(l.get('file'))
                if f in lib and l['id'].startswith('sfx-'):
                    for k in (f, lib[f]['id']): out.setdefault(k, j.parent.name)
    return out


def landed(plan, data):
    """The frame each placed sound meets now, by moment. A revision moves sounds together with their shots."""
    mix, lib = {l['id']: l for l in plan['decisions'].get('mix', [])}, index()
    return {q['moment']: (l['startFrame']+lib[l['file']]['sync']-l.get('sourceStartFrame', 0), l['sceneId'])
            for q in data.get('placed', []) for l in [mix.get(q['layer'])] if l and l['file'] == q['file'] and l['file'] in lib}


def waiting(job, plan):
    """Why the storyboard cannot be shown yet, or None when the sounds of this very plan are decided."""
    p = job/'understanding/sfx.json'
    data = read(p) if p.exists() else {}
    if str(data.get('skipped') or '').strip(): return None
    if 'placed' not in data: return 'Sound effects have not been decided for this film'
    now, was, on = {m['id']: m for m in moments(plan)}, {m['id']: m for m in data['moments']}, landed(plan, data)
    kept = {i for m in was.values() if m.get('keep') for i in m['now']}
    odd = [f'{i} is new' for i in now if i not in was]
    odd += [f"{l['id']} is a built-in sound that was not decided" for l in plan['decisions'].get('mix', []) if l.get('file') in BUILT and l['id'] not in kept]
    for q in data['placed']:
        i = q['moment']
        if i in on and not was.get(i, {}).get('added') and not i.startswith('sound:') and (i not in now or now[i]['frame'] != on[i][0]): odd.append(f'the sound for {i} is no longer on its moment')
        elif i in now and i not in on: odd.append(f'the sound for {i} is missing from the plan')
    return 'The plan changed after its sounds were decided: '+'; '.join(odd) if odd else None


def skip(job, why):
    """No chosen sounds in this film. Sounds placed earlier leave the plan."""
    if not why.strip(): raise ValueError('Say why this film needs no sound effects')
    p, plan = job/'understanding/sfx.json', read(job/'plan.json')
    d = plan['decisions']
    mix, told = [l for l in d['mix'] if not l['id'].startswith('sfx-')], [t for t in d['treatment'] if 'soundEffects' not in t]
    if (mix, told) != (d['mix'], d['treatment']):
        d.update(mix=mix, treatment=told)
        intake.save(job/'plan.json', plan)
    p.parent.mkdir(exist_ok=True)
    data = read(p) if p.exists() else {}
    data.pop('placed', None)
    intake.save(p, dict(data, skipped=why.strip()))


def start(job):
    """understanding/sfx.json. Earlier decisions stay with the moments they were made for."""
    p = job/'understanding/sfx.json'
    p.parent.mkdir(exist_ok=True)
    old = read(p) if p.exists() else {}
    was = {m['id']: m for m in old.get('moments', [])}
    plan = read(job/'plan.json')
    new = moments(plan)
    for m in new:
        o = was.get(m['id'], {})
        for k in ('search', 'want', 'strength', 'align', 'gain', 'long', 'again', 'keep', 'candidates', 'pick', 'pickWhy'):
            if k in o: m[k] = o[k]
        if o.get('mine'): m.update(use=o['use'], why=o.get('why'), mine=True)
    # A click or a key word Claude saw in the pictures, and a built-in sound that a chosen one replaced. Both follow their shot.
    on = landed(plan, old)
    for m in old.get('moments', []):
        if m['id'] in {x['id'] for x in new} or not (m.get('added') or m['id'].startswith('sound:') and m['id'] in on): continue
        if m['id'] in on: m.update(frame=on[m['id']][0], at=clock(on[m['id']][0]), scene=on[m['id']][1])
        new.append(m)
    new = sorted(new, key=lambda m: m['frame'])
    if not str(old.get('more') or '').strip(): limit(new, plan['project']['durationFrames']/FPS)
    intake.save(p, dict(old, moments=new, lately=recent(job)))
    return new


# Step 2: free sounds from Openverse

def ask(words, get=None):
    """One search. The answer is kept, because only ten a day are free. Wikimedia is left out: it is mostly people reading words aloud."""
    p = LIBRARY/'searches.json'
    kept = read(p) if p.exists() else {}
    key = ' '.join(words.lower().split())
    if key in kept: return kept[key]['found']
    url = API+'?'+urllib.parse.urlencode(dict(q=key, license=','.join(LICENCES), length='shortest', page_size=20))
    try: data = json.loads((get or fetch)(url, 2_000_000))
    except urllib.error.HTTPError as e:
        if e.code in (401, 429): raise ValueError('Openverse allows 10 searches a day without an account, and they are used up. Share search words between moments, or go on tomorrow. Answers so far are kept') from None
        raise ValueError(f'Openverse answered with error {e.code}') from None
    except (urllib.error.URLError, TimeoutError) as e: raise ValueError(f'Openverse cannot be reached: {e}') from None
    found = [dict(id=r['id'], title=(r.get('title') or 'untitled').strip(), by=r.get('creator') or 'unknown', byUrl=r.get('creator_url'), licence=r['license'], version=r.get('license_version'),
                  licenceUrl=r.get('license_url'), page=r.get('foreign_landing_url'), url=r['url'], seconds=round((r.get('duration') or 0)/1000, 2), bytes=r.get('filesize') or 0, source=r.get('source'))
             for r in data.get('results', []) if r.get('license') in LICENCES and not r.get('mature') and r.get('source') != 'wikimedia_audio' and str(r.get('url', '')).startswith('https://')]
    LIBRARY.mkdir(parents=True, exist_ok=True)
    intake.save(p, dict(kept, **{key: dict(day=time.strftime('%Y-%m-%d'), found=found)}))
    return found


def fetch(url, most):
    """The bytes at an https address, never more than most."""
    class Safe(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, to):
            if not to.startswith('https://'): raise ValueError('The address leads away from a secure connection')
            return super().redirect_request(req, fp, code, msg, headers, to)
    if not url.startswith('https://'): raise ValueError('Only secure addresses are used')
    with urllib.request.build_opener(Safe).open(urllib.request.Request(url, headers={'User-Agent': AGENT}), timeout=40) as r: raw = r.read(most+1)
    if len(raw) > most: raise ValueError('The file is larger than expected')
    return raw


def search(data, get=None):
    """Three candidates for each moment. Moments that share a search get different sounds while there are enough."""
    groups, known = {}, data.setdefault('found', {})
    for m in data['moments']:
        if m['use'] and not m.get('keep') and not m.get('pick'): groups.setdefault((' '.join(m['search'].lower().split()), bool(m.get('long'))), []).append(m)
    for (words, long), ms in groups.items():
        most = LONG if long else REACH
        usable = lambda q: [f for f in ask(q, get) if .03 < f['seconds'] <= most and f['bytes'] <= BIGGEST]
        fits = usable(words)
        if len(fits) < EACH and ' ' in words:       # every word has to match, so one word fewer finds more
            fits += [f for f in usable(words.rsplit(' ', 1)[0]) if f['id'] not in {x['id'] for x in fits}]
        # Sounds the last films did not use first, then short ones, and in Openverse's order otherwise.
        fits.sort(key=lambda f: (f['id'] in data.get('lately', {}), f['seconds'] > (LONG if long else MOST)))
        for i, m in enumerate(ms):
            made = [c for c in m.get('candidates', []) if c.startswith('made-')]
            take = [fits[(i*EACH+k) % len(fits)] for k in range(min(EACH, len(fits)))]
            m['candidates'] = list(dict.fromkeys(f['id'] for f in take))+made
            for f in take: known[f['id']] = f
    return data


# A sound in the library: trimmed, measured and ready to place

def pcm(src, rate=HZ, channels=2):
    r = subprocess.run([str(ff), '-v', 'error', '-i', str(src), '-vn', '-ac', str(channels), '-ar', str(rate), '-f', 'f32le', '-'], capture_output=True)
    if r.returncode: raise ValueError(f'{Path(src).name} cannot be read as sound')
    return np.frombuffer(r.stdout, '<f4').reshape(-1, channels).astype(float)


def levels(x, seconds=.005):
    """Loudness of short steps, as amplitude."""
    n = max(1, int(seconds*HZ))
    x = x[:max(1, len(x)//n)*n] if len(x) >= n else np.pad(x, ((0, n-len(x)), (0, 0)))
    return np.sqrt((x**2).reshape(-1, n*x.shape[1]).mean(1))


def tidy(x, align='hit', long=False, cut=False):
    """Cut silence off both ends and put the moment that must meet the picture exactly on a frame."""
    e = levels(x)
    top = e.max()
    if top < 1e-4: raise ValueError('silent')
    peak = int(e.argmax())
    loud = np.flatnonzero(e > top*10**(-45/20))
    a, b = max(0, int(loud[0])*240-480), min(len(x), (int(loud[-1])+1)*240+2400)
    hit = int(np.flatnonzero(e > top*10**(-12/20))[0]) if align == 'hit' else peak
    y, at = x[a:b], hit*240-a
    most = int((LONG if long else MOST)*HZ)
    if cut and at < most < len(y):       # a made sound is faded out in time, not refused
        y = y[:most].copy()
        y[-HZ//5:] *= np.linspace(1, 0, HZ//5)[:, None]
    if len(y)/HZ > (LONG if long else MOST)+.05: raise ValueError(f'too long: {len(y)/HZ:.1f} s of sound')
    frame = HZ//FPS
    y = np.pad(y, ((-at % frame, 0), (0, 0)))
    y = np.pad(y, ((0, -len(y) % frame), (0, 0)))
    n = min(480, len(y)//4)
    y[-n:] *= np.linspace(1, 0, n)[:, None]
    flat = np.abs(x).max(1) >= .999
    held = max((len(r) for r in ''.join('1' if v else ' ' for v in flat).split()), default=0) if flat.any() else 0
    floor = db(np.percentile(levels(y, .01), 5))-db(top)
    y = y*(.8/max(np.abs(y).max(), 1e-9))       # quiet recordings are brought up, so the mix can always reach the level it wants
    return y, dict(sync=(at+(-at % frame))//frame, frames=len(y)//frame, loud=round(db(levels(y, .05).max()), 1), peak=round(float(np.abs(y).max()), 3), clipped=bool(held >= 4), noise=round(floor, 1))


def index():
    p = LIBRARY/'library.json'
    return read(p) if p.exists() else {}


def store(src, align, long, facts):
    """A finished sound in the library, under a name made from what is in it."""
    y, measured = tidy(pcm(src), align, long, facts['origin'] == 'made')
    raw = (np.clip(y, -1, 1)*32767).round().astype('<i2').tobytes()
    name = 'sfx-'+hashlib.sha256(raw).hexdigest()[:12]+'.wav'
    LIBRARY.mkdir(parents=True, exist_ok=True)
    part = LIBRARY/(name+'.part')
    with wave.open(str(part), 'wb') as w:
        w.setparams((2, 2, HZ, 0, 'NONE', 'NONE'))
        w.writeframes(raw)
    part.replace(LIBRARY/name)
    entry = dict(facts, **measured, sha256=intake.digest(LIBRARY/name))
    intake.save(LIBRARY/'library.json', dict(index(), **{name: entry}))
    return name


def wanted(data):
    """Candidates still to be downloaded, each with the moment that settles how it is cut."""
    out = {}
    for m in data['moments']:
        if m['use'] and not m.get('keep'):
            for c in m.get('candidates', []):
                if c in data.get('found', {}) and slot(m, c) not in data.get('ready', {}): out.setdefault(slot(m, c), (m, data['found'][c]))
    return out


def slot(m, c): return f"{c}/{m['align']}{'/long' if m.get('long') else ''}"


def download(data, get=None):
    ready = data.setdefault('ready', {})
    LIBRARY.mkdir(parents=True, exist_ok=True)
    for key, (m, f) in wanted(data).items():
        part = LIBRARY/('.'+hashlib.sha256(key.encode()).hexdigest()[:12]+'.part')
        try:
            part.write_bytes((get or fetch)(f['url'], BIGGEST))
            ready[key] = dict(file=store(part, m['align'], m.get('long'), dict({k: f[k] for k in ('id', 'title', 'by', 'byUrl', 'licence', 'version', 'licenceUrl', 'page', 'source')}, origin='Openverse')))
        except ValueError as e: ready[key] = dict(refused=str(e))
        except OSError as e: print(f"{f['title']} could not be downloaded, and can be tried again: {e}")
        finally: part.unlink(missing_ok=True)
    return data


# Step 3: listening. Earshot lives in its own Python, so its large packages never meet the editor's.

def ears():
    own = Path.home()/'.cache/earshot/venv'
    for p in (Path(os.environ['REEL_EARSHOT']) if os.environ.get('REEL_EARSHOT') else None, own/'Scripts/python.exe', own/'bin/python'):
        if p and p.is_file(): return p
    return None


HEAR = r"""
import json, sys
from earshot import api
out = {}
for key, path, want in json.load(open(sys.argv[1], encoding='utf8')):
    try:
        m, r = api.match(path, want), api.realness(path)
        out[key] = dict(want=want, z=round(float(m['z']), 2), verdict=m['verdict'], closest=[x['term'] for x in m.get('closest_vocab', [])][:3], real=round(float(r['p_real']), 2), sounds=r['verdict'])
    except Exception as e: out[key] = dict(want=want, error=f'{type(e).__name__}: {e}'[:300])
json.dump(out, open(sys.argv[2], 'w', encoding='utf8'))
"""
MAKE = r"""
import sys
from earshot import api
api.make(sys.argv[1], sys.argv[2], seed=int(sys.argv[3]))
"""
CLIPS = r"""
import json, sys
from earshot import api
out = {}
for key, path in json.load(open(sys.argv[1], encoding='utf8')):
    try:
        tags = api.describe(path)['audioset']
        out[key] = {x['label']: round(float(x['p']), 2) for x in tags} if tags and isinstance(tags[0], dict) else {k: round(float(v), 2) for k, v in tags}
    except Exception as e: out[key] = dict(error=f'{type(e).__name__}: {e}'[:300])
json.dump(out, open(sys.argv[2], 'w', encoding='utf8'))
"""
FILM = r"""
import json, sys
from earshot import api
r = api.timeline(sys.argv[1], cues=json.load(open(sys.argv[2], encoding='utf8')))
json.dump(r, open(sys.argv[3], 'w', encoding='utf8'), default=str)
"""


def earshot(code, *args, seconds=3600):
    p = ears()
    if not p: raise ValueError('Earshot is not connected, and no sound may be picked unheard. python scripts/install.py lists it as hearing. Ask the person first')
    # It looks for FFmpeg on the PATH, and the editor's own copy is elsewhere.
    # Offline, so a missing model is an error and never a download nobody agreed to.
    r = subprocess.run([str(p), '-I', '-c', code, *map(str, args)], capture_output=True, text=True, encoding='utf8', errors='replace', timeout=seconds, env=dict(os.environ, PATH=str(ff.parent)+os.pathsep+os.environ.get('PATH', ''), EARSHOT_OFFLINE='1', PYTHONUTF8='1'))
    if r.returncode and ('Application Control' in r.stderr or 'WinError 4551' in r.stderr):
        raise ValueError('Windows Smart App Control refused a file of Earshot. Nothing is broken and nothing needs installing again. Its answer changes with time: try again later. Only the person may change that Windows setting')
    if r.returncode: raise ValueError('Earshot stopped: '+(r.stderr.strip().splitlines() or ['no reason given'])[-1][:400])


def listen(job, data, hear=None):
    """Earshot judges every candidate against the words of its moment."""
    todo, heard = [], data.setdefault('heard', {})
    for m in data['moments']:
        for c in m.get('candidates', []) if m['use'] and not m.get('keep') else []:
            r, key = data.get('ready', {}).get(slot(m, c), {}), f"{m['id']}|{c}"
            if r.get('file') and heard.get(key, {}).get('want') != m['want'] or heard.get(key, {}).get('error'): todo.append([key, str(LIBRARY/r['file']), m['want']])
    if not todo: return data
    a, b = job/'understanding/sfx-ask.json', job/'understanding/sfx-heard.json'
    intake.save(a, todo)
    try:
        (hear or (lambda x, y: earshot(HEAR, x, y)))(a, b)
        heard.update(read(b))
    finally:
        for p in (a, b): p.unlink(missing_ok=True)
    return data


def make(job, data, id, words, render=None):
    """A new sound from words, with Earshot's own catalogue. It has to be heard like the others."""
    m = next((m for m in data['moments'] if m['id'] == id), None)
    if not m: raise ValueError(f'There is no moment {id}')
    n = sum(c.startswith('made-') for c in m.get('candidates', []))
    c = f"made-{hashlib.sha256((id+words+str(n)).encode()).hexdigest()[:10]}"
    raw = job/f'understanding/{c}.wav'
    try:
        (render or (lambda w, p, seed: earshot(MAKE, w, p, seed)))(words, raw, n)
        data.setdefault('ready', {})[slot(m, c)] = dict(file=store(raw, m['align'], m.get('long'), dict(id=c, title=words, by='Earshot', licence='made', origin='made', page=None)))
    finally: raw.unlink(missing_ok=True)
    m.setdefault('candidates', []).append(c)
    return c


def doubts(sound, heard):
    """Why a sound should not be used. Empty when it may be."""
    if not heard or heard.get('error'): return ['nobody has heard it: run --listen']
    out = []
    if heard['verdict'] not in GOOD: out.append(f"does not sound like \"{heard['want']}\" ({heard['verdict']}, nearer to {', '.join(heard.get('closest', [])[:2]) or 'nothing known'})")
    if 'synthesized' in heard.get('sounds', ''): out.append('sounds cheap or computer made')
    if sound['clipped']: out.append('distorted at its loudest')
    if sound['noise'] > -20: out.append('noise or a hum runs under all of it')
    return out


# Step 4: place and mix

def spoken(plan, heard):
    """Film frames in which somebody speaks, and the layers that carry the words."""
    names = {e['name']: e['file'] for e in plan.get('voice', [])}
    clips, talk, own = (heard or {}).get('clips') or {}, set(), []
    for l in plan['decisions'].get('mix', []):
        said = (clips.get(names.get(l.get('file'), l.get('file'))) or {}).get('words') or []
        first, end = l.get('sourceStartFrame', 0), l.get('sourceStartFrame', 0)+l['durationFrames']
        now = [(max(first, round(w['start']*FPS)), min(end, round(w['end']*FPS))) for w in said if w.get('sure', 1) >= .55]
        now = [(a, b) for a, b in now if b > a]
        if now: own.append((l, now))
        for a, b in now: talk |= set(range(l['startFrame']+a-first, l['startFrame']+b-first))
    return talk, own


def bed(plan, heard, media, sound=pcm):
    """Loudness of the voice over the whole film, and of everything else around a frame, in dB."""
    talk, own = spoken(plan, heard)
    raised, cache = {e['name']: e for e in plan.get('voice', [])}, {}
    def steps(file):
        if file not in cache:
            src = media/file
            cache[file] = levels(sound(src), 1/FPS) if src.is_file() else None
        return cache[file]
    said = []
    for l, parts in own:
        e = raised.get(l['file'])
        s = steps(l['file'])
        if s is None and e:        # not made yet: the clip itself, at the loudness it will be brought to
            s = steps(e['file'])
            if s is not None:
                part = np.concatenate([s[int(a*FPS):int(b*FPS)] for a, b in e['ranges']])
                s = s*10**((e['target']-db(np.sqrt((part**2).mean())))/20)
        if s is not None: said += [v*l.get('volume', 1) for a, b in parts for v in s[a:b]]
    voice = db(np.percentile(said, 60)) if said else None
    def around(f):
        from storyboard import value
        power = 0
        for l in plan['decisions'].get('mix', []):
            if l.get('file') in BUILT or l['id'].startswith('sfx-'): continue
            s = steps(l['file'])
            if s is None: continue
            got = [(s[q]*value(l.get('keyframes', {}).get('volume'), o, l.get('volume', 1)))**2 for o in range(f-15-l['startFrame'], f+16-l['startFrame'])
                   if 0 <= o < l['durationFrames'] and (q := o+l.get('sourceStartFrame', 0)) < len(s)]
            if got: power += np.percentile(got, 75)
        return db(math.sqrt(power)) if power else None
    return voice, talk, around


def place(plan, data, heard, media, sound=pcm):
    """The plan with the picked sounds in it. Raises with every reason at once when something is not settled."""
    bad, picked, lib, ms = [], [], index(), sorted(data['moments'], key=lambda m: m['frame'])
    total = plan['project']['durationFrames']
    for m in ms:
        if m.get('keep'): continue
        if not m['use']:
            if not str(m.get('why') or '').strip(): bad.append(f"{m['id']}: say in why it stays empty")
            continue
        c = m.get('pick')
        if not c: bad.append(f"{m['id']}: pick a candidate, make one, or set use to false and say why"); continue
        name = data.get('ready', {}).get(slot(m, c), {}).get('file')
        if c not in m.get('candidates', []) or name not in lib: bad.append(f"{m['id']}: {c} is not a sound that is here"); continue
        judged = data.get('heard', {}).get(f"{m['id']}|{c}")
        if judged and judged.get('want') != m['want']: judged = None        # judged for other words
        wrong = doubts(lib[name], judged)
        # What was heard can be overruled with a reason. Not having listened cannot.
        if wrong and (not judged or judged.get('error') or not str(m.get('pickWhy') or '').strip()): bad.append(f"{m['id']}: {'; '.join(wrong)}. Pick another, make one, or answer in pickWhy" if judged else f"{m['id']}: {wrong[0]}")
        picked.append((m, name))
    live = sorted([m for m, _ in picked]+[m for m in ms if m.get('keep')], key=lambda m: m['frame'])
    bad += [f"{a['id']} and {b['id']} are less than half a second apart. Keep the stronger one" for a, b in zip(live, live[1:]) if b['frame']-a['frame'] < GAP]
    bad += [f"{a[0]['id']} and {b[0]['id']} use the same sound one after the other" for a, b in zip(picked, picked[1:]) if a[1] == b[1]]
    if not str(data.get('more') or '').strip():
        enough, each = most(total/FPS)
        sorts = [sort(m) for m in live]
        if len(live) > enough: bad.append(f'{len(live)} sounds are too many for this length. {enough} are enough: set use to false on the weakest, or put the words of the person who asked for more in more')
        bad += [f'{sorts.count(k)} {k} sounds are too many for this length. {each} are enough' for k in dict.fromkeys(sorts) if sorts.count(k) > each]
    bad += [f"{m['id']}: {lib[n]['title']} was in one of the last films. Pick another, or say in again why this film needs it" for m, n in picked if (n in data.get('lately', {}) or lib[n]['id'] in data.get('lately', {})) and not str(m.get('again') or '').strip()]
    count = [n for _, n in picked]
    bad += [f'{n} is used {count.count(n)} times. Vary the sounds' for n in dict.fromkeys(count) if count.count(n) > 2]
    if bad: raise ValueError('\n'.join(bad))
    d = plan['decisions']
    gone = {i for m in ms if not m.get('keep') for i in m['now']}
    d['mix'] = [l for l in d['mix'] if l['id'] not in gone and not l['id'].startswith('sfx-')]
    voice, talk, around = bed(plan, heard, media, sound)
    placed = []
    for n, (m, name) in enumerate(picked, 1):
        s = lib[name]
        first = m['frame']-s['sync']
        skip = max(0, -first)
        a, length = max(0, first), min(s['frames']-skip, total-max(0, first))
        over = any(f in talk for f in range(a, a+length))
        near = around(m['frame'])
        aim = (voice-UNDER-(QUIET if over else 0) if voice is not None else near-3 if near is not None else -20)+STEP[m['strength']]+m.get('gain', 0)
        aim = min(aim, -12)
        volume = round(min(1, max(.02, 10**((aim-s['loud'])/20))), 3)
        d['mix'].append(dict(id=f'sfx-{n}', sceneId=m['scene'], file=name, startFrame=a, durationFrames=length, volume=volume, **({'sourceStartFrame': skip} if skip else {})))
        placed.append(dict(layer=f'sfx-{n}', moment=m['id'], frame=m['frame'], at=m['at'], what=m['what'], file=name, title=short(s['title']), by=s['by'], origin=s['origin'], licence=licence(s), page=s.get('page'), level=round(s['loud']+db(volume), 1), voice=round(voice, 1) if voice is not None else None, underSpeech=over))
    data['placed'] = placed
    data.pop('skipped', None)
    data['voice'] = voice
    d['treatment'] = [t for t in d['treatment'] if 'soundEffects' not in t]+[dict(soundEffects=dict(placed=placed, empty=[dict(at=m['at'], what=m['what'], why=m['why']) for m in ms if not m['use'] and not m.get('keep')]))]
    return plan


def short(title):
    """A file name as a person would say it. The credit keeps the whole one."""
    t = re.sub(r'\.(wav|mp3|flac|ogg|aiff?)$', '', title, flags=re.I).split(', ')[-1]
    t = ' '.join(re.sub(r'\d+k?hz.*$', '', t.replace('_', ' '), flags=re.I).split())
    return (t or title)[:48]


def licence(s):
    if s['origin'] == 'made': return 'Made for this film with Earshot. Free to use'
    if s['origin'] == 'theirs': return 'Brought by the person. Its rights were not checked'
    return f"{LICENCES[s['licence']]}{' '+s['version'] if s['licence'] != 'pdm' and s.get('version') else ''}"+('. Needs a credit' if s['licence'] == 'by' else '. No credit needed')


def credit(s):
    """The line a CC BY sound asks for. It was shortened and mixed, and that has to be said."""
    return f"\"{s['title']}\" by {s['by']} ({s.get('page')}), CC BY {s.get('version')} ({s.get('licenceUrl')}), edited" if s.get('licence') == 'by' else None


def allowed(p):
    """The permission line of a library sound, for the delivery package."""
    s = index().get(Path(p).name)
    return (licence(s)+(f': {credit(s)}' if credit(s) else '')) if s else None


def bundled(plan, assets, folder, record):
    """Bring the library sounds a plan uses into the job."""
    import shutil
    lib, out = index(), {}
    for n in sorted({l.get('file') for l in plan['decisions'].get('mix', []) if re.fullmatch(r'sfx-[0-9a-f]{12}\.wav', str(l.get('file')))}-set(assets)):
        src, s = LIBRARY/n, lib.get(n)
        if not s or not src.is_file(): raise ValueError(f'The sound {n} is no longer in {LIBRARY}. Run sfx.py again')
        if intake.digest(src) != s['sha256']: raise ValueError(f'The sound {n} was changed by hand')
        if not (folder/n).exists():
            part = folder/(n+'.part')
            shutil.copyfile(src, part)
            part.replace(folder/n)
        if intake.digest(folder/n) != s['sha256']: raise ValueError(f'{n} in this job is not the sound that was picked')
        info = json.loads(intake.ffprobe(src, '-show_streams', '-show_format', '-of', 'json'))
        out[n] = dict(kind='audio', role='bundled', file=str(src), sha256=s['sha256'], streams=info['streams'], format=info['format'], title=s['title'], licence=licence(s))
    if out or record.exists(): intake.save(record, out)
    return out


# Step 5: the finished preview

def where(film, sound, expect, reach=6):
    """How many seconds from its place a sound is found in the film, and how surely. Both mono."""
    n, a = len(sound), int(expect*HZ)
    r = int(reach/FPS*HZ)
    lo = max(0, a-r)
    part = film[lo:min(len(film), a+n+r)]
    if len(part) < n or n < 200: return None, 0.
    size = 1 << (len(part)+n).bit_length()
    hit = np.fft.irfft(np.fft.rfft(part, size)*np.conj(np.fft.rfft(sound, size)), size)[:len(part)-n+1]
    power = np.concatenate([[0], np.cumsum(part**2)])
    score = hit/np.sqrt(np.maximum(power[n:]-power[:-n], 1e-12)*np.maximum((sound**2).sum(), 1e-12))
    k = int(score.argmax())
    return (lo+k-a)/HZ, float(score[k])


def played(l, media, sound=pcm):
    """One layer of the mix as the film plays it, with its trim, volume and fades."""
    from storyboard import value
    first, n = l.get('sourceStartFrame', 0)*HZ//FPS, l['durationFrames']
    y = sound(media/l['file']).mean(1)[first:first+n*HZ//FPS]
    at = np.arange(len(y))/(HZ/FPS)
    gain = np.interp(at, np.arange(n), [value(l.get('keyframes', {}).get('volume'), f, l.get('volume', 1)) for f in range(n)])
    for side, far in (('entrance', at), ('exit', n-at)):
        if l.get(side, {}).get('durationFrames'): gain = gain*np.clip(far/l[side]['durationFrames'], 0, 1)
    return y*gain


def without(film, plan, media, sound=pcm):
    """The film with its voice, music and clip sound taken away, so that the effects under them can be measured."""
    rest = film.copy()
    for l in plan['decisions']['mix']:
        if l['id'].startswith('sfx-') or not (media/l['file']).is_file(): continue
        a = l['startFrame']*HZ//FPS
        y = played(l, media, sound)[:max(0, len(film)-a)]
        # The renderer may set a layer down a few samples late. Nobody hears that, but it would spoil the subtraction.
        def lay(k):        # the part of the film and of the layer that meet when it is shifted by k samples
            lo, hi = max(0, a+k), min(len(film), a+k+len(y))
            return slice(lo, hi), slice(lo-a-k, hi-a-k)
        k = max(range(-64, 65), key=lambda k: float(film[lay(k)[0]] @ y[lay(k)[1]]))
        rest[lay(k)[0]] -= y[lay(k)[1]]
    return rest


def check(film, data, plan, sound=pcm, media=None):
    """What can be measured: each sound on its frame, below the voice, and nothing distorted."""
    x, lib, rows, bad = sound(film).mean(1), index(), [], []
    rest = without(x, plan, media, sound) if media else x
    layers = {l['id']: l for l in plan['decisions']['mix']}
    for p in data.get('placed', []):
        l = layers.get(p['layer'])
        if not l or l['file'] != p['file']: raise ValueError('The plan was changed after the sounds were placed. Run --place again')
        first = l.get('sourceStartFrame', 0)*HZ//FPS
        y = sound(LIBRARY/p['file']).mean(1)[first:first+l['durationFrames']*HZ//FPS]
        off, sure = max((where(z, y, l['startFrame']/FPS) for z in (x, rest)), key=lambda r: r[1])
        level = lib[p['file']]['loud']+db(l['volume'])
        row = dict(at=p['at'], what=p['what'], level=round(level, 1), off=round(off*1000) if sure >= .5 else None, sure=round(sure, 2))
        rows.append(row)
        if row['off'] is not None and abs(row['off']) > 1000/FPS: bad.append(f"{p['at']} {p['what']}: {row['off']:+d} ms from its frame")
        if data.get('voice') is not None and level > data['voice']-3: bad.append(f"{p['at']} {p['what']}: too loud beside the voice")
    if np.abs(x).max() >= .999: bad.append('the film reaches full loudness, so something may be distorted')
    return dict(film=film.name, sha256=intake.digest(film), rows=rows, problems=bad)


# The ears for the whole film. They ask, and never stop one

def beds(plan, media):
    """The layers that may carry music: clips and songs, each with the ten seconds of its file around the part that is used. A shorter piece is judged badly."""
    out = []
    for l in plan['decisions'].get('mix', []):
        if l['id'].startswith('sfx-') or l['file'] in BUILT or not (media/l['file']).is_file(): continue
        start = round(max(0, (l.get('sourceStartFrame', 0)+l['durationFrames']/2)/FPS-5), 1)
        out.append((l, start, f"{l['file']}|{start}"))
    return out


def hear(job, plan, media=None, listener=None):
    """Earshot listens to the clips and songs of this mix. What was heard before is kept."""
    import tempfile
    p, media = job/'understanding/heard-clips.json', media or job/'assets'
    known = read(p) if p.exists() else {}
    todo = {key: (l['file'], start) for l, start, key in beds(plan, media) if 'error' in known.get(key, {'error': 1})}
    if todo:
        with tempfile.TemporaryDirectory() as d:
            ask, back, rows = Path(d)/'ask.json', Path(d)/'heard.json', []
            for i, (key, (file, start)) in enumerate(todo.items()):
                cut = Path(d)/f'{i}.wav'
                r = subprocess.run([str(ff), '-v', 'error', '-ss', str(start), '-t', '10', '-i', str(media/file), '-vn', '-ac', '1', '-ar', str(HZ), str(cut)], capture_output=True)
                if r.returncode or not cut.is_file(): raise ValueError(f'{file} cannot be read as sound')
                rows.append([key, str(cut)])
            intake.save(ask, rows)
            (listener or (lambda x, y: earshot(CLIPS, x, y)))(ask, back)
            known.update(read(back))
        intake.save(p, known)
    return known


def clashes(plan, media, known, sound=pcm):
    """Where two different recordings with music in them can be heard at once. What nobody could hear is said, and never taken for silence."""
    n, step, found, cache, loud = plan['project']['durationFrames'], HZ//FPS, {}, {}, []
    def once(src):
        if src not in cache: cache[src] = sound(src)
        return cache[src]
    for l, _, key in beds(plan, media):
        if known.get(key, {}).get('Music', 0) < MUSIC: continue
        y, row, a = played(l, media, once), np.full(n, -120.), l['startFrame']
        for k in range(min(len(y)//step, n-a)): row[a+k] = db(np.sqrt((y[k*step:(k+1)*step]**2).mean()))
        # Music breathes. A quiet instant inside it is not the end of it.
        loud.append((l['file'], np.array([row[max(0, f-7):f+8].max() if row[f] > -120 else -120. for f in range(n)])))
    for i, (a, x) in enumerate(loud):
        for b, y in loud[i+1:]:
            if a == b: continue
            both = np.flatnonzero((np.minimum(x, y) > -50) & (np.abs(x-y) < FAR))
            for run in np.split(both, np.flatnonzero(np.diff(both) > 1)+1):
                if len(run) < GAP: continue
                runs, s, e = found.setdefault((a, b), []), int(run[0]), int(run[-1])+1
                if runs and 0 <= s-runs[-1][1] <= FPS: runs[-1] = (runs[-1][0], e)        # one place, one question
                else: runs.append((s, e))
    deaf = dict.fromkeys(l['file'] for l, _, key in beds(plan, media) if 'error' in known.get(key, {'error': 1}))
    return [f'{f} could not be heard, so nobody knows whether it has music in it' for f in deaf]+[f"{clock(s)} to {clock(e)}: {a} and {b} both have music in them, so two songs play at once. Mute one of them there?" for (a, b), runs in found.items() for s, e in runs]


def lost(heard, placed):
    """Chosen sounds that Earshot cannot make out in the finished film."""
    at, out = {p['what']: p['at'] for p in placed}, []
    for c in ((heard.get('sync') or {}).get('cues') or {}).get('items', []):
        faint = c.get('event_prominence_db')
        if c.get('status') == 'no sound' or faint is not None and faint < FAINT:
            out.append(f"{at.get(c.get('kind'), '')} {c.get('kind')}: the sound may be lost under the rest. Can it be heard?".strip())
    return out


def tell(job, plan, preview=None):
    """What the editor is asked before the person sees a storyboard, or the preview with this hash."""
    if preview:
        p = job/'sfx-check.json'
        r = read(p) if p.exists() else {}
        if plan['decisions'].get('mix') and (r.get('sha256') != preview or 'ask' not in r): return [f'Nobody has listened to this preview. Before the person sees it: python scripts/sfx.py "{job}" --check']
        return ['Listen again: '+x for x in r.get('ask', [])]
    layers, p = beds(plan, job/'assets'), job/'understanding/heard-clips.json'
    if len({l['file'] for l, _, _ in layers}) < 2: return []
    known = read(p) if p.exists() else {}
    if any(key not in known for _, _, key in layers): return [f'Nobody has listened to the clips under this film. Before the person sees it: python scripts/sfx.py "{job}" --hear']
    return ['Listen again: '+x for x in clashes(plan, job/'assets', known)]


# Step 6: the report

def report(data):
    lib, placed = index(), data.get('placed', [])
    out = ['| Time | For | Sound | From | Licence |', '|---|---|---|---|---|']
    cell = lambda s: str(s).replace('|', '/').replace('\n', ' ')
    out += [f"| {p['at']} | {cell(p['what'])} | {cell(p['title'])} | {'Openverse, '+cell(p['by']) if p['origin'] == 'Openverse' else 'made with Earshot'} | {cell(p['licence'])} |" for p in placed]
    credits = list(dict.fromkeys(c for p in placed if (c := credit(lib[p['file']]))))
    if credits: out += ['', 'Put these credits where the film is posted:', *('- '+c for c in credits)]
    kept = [m for m in data['moments'] if m.get('keep')]
    if kept: out += ['', 'Built-in sounds that stayed:', *(f"- {m['at']} {m['what']}" for m in kept)]
    empty = [m for m in data['moments'] if not m['use'] and not m.get('keep')]
    if empty: out += ['', 'Left without a sound:', *(f"- {m['at']} {m['what']}: {m.get('why')}" for m in empty)]
    return '\n'.join(out)


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('job', type=Path, nargs='?')
    for x in ('moments', 'search', 'fetch', 'listen', 'place', 'hear', 'check', 'report', 'tools'): a.add_argument('--'+x, action='store_true')
    a.add_argument('--make', nargs=2, metavar=('MOMENT', 'WORDS'))
    a.add_argument('--skip', metavar='WHY')
    a.add_argument('--words', default='', help="the person's exact words that allow the download")
    a = a.parse_args()
    if a.tools:
        print('Placing on the timeline: built in, this program')
        print('Openverse: no key needed, 10 searches a day. Kept so far:', len(read(LIBRARY/'searches.json')) if (LIBRARY/'searches.json').exists() else 0)
        print('Earshot:', ears() or 'NOT CONNECTED. No new sound can be picked until it is')
        return
    if not a.job or not (a.job/'plan.json').is_file(): raise ValueError('Give a job that has a plan.json. The sounds come after story.py or talk.py')
    job, p = a.job.resolve(), a.job.resolve()/'understanding/sfx.json'
    if (job/'approvals.json').exists() and (a.moments or a.place or a.skip is not None): raise ValueError("The storyboard is approved. Reopen it with the person's request before the sounds change")
    if a.skip is not None:
        skip(job, a.skip)
        print('Recorded. The storyboard will show this reason')
        return
    if a.moments:
        ms = start(job)
        for m in ms: print(f"{m['at']}  {'use ' if m['use'] else 'skip'} {m['strength']}  {m['id']}: {m['what']}  search \"{m['search']}\""+(f"  <- {m['why']}" if m.get('why') else ''))
        print(len({m['search'] for m in ms if m['use']}), 'different searches for', sum(m['use'] for m in ms), 'moments. Look at the pictures for clicks and other things the plan cannot know, and add them with added: true')
        return
    if a.hear:
        plan = read(job/'plan.json')
        known = hear(job, plan)
        for l, _, key in beds(plan, job/'assets'):
            h = known[key]
            print(clock(l['startFrame']), l['file'], 'could not be heard: '+h['error'] if 'error' in h else ', '.join(f'{k} {v}' for k, v in list(h.items())[:4]) or 'nothing it can name')
        print('\n'.join('ASK '+x for x in clashes(plan, job/'assets', known)) or 'No two songs were heard at once.')
        return
    if not p.exists() and not a.check: raise ValueError('Run --moments first')
    data = read(p) if p.exists() else {}
    if a.search:
        try: search(data)
        finally: intake.save(p, data)
        for m in data['moments']:
            if m['use'] and not m.get('keep'):
                print(m['at'], m['what'])
                for c in m.get('candidates', []):
                    f = data['found'].get(c)
                    if f: print(f"    {c}  {f['title']} by {f['by']}, {f['seconds']} s, {LICENCES[f['licence']]}, {f['bytes']/1000:.0f} KB, {f['page']}")
                if not m.get('candidates'): print('    nothing short enough was found. Use other words or --make')
        new = {f['id']: f for _, f in wanted(data).values()}
        print(f"To download: {len(new)} sounds, {sum(f['bytes'] for f in new.values())/1e6:.1f} MB, from {', '.join(sorted({urllib.parse.urlparse(f['url']).hostname for f in new.values()})) or 'nowhere'}. Ask the person, then --fetch --words")
    elif a.fetch:
        if not a.words.strip(): raise ValueError("Ask the person before downloading, and give their words with --words")
        data.setdefault('agreed', []).append(dict(words=a.words.strip(), files=len(wanted(data))))
        try: download(data)
        finally: intake.save(p, data)
        for k, r in data['ready'].items(): print(k, r.get('file') or 'refused: '+r['refused'])
    elif a.make:
        print(make(job, data, *a.make))
        intake.save(p, data)
    elif a.listen:
        listen(job, data)
        intake.save(p, data)
        lib = index()
        for m in data['moments']:
            if m['use'] and not m.get('keep'):
                print(f"{m['at']} {m['id']}: \"{m['want']}\"")
                for c in m.get('candidates', []):
                    r, h = data.get('ready', {}).get(slot(m, c), {}), data['heard'].get(f"{m['id']}|{c}")
                    print(f"    {c}: "+(r.get('refused') or 'not downloaded' if not r.get('file') else f"{h.get('verdict')} {h.get('z')}, {h.get('sounds')}. {'; '.join(doubts(lib[r['file']], h)) or 'good'}" if h and not h.get('error') else 'could not be heard: '+(h or {}).get('error', '')))
    elif a.place:
        heard = job/'understanding/speech.json'
        plan = place(read(job/'plan.json'), data, read(heard) if heard.exists() else None, job/'assets')
        intake.save(job/'plan.json', plan)
        intake.save(p, data)
        print(report(data))
    elif a.check:
        state = read(job/'state.json')
        if not state.get('preview'): raise ValueError('There is no preview yet')
        film = job/state['preview']
        plan = read(job/'plan.json')
        r = check(film, data, plan, media=job/'assets')
        for x in r['rows']: print(x['at'], x['what'], f"{x['level']} dB,", f"{x['off']:+d} ms from its frame" if x['off'] is not None else 'covered by other sound, so its place could not be measured')
        if ears():
            cues, out = job/'understanding/sfx-cues.json', job/'understanding/sfx-timeline.json'
            intake.save(cues, dict(fps=FPS, events=[dict(f=x['frame'], id=x['layer'], kind=x['what']) for x in data.get('placed', [])]))
            try:
                earshot(FILM, film, cues, out)
                r['earshot'] = str(read(out).get('summary', ''))[:3000]
                print(r['earshot'])
                r['ask'] = clashes(plan, job/'assets', hear(job, plan))+lost(read(out), data.get('placed', []))
                for x in r['ask']: print('ASK '+x)
            except ValueError as e: r['earshot'] = str(e); print(e)
        else: r['earshot'] = 'not connected: the film was measured, not heard'; print('Earshot is', r['earshot'])
        intake.save(job/'sfx-check.json', r)
        found = sum(x['off'] is not None for x in r['rows'])
        print('\n'.join('PROBLEM '+x for x in r['problems']) or 'Nothing measured is off.', f"The place of {found} of {len(r['rows'])} sounds could be measured.")
    elif a.report: print(report(data))
    else: raise ValueError('Choose one step. See --help')


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'): sys.stdout.reconfigure(encoding='utf8')
    try: main()
    except (ValueError, subprocess.SubprocessError, OSError) as e: sys.exit(str(e))
