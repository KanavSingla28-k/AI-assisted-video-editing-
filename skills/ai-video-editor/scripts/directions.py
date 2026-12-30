"""Offer a person with no ideas a few specific directions, drawn on their own clips.

  python scripts/directions.py --match JOB [--words "cinematic"]     which recipes the footage can carry, best first
  python scripts/directions.py --check JOB                           check JOB/understanding/directions.json
  python scripts/directions.py --choose JOB 2 --words "their exact words"
  python scripts/directions.py --none JOB --words "their exact words"     they want none of these. New ones may not repeat them
  python scripts/directions.py --skip JOB --why "..."                 no page, because the person arrived with a clear idea

Claude writes directions.json after moments.json. This file checks what can be checked: that every claim names a moment
of these clips and that light, colour and movement are really there, that the directions differ, and that none is a copy
of one film. Whether an idea is good is for the person to say. Choosing a direction never approves a storyboard.

In a new job (ideas: true) the three directions are the three ideas of the film card. Each names its number in card, and its recipe
lends only a form: colour, pace, words, joins and sound. The clips then need not meet what the recipe asks for.
"""
import argparse, html, json, os, re, sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
import intake, moments, story, storyboard
from runtime_paths import home

root = Path(__file__).resolve().parents[1]
JOINS = {'cut', 'match', 'object', *story.OVER, *story.effects.KINDS}
WORDS = {'none', 'title', 'lines', 'written'}
TESTS = {'glow', 'dark', 'bright', 'colour', 'still', 'moving', 'action', 'silhouette'}
HUES = dict(red=(345, 14), orange=(14, 42), yellow=(42, 70), green=(70, 165), blue=(185, 255), purple=(255, 300), pink=(300, 345))
PARTS = dict(story='Story', colour='Colour', pace='Pace', words='Words', joins='Joins', sound='Sound')
GAP = .15       # difference in average light that counts as an earlier and a later time


def read(p): return json.loads(p.read_text(encoding='utf-8-sig'))


def recipes():
    return {r['id']: r for r in read(root/'recipes.json')['recipes']}


def folder(job):
    """The job's own files. Raises when the footage has not been studied yet."""
    u = job/'understanding'
    if not (u/'moments.json').exists(): raise ValueError('Write moments.json first. Directions start from what the clips contain')
    m, s = read(u/'moments.json'), read(u/'signals.json')
    bad = moments.check(m, s)
    if bad: raise ValueError('; '.join(bad))
    return m, s


# Measuring

def look(im):
    """Light and colour of one picture, before any grading."""
    a = np.asarray(im.convert('RGB').resize((90, 160)), float)/255
    lum = a@[.2126, .7152, .0722]
    top, low = a.max(2), a.min(2)
    spread = top-low
    with np.errstate(divide='ignore', invalid='ignore'):
        hue = np.select([top == a[..., 0], top == a[..., 1]], [(a[..., 1]-a[..., 2])/spread % 6, (a[..., 2]-a[..., 0])/spread+2], (a[..., 0]-a[..., 1])/spread+4)*60
    strong = (spread > .45*top) & (top > .25)
    share = {n: float((strong & ((hue >= x) & (hue < y) if x < y else (hue >= x) | (hue < y))).mean()) for n, (x, y) in HUES.items()}
    return dict(light=float(lum.mean()), top=float(np.quantile(lum, .985)), low=float(np.quantile(lum, .2)), lit=float((lum > .45).mean()), high=float(np.quantile(lum, .8)), colours=share)


def measure(points, job, m, s):
    """What is really in the picture at each (moment, second)."""
    files, clips = {x['id']: x['file'] for x in m['moments']}, {c['file']: c for c in s['clips']}
    project = dict(width=story.W, height=story.H, fps=story.FPS)

    def one(p):
        c, at = clips[files[p[0]]], p[1]
        frame = lambda t: storyboard.picture(dict(file=c['file'], sourceStartFrame=round(max(0, min(t, c['seconds']-.05))*story.FPS)), job/'assets', project, 0, 90)
        a, b = frame(at), frame(at+.4 if at+.45 < c['seconds'] else at-.4)
        out = look(a)
        # The corners tell whether the camera stands, even when a person fills the middle.
        d = np.abs(np.asarray(a, float)-np.asarray(b, float)).mean(2)/255
        h, w = d.shape
        out['corners'] = float(np.median([d[:h//5, :w//4].mean(), d[:h//5, -w//4:].mean(), d[-h//5:, :w//4].mean(), d[-h//5:, -w//4:].mean()]))
        curve = c.get('curve') or {}
        i = round(at/curve.get('everySeconds', 1))
        near = lambda k: max(curve.get(k, [])[max(0, i-1):i+2] or [0])
        out.update(camera=near('camera'), subject=near('subject'))
        return p, out
    with ThreadPoolExecutor(4) as pool: return dict(pool.map(one, dict.fromkeys(points)))


def passes(test, x, colour=None):
    """Whether a measured picture could carry what a recipe needs. This rules pictures out. A page in the shade measures
    much like a street at night, so only looking at the frame can confirm one."""
    if test == 'colour': return .002 <= x['colours'].get(colour, 0) <= .4 if colour else any(.002 <= v <= .4 for v in x['colours'].values())
    return dict(glow=x['light'] < .32 and x['top'] > .5 and x['lit'] < .25, dark=x['light'] < .33, bright=x['light'] > .4, still=x['corners'] < .035 or x['camera'] < 4,
                moving=x['camera'] >= 6, action=x['subject'] >= 5, silhouette=x['low'] < .1 and x['high'] > .45)[test]


# Finding recipes for this footage

def recent(jobs=None, n=5):
    """Recipes chosen for the last few films, so the next one does not look the same."""
    found = sorted((jobs or home/'workspace/jobs').glob('*/v*/direction.json'), key=lambda p: -p.stat().st_mtime)[:n]
    return list(dict.fromkeys(d['chosen']['recipe'] for d in map(read, found) if d.get('chosen')))


def looked(job, m, book=None):
    """What Claude saw: for each recipe the moments that truly meet each need. An empty list means no picture does."""
    p, book, ids = job/'understanding/looked.json', book or recipes(), {x['id'] for x in m['moments']}
    if not p.exists(): return {}
    out, bad = read(p), []
    for k, v in out.items():
        if k not in book:
            bad.append(f'looked.json: unknown recipe {k}')
            continue
        need = {n['slot'] for n in book[k]['needs']}
        if not isinstance(v, dict) or set(v) != need: bad.append(f"looked.json: {k} must answer {', '.join(sorted(need))}")
        elif any(not isinstance(x, list) or set(x)-ids for x in v.values()): bad.append(f'looked.json: {k} names a moment that is not on a card')
    if bad: raise ValueError('; '.join(bad))
    return out


def lacking(r, saw):
    """The needs of a recipe that looking did not confirm. Different seconds of one moment may count, so one moment is enough."""
    return [n['ask'] for n in r['needs'] if not saw[n['slot']]] if saw else []


def loose(r, saw, m):
    """A recipe that most of the pictures could carry says nothing about these clips. It can lend a form, not the idea."""
    n = len(m['moments'])
    return bool(saw) and n >= 5 and all(len(set(saw[x['slot']])) >= n/2 for x in r['needs'])


def match(job, words=''):
    m, s = folder(job)
    points = {x['id']: [(x['id'], round(t, 2)) for t in (x['start']+.05, x['peak'], x['end']-.1)] for x in m['moments']}
    seen = measure([p for ps in points.values() for p in ps], job, m, s)
    asked = set(re.findall(r'\w+', (words or read(job/'brief.json')['request']).lower()))
    past, used, rows, saw = rejected(job), recent(), [], looked(job, m)
    import taste
    own = taste.of(job)
    for r in recipes().values():
        mine = saw.get(r['id'])
        if lacking(r, mine): continue
        slots, ok = {}, True
        for need in r['needs']:
            t = need.get('test')
            slots[need['slot']] = [k for k, ps in points.items() if not t or any(passes(t, seen[p]) for p in ps)]
            if mine: slots[need['slot']] = [k for k in slots[need['slot']] if k in mine[need['slot']]]
            # Three seconds of one long moment can serve as three pictures, so this asks only for something to start from.
            ok &= len(slots[need['slot']]) >= (1 if mine else need.get('count', 1))
        if r.get('gap') and ok:
            top, low = [[seen[p]['light'] for k in slots[g] for p in points[k]] for g in r['gap']]
            ok = max(top)-min(low) >= GAP
        if not ok or r['id'] in past: continue
        close, because = taste.near(own, r['moods'], r['films'])
        rows.append(dict(recipe=r, slots=slots, score=3*len(asked & set(r['requests']))+2*len(asked & set(r['moods']))-2*(r['id'] in used)+close, close=because, used=r['id'] in used, seen=bool(mine), loose=loose(r, mine, m)))
    return sorted(rows, key=lambda x: (x['loose'], -x['seen'], -x['score'])), seen


# Checking what Claude proposes

def whole(d, book):
    """A direction with its recipe's settings filled in, and its own choices on top."""
    r = book[d['recipe']]
    out = {k: json.loads(json.dumps(r[k])) for k in ('colour', 'pace', 'words', 'joins')}
    out['sound'] = dict(say=r['sound'])
    for k, v in d.get('change', {}).items(): out[k].update(v)
    if 'dials' in d.get('change', {}).get('pace', {}): out['pace']['dials'] = r['pace']['dials'] | d['change']['pace']['dials']
    for x in d.get('theirs', []):   # their own reference outranks the recipe
        for k, v in x['set'].items() if x['part'] != 'story' else []: out[x['part']][k] = out[x['part']][k] | v if k in ('grade', 'dials') else v
    also = book.get(d.get('also'))
    out['films'] = list(dict.fromkeys(r['films']+(also['films'] if also else [])))
    return out


def replaced(d, book):
    """Which parts of its recipe a direction set aside, by their settings. Parts taken from the person's own reference do not count."""
    r, w = book[d['recipe']], whole(d, book)
    a, b, own = r['colour']['grade'], w['colour']['grade'], {x['part'] for x in d.get('theirs', [])}
    out = dict(colour=any(abs(a[k]-b.get(k, 1)) >= .1-1e-9 for k in a), pace=abs(r['pace']['dials']['pacing']-w['pace']['dials']['pacing']) >= 2,
               words=r['words']['style'] != w['words']['style'], joins=set(r['joins']['use']) != set(w['joins']['use']))
    return [k for k, v in out.items() if v and k not in own]


def describe(d, n, book):
    """One offered direction as it is recorded, with where each part comes from."""
    r, w = book[d['recipe']], whole(d, book)
    own = {x['part']: 'your reference '+x['file'] for x in d.get('theirs', [])}
    return json.loads(json.dumps(dict({k: d[k] for k in ('recipe', 'title', 'idea', 'onlyHere', 'board', 'fromClips', 'card') if k in d}, shape=r['shape'], cannot=r['cannot'], **w, parts={p: own.get(p, f'direction {n}') for p in PARTS})))


def slots(b):
    """What a picture is there for. One picture may serve two needs."""
    v = b.get('slot') or []
    return [v] if isinstance(v, str) else v


def rejected(job):
    p = job/'directions-past.json'
    return {x['recipe'] for old in (read(p) if p.exists() else []) for x in old['offered']}


def check(data, job, m, s, book=None):
    """Problems with a set of directions, in plain words, and the measurements they were checked against."""
    book, bad, offered = book or recipes(), [], data.get('directions', [])
    cards = {x['id']: x for x in m['moments']}
    if not 1 <= len(offered) <= 3: return ['Offer one to three directions'], {}
    if len(offered) < 3 and not str(data.get('fewer', '')).strip(): bad.append('With fewer than three, say in fewer why no third one fits these clips')
    points = [(b.get('moment'), b.get('at')) for d in offered for b in d.get('board', []) if b.get('moment') in cards and isinstance(b.get('at'), (int, float))]
    seen, past = measure(points, job, m, s), rejected(job)
    saw, sizes = looked(job, m, book), {c['file']: c.get('size') for c in s['clips']}
    if past and not str(data.get('avoids', '')).strip(): bad.append('Say in avoids how these answer what felt wrong last time')
    import flavour
    have, used = flavour.mine(job), {x.get('file') for d in offered for x in d.get('theirs', [])}
    known = flavour.cards(job) if have else {}
    import taste
    own, said = taste.of(job), taste.spoken(job)
    import ideas
    lent = ideas.wanted(job)        # the idea comes from the film card, and a recipe lends only its form
    if lent:
        c = ideas.read(ideas.card.path(job), {}) or {}
        bad += [f'The film card: {x}' for x in ideas.problems(job, c)]
        if len({d.get('card') for d in offered}) < len(offered) or not {d.get('card') for d in offered} <= {1, 2, 3}: bad.append('Each direction names another idea of the film card in card, 1 to 3')
    bad += [f'Say what was taken from their reference {f}, or why nothing was, in unused' for f in have if f not in used and not str(data.get('unused', {}).get(f, '')).strip()]
    for i, d in enumerate(offered, 1):
        t = f'Direction {i}'
        r = book.get(d.get('recipe'))
        if not r:
            bad.append(f"{t}: unknown recipe {d.get('recipe')}")
            continue
        if d.get('also') and d['also'] not in book: bad.append(f"{t}: unknown recipe {d['also']}")
        if r['id'] in past and not lent: bad.append(f"{t}: {r['id']} was already turned down")
        if not lent: bad += [f"{t}: looked.json says no picture shows {x}" for x in lacking(r, saw.get(r['id']))]
        wrong = [x for y in d.get('theirs', []) for x in flavour.taken(y, job, known)]
        if wrong:
            bad += [f'{t}: {x}' for x in wrong]
            continue
        bad += [f'{t}: missing {k}' for k in ('title', 'idea', 'why', 'onlyHere') if not str(d.get(k, '')).strip()]
        if own:
            bad += taste.problems(d.get('taste'), own, said, name=t, joins=whole(d, book)['joins']['use'] if not set(d.get('change', {}))-set(PARTS) else None)
            # The surprise may leave their habits behind. That is what it is for.
            if not d.get('surprise') and isinstance(d.get('taste'), dict) and not d['taste'].get('uses'): bad.append(f'{t}: show at least one trait of theirs, or make it the surprise')
        if set(d.get('change', {})) - {'colour', 'pace', 'words', 'joins', 'sound'}: bad.append(f'{t}: change may hold only colour, pace, words, joins and sound')
        else:
            w = whole(d, book)
            if not story.graded(w['colour']['grade']): bad.append(f'{t}: the colour is outside what the editor can do')
            if not set(w['joins']['use']) <= JOINS: bad.append(f'{t}: the editor has no such join')
            if w['words']['style'] not in WORDS: bad.append(f'{t}: words must be {", ".join(sorted(WORDS))}')
            if not lent and not str(d.get('fromClips', '')).strip():
                gone = replaced(d, book)
                if len(gone) > 2: bad.append(f"{t}: it sets aside the {', '.join(gone)} of {r['name']}. Choose a recipe that fits better, or say in fromClips that the idea came from the clips and what the recipe still lends")
                elif loose(r, saw.get(r['id']), m): bad.append(f"{t}: {r['name']} fits most of these pictures, so it is not why this film is about them. Say in fromClips where the idea came from and what the recipe lends")
        board, held = d.get('board', []), {}
        if not 3 <= len(board) <= 6: bad.append(f'{t}: draw three to six pictures, in the order of the film')
        for b in board:
            c = cards.get(b.get('moment'))
            if not c:
                bad.append(f"{t}: no moment called {b.get('moment')}")
                continue
            line = b.get('line') or {}
            if line and line.get('kind', 'text') == 'text' and not line.get('font') and whole(d, book)['words']['style'] != 'written' and not whole(d, book)['words'].get('font'): bad.append(f"{t}: choose a typeface for \"{line.get('text', '')}\" and say why in the idea. A recipe does not bring one")
            if not isinstance(b.get('at'), (int, float)) or not c['start'] <= b['at'] <= c['end']:
                bad.append(f"{t}: {b['moment']} has no picture at {b.get('at')}. It runs from {c['start']} to {c['end']} s")
                continue
            if story.soft(b.get('closer', 1), sizes.get(c['file'])): bad.append(f"{t}: {b['moment']} is drawn too close for its clip. closer is 1 to 1.5, or up to {story.CLOSEST} where the clip is sharp enough")
            if 'grade' in b and not story.graded(b['grade']): bad.append(f"{t}: the colour of {b['moment']} is outside what the editor can do")
            bad += [f"{t}: say {k} for the picture of {b['moment']}" for k in ('beat', 'see') if not str(b.get(k, '')).strip()]
            for slot in slots(b): held.setdefault(slot, []).append(b)
        for need in [] if lent else r['needs']:
            got, test = held.pop(need['slot'], []), need.get('test')
            if len({(b['moment'], b['at']) for b in got}) < need.get('count', 1): bad.append(f"{t}: {r['name']} needs {need.get('count', 1)} of: {need['ask']}")
            if test == 'colour' and got and len({b.get('colour') for b in got}) > 1: bad.append(f"{t}: name one colour for all pictures of {need['slot']}")
            for b in got:
                if test and not passes(test, seen[b['moment'], b['at']], b.get('colour')): bad.append(f"{t}: {b['moment']} at {b['at']} s is not {b.get('colour', '')+' enough' if test == 'colour' else test} when measured, so it cannot be {need['slot']}")
        shades = [] if lent else [{b.get('colour') for b in board if need['slot'] in slots(b)} for need in r['needs'] if need.get('test') == 'colour']
        if len(shades) > 1 and set.intersection(*shades): bad.append(f'{t}: the two sides need different colours')
        if held and not lent: bad.append(f"{t}: {r['name']} has no place called {', '.join(held)}")
        if not lent and r.get('gap') and not any(x.startswith(t) for x in bad):
            top, low = [np.mean([seen[b['moment'], b['at']]['light'] for b in board if g in slots(b)]) for g in r['gap']]
            if top-low < GAP: bad.append(f"{t}: {r['gap'][0]} is not clearly brighter than {r['gap'][1]}")
        if len({b.get('moment') for b in board}) < 2: bad.append(f'{t}: use at least two different moments')
        if len((whole(d, book) if not set(d.get('change', {}))-set(PARTS) else r)['films']) < 2 and not lent: bad.append(f'{t}: it leans on one film only')
    if bad: return bad, seen
    for i, a in enumerate(offered):
        for j, b in enumerate(offered[i+1:], i+1):
            pair = f'Directions {i+1} and {j+1}'
            if not lent and book[a['recipe']]['group'] == book[b['recipe']]['group']: bad.append(f"{pair} are both about {book[a['recipe']]['group']}")
            x, y = whole(a, book), whole(b, book)
            if not lent and set(x['films']) & set(y['films']): bad.append(f'{pair} lean on the same films')
            if len(unlike(a, b, x, y)) < 3: bad.append(f"{pair} differ only in {', '.join(unlike(a, b, x, y)) or 'words on paper'}. They need three of colour, pace, shape, words and joins")
            if a['onlyHere'].strip().lower() == b['onlyHere'].strip().lower(): bad.append(f'{pair} give the same reason why only these clips can carry them')
    if len(offered) == 3 and sum(bool(d.get('surprise')) for d in offered) != 1: bad.append('Mark exactly one of the three as the surprise')
    return bad, seen


def unlike(a, b, x, y):
    out = []
    if any(abs(x['colour']['grade'][k]-y['colour']['grade'][k]) >= .1-1e-9 for k in x['colour']['grade']): out.append('colour')
    if abs(x['pace']['dials']['pacing']-y['pace']['dials']['pacing']) >= 2: out.append('pace')
    if a['board'][0]['moment'] != b['board'][0]['moment'] and a['board'][-1]['moment'] != b['board'][-1]['moment']: out.append('shape')
    if x['words']['style'] != y['words']['style']: out.append('words')
    if set(x['joins']['use']) != set(y['joins']['use']): out.append('joins')
    return out


# The page

def draw(b, w, job, m, s):
    """One picture of a direction, made by the same code that plans and draws a storyboard."""
    clip = next(c for c in s['clips'] if c['file'] == next(x['file'] for x in m['moments'] if x['id'] == b['moment']))
    a = max(0, min(b['at'], clip['seconds']-.5))
    shot = dict({'in': a, 'out': a+.4}, moment=b['moment'], **{k: b[k] for k in ('closer', 'focusY', 'grade') if k in b}, **({'focus': [[a, b['focus']]]} if 'focus' in b else {}))
    words = []
    if b.get('line'):
        l = dict(b['line'])
        l.setdefault('kind', 'write' if w['words']['style'] == 'written' else 'text')
        if l['kind'] == 'text': l.setdefault('font', w['words'].get('font', 'serif'))
        words = [dict(dict(id='line', shot=1, at=0), **l)]
    concept = dict(id='x', dials={k: 5 for k in story.DIALS}, grade=w['colour']['grade'], shots=[shot], overlays=words)
    p = story.plan(concept, m, s, None)
    d, frame = p['decisions'], min(11, round((b['at']-a)*story.FPS))
    t = dict(project=p['project'], tracks=[dict(kind='graphics', layers=d['motion']), dict(kind='text', layers=d['type'])])
    return storyboard.embed(storyboard.overlays(storyboard.picture(d['selects'][0], job/'assets', p['project'], frame), t, frame, job/'assets'))


STYLE = storyboard.STYLE+"""
section.way{border-top:1px solid var(--line);padding:30px 0}.way h2{font-size:27px}.idea{font-size:19px;max-width:60ch;margin:6px 0 16px}.reel{display:grid;grid-template-columns:repeat(var(--n),minmax(0,1fr));gap:8px;max-width:calc(var(--n)*190px)}
.reel img{width:100%;display:block}.reel figcaption b{display:block;color:var(--ink);font-weight:600}.way dl{grid-template-columns:120px minmax(0,1fr);max-width:78ch}.tag{color:var(--mark);font:600 14px 'Segoe UI',sans-serif}
.pick{display:flex;gap:10px;align-items:center;font:600 16px 'Segoe UI',sans-serif;color:var(--ink);padding:10px 0;cursor:pointer}.pick input{width:20px;height:20px;accent-color:var(--mark)}.mix .six{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:12px;padding:10px 0}.mix label{margin:0}.mix select{display:block;width:100%;padding:9px;font:15px 'Segoe UI',sans-serif;color:var(--ink);background:var(--field,transparent);border:1px solid var(--line);border-radius:4px}.mix option{color:#111;background:#fff}details{color:var(--soft);font-size:15px;max-width:78ch}summary{cursor:pointer}
@media(max-width:640px){.reel{grid-template-columns:repeat(3,minmax(0,1fr))}.way dl{grid-template-columns:1fr;gap:0}.way dd{margin-bottom:8px}}
"""
SCRIPT = """
const say=document.getElementById('say'),out=document.getElementById('out'),note=document.getElementById('note');
async function give(t){out.value=t;out.hidden=false;out.focus();out.select();let ok=false;try{await navigator.clipboard.writeText(t);ok=true}catch(e){}say.textContent=ok?'Copied. Paste it into the chat.':'Select the text below, copy it and paste it into the chat.'}
const more=()=>note.value.trim()?'\\n'+note.value.trim():'';
const mix=()=>{const p=[...document.querySelectorAll('.mix select')].filter(x=>x.value).map(x=>'Take the '+x.dataset.part+' from direction '+x.value+'.');const l=document.getElementById('look');if(l&&l.checked)p.push('Use my saved look.');return p.length?'\\n'+p.join(' '):''};
document.getElementById('choose').onclick=()=>{const c=document.querySelector('input[name=way]:checked');if(!c){say.textContent='Choose one of the directions first.';return}give('I choose direction '+c.value+', "'+c.dataset.title+'".'+mix()+more())};
document.getElementById('none').onclick=()=>{if(!note.value.trim()){say.textContent='Say in a few words what felt wrong, so the next ones avoid it.';return}give('None of these directions.'+more())};
"""


def sources(ids):
    """Who made the films an idea was learned from. Without the library the numbers alone are kept."""
    try:
        import references
        known = references.films(references.library())
        return [f"{known[i]['title']}, by {known[i]['creator']}" for i in ids if i in known]
    except (ValueError, OSError): return []


def section(d, w, job, m, s, head, pick='', extra=()):
    """One direction as the person sees it: its pictures, then its parts in plain words."""
    e = lambda x: html.escape(str(x))
    cards, joins = {x['id']: x for x in m['moments']}, w['joins']
    figs = ''.join(f"<figure><img alt='{e(b['see'])}' src='{draw(b, w, job, m, s)}'><figcaption><b>{e(b['beat'])}</b>{e(b['see'])}<br>{e(cards[b['moment']]['file'])}, {b['at']:g} s</figcaption></figure>" for b in d['board'])
    edge = ' '.join(x for x in ('Opens from black.' if joins.get('fromBlack') else '', 'Ends in black.' if joins.get('toBlack') else '') if x)
    rows = [*extra, ('Why this fits', d.get('why')), ('Only your clips', d['onlyHere']), ('Where the idea came from', d.get('fromClips')), *((PARTS[k], w[k]['say'].rstrip('.')+'.'+(' '+edge if k == 'joins' and edge else '')) for k in ('colour', 'pace', 'words', 'joins', 'sound')), ('Cannot be done', '. '.join(d['cannot']))]
    made = sources(w['films'])
    return (f"<section class='way'>{head}<p class='idea'>{e(d['idea'])}</p><div class='reel' style='--n:{len(d['board'])}'>{figs}</div>"
            f"<dl>{''.join(f'<dt>{k}</dt><dd>{e(v)}</dd>' for k, v in rows if v)}</dl>"+(f"<details><summary>Where the idea was learned</summary>{'<br>'.join(map(e, made))}. Only the idea is used, never their pictures, words or drawings.</details>" if made else '')+pick+'</section>')


def borrowed(theirs):
    """What came from the person's own references, second by second."""
    return [('From your reference', '. '.join(f"{x['file']} at {x['at']:g} s, for the {PARTS[x['part']].lower()}: {x['saw'].rstrip('.')}. Used here: {x['take'].rstrip('.')}" for x in theirs)+'.')] if theirs else []


def theirs(d, own):
    """What a direction does with their profile."""
    if not own: return []
    import taste
    x = taste.record(d['taste'], own)['profile']
    return [(k, '. '.join(f"{t['level']}: {t['text'].rstrip('.')}. Here: {t['how'].rstrip('.')}" for t in x[f])+'.') for k, f in (('From your profile', 'uses'), ('Set aside from it', 'aside')) if x[f]]


def shell(title, body, script=''):
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{html.escape(title)}</title><style>{STYLE}</style></head>
<body><main>{body}</main>{f'<script>{script}</script>' if script else ''}</body></html>"""


def page(data, job, m, s, version, book):
    import ideas, taste
    card = ideas.read(ideas.card.path(job), {}) or {}
    e, own = lambda x: html.escape(str(x)), taste.of(job)
    ways, n = [], len(data['directions'])
    for i, d in enumerate(data['directions'], 1):
        head = f"{'<p class=tag>The surprise</p>' if d.get('surprise') else ''}<h2>{i}. {e(d['title'])}</h2>"
        pick = f"<label class='pick'><input type='radio' name='way' value='{i}' data-title='{e(d['title'])}'>Choose direction {i}</label>"
        x = card['ideas'][d['card']-1] if d.get('card') else None
        ways.append(section(dict(d, cannot=book[d['recipe']]['cannot']), whole(d, book), job, m, s, head, pick, ([('What we see and feel', ideas.plainly(x)), ('What it grows from', ideas.born(x, job))] if x else [])+theirs(d, own)+borrowed(d.get('theirs', []))))
    lead = f"{'Three' if n == 3 else 'Two' if n == 2 else 'One'} way{'s' if n > 1 else ''} to make this film, drawn on your own clips. The pictures are single frames in the colours of each direction, not finished shots."
    past = read(job/'directions-past.json')[-1]['words'] if (job/'directions-past.json').exists() else ''
    notes = [*([f'You said: "{past}". {data["avoids"]}'] if past else []), *([data['fewer']] if n < 3 else []), *(f'Nothing was taken from {f}: {w}' for f, w in data.get('unused', {}).items())]
    options = ''.join(f"<option value='{i}'>from {i}, {e(d['title'])}</option>" for i, d in enumerate(data['directions'], 1))
    mix = '<details class="mix"><summary>Mix the directions</summary><div class="six">'+''.join(f"<label>{name}<select data-part='{name.lower()}'><option value=''>as in my choice</option>{options}</select></label>" for name in (*PARTS.values(), 'Ending'))+'</div></details>' if n > 1 else ''
    saved = (read(job/'brief.json').get('preferences', {}).get('flavour') if (job/'brief.json').exists() else None) or {}
    look = f"<label class='pick'><input type='checkbox' id='look'>Use my saved look ({e(', '.join(k for k in saved if k != 'source'))}, from {e(saved['source']['film'])})</label>" if saved else ''
    return shell(f'Directions for your film, {version}', f"""<h1>Which film should this be?</h1><p class="lead">{lead}</p>{''.join(f"<p class='lead soft'>{e(x)}</p>" for x in notes)}{''.join(ways)}
<section class="end"><h2>Your choice</h2><p class="lead">Choosing only sets the idea. You will still see a storyboard and approve it before anything is made.</p>{mix}{look}
<label>Anything to change or add, such as slower, darker, no text, this clip must open, or a video you like<textarea id="note"></textarea></label><div class="row"><button class="main" id="choose">Copy my choice</button><button id="none">None of these</button></div>
<p id="say" class="sans" role="status"></p><textarea id="out" hidden aria-label="Text to paste into the chat"></textarea></section>""", SCRIPT)


def sheet(d, job, m, s):
    """The direction after the person's changes. It asks nothing: the storyboard is what they approve."""
    c, e = d['chosen'], lambda x: html.escape(str(x))
    import flavour
    mixed = [x[0].upper()+x[1:] for x in flavour.mixed(c['parts'])]
    extra = [('You said', ' / '.join(x['words'] for x in d['history'])), ('Mixed', '. '.join(mixed)), ('Fixed for this film', '. '.join(x['said'] for x in d.get('fixed', []))), *borrowed(d.get('theirs', []))]
    return shell(f"Your direction, {d['version']}", f"<h1>{e(c['title'])}</h1><p class='lead'>Your direction with your changes. The storyboard comes next, and that is what you approve.</p>"+section(c, c, job, m, s, '', '', [x for x in extra if x[1]]))


def offer(job):
    """Check the proposals and write the page. The same proposals give the same page."""
    p = job/'understanding/directions.json'
    data, (m, s), book = read(p), folder(job), recipes()
    bad, _ = check(data, job, m, s, book)
    if bad: raise ValueError('; '.join(bad))
    index = job/'directions-shown.json'
    shown, key = read(index) if index.exists() else [], intake.digest(p)
    if shown and shown[-1]['key'] == key and (job/shown[-1]['file']).exists(): return shown[-1]
    name = f'directions-{len(shown)+1}.html'
    (job/name).write_text(page(data, job, m, s, len(shown)+1, book), encoding='utf8')
    intake.save(index, shown+[dict(file=name, key=key)])
    return dict(file=name, key=key)


# What the person decided

def now(): return datetime.now(timezone.utc).isoformat()


def undecided(job):
    if (job/'approvals.json').exists() and 'storyboard' in read(job/'approvals.json'): raise ValueError('The storyboard is already approved. Reopen it first')


def current(job, words):
    undecided(job)
    if not words.strip(): raise ValueError("Quote the person's own words")
    p, index = job/'understanding/directions.json', job/'directions-shown.json'
    if not p.exists() or not index.exists() or read(index)[-1]['key'] != intake.digest(p): raise ValueError('These directions have not been shown yet. Resume the job to make the page')
    return read(p)


def choose(job, n, words):
    data, book = current(job, words), recipes()
    if not 1 <= n <= len(data['directions']): raise ValueError(f"Choose 1 to {len(data['directions'])}")
    import flavour
    m, _ = folder(job)
    d, old = data['directions'][n-1], read(job/'direction.json') if (job/'direction.json').exists() else {}
    chosen, fixed = describe(d, n, book), old.get('fixed', [])
    theirs = [x for x in old.get('theirs', []) if x['part'] not in {y['part'] for y in d.get('theirs', [])}]
    # What they fixed or brought themselves stays when they change their mind about the direction.
    for x in theirs: flavour.lay(chosen, x['part'], x['set'], flavour.OURS+x['file'])
    for x in fixed: flavour.fix(chosen, x, m)
    flavour.tidy(chosen)
    intake.save(job/'direction.json', dict(chosen=chosen, words=words.strip(), time=now(), version=old.get('version', 0)+1, fixed=fixed, theirs=d.get('theirs', [])+theirs, unused=old.get('unused', {}) | data.get('unused', {}), history=old.get('history', [])+[dict(words=words.strip(), time=now(), chose=n)],
                offered=[dict(recipe=x['recipe'], title=x['title']) for x in data['directions']], page=read(job/'directions-shown.json')[-1]['file']))
    if chosen.get('card'):
        import ideas
        ideas.pick(job, chosen['card'])
    return chosen


def none(job, words):
    import ideas
    data, p = current(job, words), job/'directions-past.json'
    intake.save(p, (read(p) if p.exists() else [])+[dict(words=words.strip(), time=now(), offered=[dict(recipe=x['recipe'], title=x['title']) for x in data['directions']], ideas=ideas.turned_down(job, words))])
    (job/'direction.json').unlink(missing_ok=True)
    (job/'understanding/directions.json').replace(job/f"understanding/directions-refused-{len(read(p))}.json")


def skip(job, why):
    undecided(job)
    if not why.strip(): raise ValueError('Say why no directions are needed')
    intake.save(job/'direction.json', dict(chosen=None, skipped=why.strip(), time=now()))


def waiting(job, wanted):
    """What still stops the edit: a page to answer, or no page yet for a request without an idea."""
    if (job/'direction.json').exists(): return None
    if (job/'understanding/directions.json').exists(): return 'answer'
    if (job/'directions-past.json').exists(): return 'offer'
    import ideas
    return 'offer' if wanted and not ideas.brought(job) else None        # an idea of their own needs no page


def follows(job, plan):
    """The plan must carry the direction the person chose, so the storyboard can name it."""
    p = job/'direction.json'
    chosen = read(p)['chosen'] if p.exists() else None
    told = next((x['direction'] for x in plan['decisions']['treatment'] if 'direction' in x), None)
    if chosen and (not told or told['recipe'] != chosen['recipe']): raise ValueError(f"The person chose the direction {chosen['title']}, and the plan does not follow it. Make the plan again with story.py")


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('--match', type=Path)
    a.add_argument('--check', type=Path)
    a.add_argument('--choose', nargs=2, metavar=('JOB', 'NUMBER'))
    a.add_argument('--none', type=Path)
    a.add_argument('--skip', type=Path)
    a.add_argument('--words', default='')
    a.add_argument('--why', default='')
    a = a.parse_args()
    job = Path(a.choose[0]) if a.choose else a.match or a.check or a.none or a.skip
    if not job: raise ValueError('Choose one action. See --help')
    job = job.resolve()
    if job.parent.parent != (home/'workspace/jobs').resolve(): raise ValueError('Name a job')
    if a.match:
        rows, seen = match(job, a.words)
        for x in rows:
            r = x['recipe']
            print(f"{r['id']} | {r['name']} | {r['idea']} | lends: {r['lend']}{' | used in a recent film' if x['used'] else ''}{' | seen in the frames' if x['seen'] else ''}{' | fits most pictures, so it lends a form and not an idea' if x['loose'] else ''}{' | close to their profile: '+', '.join(x['close']) if x['close'] else ''}")
            for need in r['needs']: print(f"    {need['slot']} x{need.get('count', 1)}: {need['ask']}"+(f"  [{need['test']}: {', '.join(x['slots'][need['slot']])}]" if need.get('test') else '  [look and decide]'))
        sure = sum(x['seen'] for x in rows)
        print(len(rows), 'of', len(recipes()), f'recipes are still possible, {sure} of them confirmed by looking.', '' if sure == len(rows) else 'Look at the others and answer them in understanding/looked.json')
    elif a.check:
        bad, _ = check(read(job/'understanding/directions.json'), job, *folder(job))
        if bad: raise ValueError('\n'.join(bad))
        print('The directions can be shown')
    elif a.choose: print('Chosen:', choose(job, int(a.choose[1]), a.words)['title'])
    elif a.none:
        none(job, a.words)
        print('Turned down. Write new ones that avoid what felt wrong')
    else: skip(job, a.why)


if __name__ == '__main__':
    os.chdir(root)
    try: main()
    except ValueError as e: sys.exit(str(e))
