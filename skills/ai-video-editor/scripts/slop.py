"""Measure whether a film is turning into the film anybody would get. Phase A1 of ANTI_SLOP_PLAN.md: a report, never a gate.

  python scripts/slop.py JOB             what the rules say about one film
  python scripts/slop.py --all           measure every finished film into workspace/slop/report.json
  python scripts/slop.py --page          make workspace/slop/marks.html, on which the creator marks films and moments
  python scripts/slop.py --marks FILE    compare the marks copied from that page with the report

The limits are in slop-rules.json. They are starting values from a few films. Nothing here changes a film, a plan or a job.
workspace/slop/films.json is optional and private: {"leaveOut": ["start of a job id"], "homes": ["another folder with workspace/jobs"], "names": {"start of a job id": "name"}}
Words, joins and moves painted into a picture by a script are invisible here, apart from joins made of many small pictures.
"""
import argparse, collections, html, json, os, re, statistics, subprocess, sys, tempfile
from pathlib import Path
import align, intake, moves
from runtime_paths import ff, home, root

HERE = home/'workspace/slop'
SHOWN = ('text', 'graphics', 'image')
BUILT_IN = {k+'.wav' for k in ('pop', 'impact', 'swoosh', 'click', 'glitch', 'slash')}
PIECES, NEAR = 5, 1.5                # a painted join is at least this many pictures of one family starting this close before a cut
JOLT = 8                             # frames. A jump that takes longer is a camera move
SHORTEST = 8                         # seconds. Anything shorter is a test
SAID = {'talk'}                      # films in which the words on screen are what somebody says


def read(p): return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def rules(): return read(root/'slop-rules.json')['rules']
def tracks(t, *kinds): return [l for k in t['tracks'] if k['kind'] in kinds for l in k['layers']]
def change(l, key):
    k = (l.get('keyframes') or {}).get(key) or []
    return (k[0]['value'], k[-1]['value']) if len(k) > 1 else (0, 0)


# What a film does

def painted(t):
    """Cuts covered by a picture that is painted on piece by piece, as {scene number: family}."""
    out, fps, images = {}, t['project']['fps'], tracks(t, 'image')
    for i, s in enumerate(t['scenes'][1:], 1):
        kin = collections.Counter(l['file'].split('-')[0] for l in images if max(t['scenes'][i-1]['startFrame'], s['startFrame']-NEAR*fps) <= l['startFrame'] < s['startFrame'] and '-' in l['file'])
        # What was in the shot before that belongs to the shot, not to the join.
        for l in images:
            if (a := t['scenes'][i-1]['startFrame']) <= l['startFrame'] < max(a+fps/3, s['startFrame']-NEAR*fps): kin.pop(l['file'].split('-')[0], None)
        if kin and kin.most_common(1)[0][1] >= PIECES: out[i] = 'painted '+kin.most_common(1)[0][0]
    return out


def joins(t):
    drawn = painted(t)
    drawn.update({i: 'open' for i, s in enumerate(t['scenes']) if any(l['id'] == 'open-'+s['id'] for l in tracks(t, 'image'))})
    return [(s.get('cutEffect') or {}).get('type') or (s.get('transitionIn') or {}).get('type') or drawn.get(i, 'cut') for i, s in enumerate(t['scenes'][1:], 1)]


def arrives(l, fps):
    """How something comes in: its preset, or what its keyframes do in the first half second."""
    if l.get('reveal'): return f"{l['reveal']['by']} {l['reveal']['style']}"
    p = (l.get('entrance') or {}).get('preset')
    if p and p != 'none': return p
    for key, name, least in (('opacity', 'fade', .3), ('x', 'slide', 30), ('y', 'slide', 30), ('scale', 'grow', .1)):
        k = [x['value'] for x in (l.get('keyframes') or {}).get(key, []) if x['frame'] <= fps/2]
        if len(k) > 1 and abs(k[-1]-k[0]) >= least: return name
    return None


def lines(t):
    """Lines of words on screen. Single words that appear beside each other in one shot are one line."""
    out = []
    for l in sorted(tracks(t, 'text'), key=lambda l: l['startFrame']):
        if l['id'].startswith('word-') and out and out[-1]['key'] == l['id'].rsplit('-', 1)[0]: out[-1]['text'] += ' '+l['text']
        else: out.append(dict(key=l['id'].rsplit('-', 1)[0] if l['id'].startswith('word-') else l['id'], text=l['text'].replace('\n', ' '), layer=l))
    return out


def six(c):
    """A colour with six digits, whatever way it was written."""
    c = str(c or '#ffffff').lower()
    return re.fullmatch(r'#([0-9a-f]{6})', '#'+''.join(2*x for x in c[1:]) if len(c) == 4 else c)


def pale(c):
    m = six(c)
    return bool(m) and min(int(m[1][i:i+2], 16) for i in (0, 2, 4)) >= 190


def hue(c):
    """A colour as a word, so that two nearly equal inks count as the same."""
    import colorsys
    m = six(c)
    if not m: return str(c)
    h, l, s = colorsys.rgb_to_hls(*(int(m[1][i:i+2], 16)/255 for i in (0, 2, 4)))
    if s < .15 or l > .9 or l < .1: return 'pale' if l > .7 else 'dark' if l < .3 else 'grey'
    return ('red', 'orange', 'yellow', 'green', 'green', 'cyan', 'cyan', 'blue', 'blue', 'purple', 'pink', 'red')[int(h*12) % 12]


def jolts(t):
    """Moments at which the whole picture jumps by 3% or more and stops again at once, or flashes. A long fast journey is no jolt. One blow with its rebound counts once."""
    fps, found = t['project']['fps'], [s['startFrame'] for s in t['scenes'][1:] if (s.get('cutEffect') or {}).get('type') == 'flash']
    for l in tracks(t, 'visual'):
        k = (l.get('keyframes') or {}).get('scale') or []
        runs = []       # quick steps in one direction are one movement
        for a, b in zip(k, k[1:]):
            grow, quick = b['value']/a['value']-1, b['frame']-a['frame'] <= 5
            if quick and abs(grow) >= .005 and runs and runs[-1][1] == a['frame'] and runs[-1][2]*grow > 0: runs[-1][1:] = [b['frame'], runs[-1][2]+grow]
            elif quick and abs(grow) >= .005: runs.append([a['frame'], b['frame'], grow])
        found += [l['startFrame']+b for a, b, grow in runs if b-a <= JOLT and abs(grow) >= .03]
    out = []
    for f in sorted(found):
        if not out or f-out[-1] > fps*.6: out.append(f)
    return out


def surface(t):
    """What two films can have in common to the eye. None means nothing, or too little to call a look, and never counts as alike."""
    lim = {r['id']: r['limit'] for r in rules()}
    text, j = tracks(t, 'text') if len(lines(t)) >= lim['T2']['lines'] else [], [x for x in joins(t) if x != 'cut']
    most = lambda xs: collections.Counter(xs).most_common(1)[0][0] if xs else None
    up = [l for l in tracks(t, 'visual') if change(l, 'scale')[1] > change(l, 'scale')[0]+.005]
    device = 'animation '+tracks(t, 'graphics')[[l.get('shape') for l in tracks(t, 'graphics')].index('part')]['part'] if any(l.get('shape') == 'part' for l in tracks(t, 'graphics')) else 'words behind a person' if any(l.get('behind') for l in tracks(t, *SHOWN)) else 'painting' if painted(t) else 'handwriting' if any(l.get('shape') == 'pen' for l in tracks(t, 'graphics')) else 'pages of pictures' if len(tracks(t, 'image')) > 10 else None
    return dict(lettering=most([l.get('font') or 'fallback' for l in text]), colours=most([hue(l.get('color')) for l in text]), joins=most(j),
                movement='push-in' if len(t['scenes']) >= lim['M2']['shots'] and len(up)*2 > len(t['scenes']) else None, device=device)


def filtered(l, lim):
    """A look laid over a shot, rather than a small correction."""
    f = {k: float(v) for k, v in re.findall(r'(contrast|saturate|sepia|grayscale|hue-rotate)\((-?[\d.]+)', l.get('filter') or '')}
    return not lim['colour'][0] <= f.get('saturate', 1) <= lim['colour'][1] or not lim['contrast'][0] <= f.get('contrast', 1) <= lim['contrast'][1] or any(f.get(k) for k in ('sepia', 'grayscale', 'hue-rotate'))


def plain(l):
    """Words that only stand there."""
    return l['id'].startswith('caption-') and not l.get('reveal') or not any(l.get(k) for k in ('behind', 'reveal', 'path', 'keyframes')) and (l.get('entrance') or {}).get('preset', 'none') in ('none', 'fade') and not l['id'].startswith('word-')


def alone(t):
    """The longest stretch in which nothing was added to the clip but plain words, as (first, last frame). A cut inside it is fine."""
    n, fps = t['project']['durationFrames'], t['project']['fps']
    busy = [(l['startFrame'], l['startFrame']+l['durationFrames']) for l in [*(l for l in tracks(t, 'text') if not plain(l)), *tracks(t, 'graphics', 'image'), *(l for l in tracks(t, 'visual') if any(abs(b-a) > .005 for a, b in (change(l, k) for k in ('scale', 'x', 'y'))))]]
    busy += [(s['startFrame']-fps//3, s['startFrame']+fps//3) for s in t['scenes'][1:] if s.get('cutEffect') or s.get('transitionIn')]
    best, at = (0, 0), 0
    for a, b in sorted([*busy, (n, n)]):
        if a-at > best[1]-best[0]: best = at, a
        at = max(at, b)
    return best


# The rules a program can judge

NUMBERS = set('one two three four five six seven eight nine ten eleven twelve twenty thirty hundred thousand'.split())


def clean(w): return re.sub(r'[^\w]', '', w.lower())


def concrete(text, known):
    words = re.findall(r"[^\W\d_]+", text)
    return bool(re.search(r'\d', text)) or any(w[0].isupper() and not w.isupper() for w in words[1:]) or any(w.lower() in known or w.lower() in NUMBERS for w in words)


def events(t, near):
    """[(second, what)] of everything a viewer can see or hear happen because of the edit. Only the song's own level counts, not that it plays."""
    fps, scenes, out = t['project']['fps'], t['scenes'], []
    for s, j in zip(scenes[1:], joins(t)): out.append((s['startFrame']/fps, j))
    for l in tracks(t, *SHOWN):
        # Letters and words land one after another, so each landing is an event of its own.
        for f in moves.lands(l) if l.get('reveal') else (0,): out.append(((l['startFrame']+f)/fps, 'words' if 'text' in l else 'drawing'))
    for l in tracks(t, 'audio'):
        if l['file'] in BUILT_IN or l['id'].startswith('sfx-'): out.append((l['startFrame']/fps, 'sound '+l['file']))
        k = (l.get('keyframes') or {}).get('volume') or []
        out += [((l['startFrame']+b['frame'])/fps, 'silence' if b['value'] < a['value'] else 'the music rises') for a, b in zip(k, k[1:]) if abs(b['value']-a['value']) >= .25*max(a['value'], b['value'], .01) and b['frame']-a['frame'] <= 2*near*fps]
    for l in tracks(t, 'visual'):
        for key, name in (('brightness', 'light'), ('scale', 'size'), ('rotate', 'turning')):
            k = (l.get('keyframes') or {}).get(key) or []
            out += [((l['startFrame']+(a['frame']+b['frame'])/2)/fps, name) for a, b in zip(k, k[1:]) if abs(b['value']-a['value']) > (3 if key == 'rotate' else .25*max(abs(a['value']), abs(b['value'])))]
    return sorted(out)


def told(holds, t, peak=None):
    """The two questions about the story: a turn with no event (E1), and a peak no stronger than the rest (E2). They count no effects: one plain cut is
    an event, a longer look is strength, and a film that is meant to be quiet has no peak to ask about. peak is the scene the film card names. Without it
    the turn counts, or the biggest answer."""
    import story
    lim, fps, out = {r['id']: r['limit'] for r in rules()}, t['project']['fps'], []
    scenes, all_, near = t['scenes'], events(t, lim['E1']['near']), lim['E1']['near']
    where = {s['id']: s for s in scenes}
    def here(at): return [w for s, w in all_ if abs(s-at) <= near]
    def second(p): return where[p['sceneId']]['startFrame']/fps+p.get('at', 0) if p and p.get('sceneId') in where else None
    turn, big = holds.get('turn') or {}, story.biggest(holds['questions']) or {}
    for name, p in [('the turn', turn)]+[(f'the answer to "{q["ask"]}"', q['paid']) for q in holds['questions'] if q.get('paid')]:
        at = second(p)
        if at is not None and not here(at) and not str(p.get('by', '')).strip(): out.append(dict(rule='E1', says=f'nothing is seen or heard at {at:.1f} s, {name}', at=[[round(max(0, at-near), 2), round(at+near, 2)]]))
    if holds.get('quiet') or len(scenes) < lim['E2']['shots']: return out
    s = next((where[k] for k in (peak, turn.get('sceneId'), (big.get('paid') or {}).get('sceneId')) if k in where), None)
    if not s: return out
    a, b = s['startFrame']/fps-near, (s['startFrame']+s['durationFrames'])/fps
    longer = s['durationFrames'] >= lim['E2']['longer']*statistics.median(x['durationFrames'] for x in scenes)
    # What happens here and nowhere else in the film sets the peak apart. It must be seen, because many people watch without sound.
    own = {w for x, w in all_ if a <= x < b}-{w for x, w in all_ if not a <= x < b}-{'cut'}
    heard = {w for w in own if w in ('silence', 'the music rises') or w.startswith('sound ')}
    if not longer and own <= heard: out.append(dict(rule='E2', says=f"the peak at {a+near:.1f} s gets {s['durationFrames']/fps:.1f} s, and nothing to see that other places do not get too"+('. Only the sound marks it' if heard else ''), at=[[round(s['startFrame']/fps, 2), round((s['startFrame']+s['durationFrames'])/fps, 2)]]))
    return out


def advised(holds, t, peak=None):
    """told() as questions for the editor, with ways to answer them. It never holds a film back."""
    law = {r['id']: r for r in rules()}
    return [f"{x['says'][0].upper()+x['says'][1:]}. {law[x['rule']]['question']} For example: {'; '.join(w[0].lower()+w[1:] for w in law[x['rule']]['ways'])}" for x in told(holds, t, peak)]


def judge(t, known=frozenset(), earlier=(), spoken=()):
    """[{rule, says, at}] for one timeline. spoken is [(word, second it is said)]. at holds the seconds it is about. earlier is [(name, surface)] of the last approved films."""
    lim, out = {r['id']: r['limit'] for r in rules()}, []
    fps, scenes = t['project']['fps'], t['scenes']
    span = lambda x: [round(x['startFrame']/fps, 2), round((x['startFrame']+x['durationFrames'])/fps, 2)]
    def say(rule, says, at): out.append(dict(rule=rule, says=says, at=[span(x) if isinstance(x, dict) else x for x in at]))

    said, words = t['project'].get('id') in SAID, lines(t)
    if not said:
        for rule in ('W1', 'W2'):
            for l in words:
                if any(re.search(p, l['text'].lower().replace('’', "'")) for p in lim[rule]['phrases']): say(rule, f'"{l["text"]}"', [l['layer']])
        pens = any(l.get('shape') == 'pen' for l in tracks(t, 'graphics'))      # handwriting is drawn, so what it says is unknown here
        if len(words) >= lim['W3']['lines'] and not pens and not any(concrete(l['text'], known) for l in words): say('W3', f'{len(words)} lines and none names anything from the clips', [l['layer'] for l in words])

    text = tracks(t, 'text')
    bare = [l for l in text if not l.get('font') or not l.get('color') or (l['id'].startswith('caption-') and (l['font'], l['color'], l.get('y')) == ('sans', '#ffffff', 1330))]
    if len(bare) >= lim['T1']['layers']: say('T1', f'{len(bare)} of {len(text)} texts use what the program falls back on', bare)
    usual = [l for l in words if l['layer'].get('font') == 'serif' and pale(l['layer'].get('color')) and arrives(l['layer'], fps) == 'fade']
    if len(words) >= lim['T2']['lines'] and len(usual) > lim['T2']['share']*len(words): say('T2', f'{len(usual)} of {len(words)} lines', [l['layer'] for l in usual])
    mid = t['project']['width']/2
    centred = [l for l in words if l['layer'].get('align') == 'center' and abs(l['layer'].get('x', 0)+(l['layer'].get('width') or 0)/2-mid) < 25]
    if len(words) >= lim['T3']['lines'] and len(centred) > lim['T3']['share']*len(words): say('T3', f'{len(centred)} of {len(words)} lines', [l['layer'] for l in centred])
    loud = [l for l in text if l.get('font') in ('heavy', 'sans', None) and l['text'].isupper() and arrives(l, fps) in ('pop', 'swish', 'grow')]
    if len(text) >= lim['T4']['lines'] and len(loud) > lim['T4']['share']*len(text) and any(hue(l.get('color')) == 'yellow' for l in text): say('T4', f'{len(loud)} of {len(text)} texts', loud)

    # The word that is leaned on, in another typeface each time. A second script, and words that travel around a head once, are no choice of style.
    kin = {}
    for l in text:
        if l['id'].startswith('word-') and l.get('font') != 'hindi': kin.setdefault(l['id'].rsplit('-', 1)[0], []).append(l)
    odd = [[l for l in p if l.get('font') == least] for p in kin.values() for c in [collections.Counter(l.get('font') for l in p)] if len(c) > 1 for least in [c.most_common()[-1][0]]]
    faces = {l.get('font') for l in text if l.get('font') != 'hindi' and not l['id'].startswith('round-')}
    if len(odd) >= lim['T6']['phrases'] or len(faces) > lim['T6']['faces']: say('T6', f'{len(odd)} phrases set one word in another typeface' if len(odd) >= lim['T6']['phrases'] else f'{len(faces)} typefaces: {", ".join(sorted(map(str, faces)))}', [l for p in odd for l in p] or text)

    j = joins(t)
    # A join made out of the film's own pictures is not a ready-made one.
    kind, n = next(iter(collections.Counter(x for x in j if x != 'cut' and not x.startswith(lim['M1']['own'])).most_common(1)), (None, 0))
    if len(j) >= lim['M1']['joins'] and n > lim['M1']['share']*len(j): say('M1', f'{kind} at {n} of {len(j)} joins', [[round(max(0, s['startFrame']/fps-.7), 2), round(s['startFrame']/fps+.7, 2)] for s, x in zip(scenes[1:], j) if x == kind])
    moved = [(b/a-1, l) for l in tracks(t, 'visual') for a, b in [change(l, 'scale')] if a and abs(b/a-1) > .005]
    push = [l for g, l in moved if g > 0]
    if len(scenes) >= lim['M2']['shots'] and len(push) > lim['M2']['share']*len(scenes): say('M2', f'{len(push)} of {len(scenes)} shots', push)
    alike = max(([(g, l) for g, l in moved if 0 <= g-x <= lim['M3']['within']] for x, _ in moved), key=len, default=[])
    if len(alike) >= lim['M3']['shots']: say('M3', f'{len(alike)} shots move by {min(g for g, _ in alike):.1%} to {max(g for g, _ in alike):.1%}', [l for _, l in alike])
    skip = {f for f in painted(t).values()}
    come = [(arrives(l, fps), l) for l in tracks(t, *SHOWN) if 'painted '+str(l.get('file', '')).split('-')[0] not in skip]
    come = [(a, l) for a, l in come if a]
    kind, n = next(iter(collections.Counter(a for a, _ in come).most_common(1)), (None, 0))
    if len(come) >= lim['M4']['layers'] and n > lim['M4']['share']*len(come): say('M4', f'{kind} for {n} of {len(come)} things', [l for a, l in come if a == kind])
    hits = jolts(t)
    if len(hits) > lim['M6']['most']: say('M6', f'{len(hits)} jolts of the whole picture', [[round(f/fps, 2), round(f/fps+.5, 2)] for f in hits])

    chased = [l for l in tracks(t, 'visual') if len({k['value'] for k in (l.get('keyframes') or {}).get('x', [])}) >= lim['M9']['keys']]
    if len(chased) >= lim['M9']['shots'] and len(chased) >= lim['M9']['share']*len(scenes): say('M9', f'{len(chased)} of {len(scenes)} shots', chased)
    strong = [l for l in tracks(t, 'visual') if filtered(l, lim['L5'])]
    if len(strong) >= lim['L5']['shots'] and len(strong) > lim['L5']['share']*len(scenes): say('L5', f'{len(strong)} of {len(scenes)} shots', strong)
    # Where drawn pictures cover most of a film they are the film, not an addition to it.
    drawnover = len({f for l in tracks(t, 'image') for f in range(l['startFrame'], l['startFrame']+l['durationFrames'])}) > .6*t['project']['durationFrames']
    if t['project']['durationFrames'] >= lim['R6']['film']*fps and not drawnover:
        a, b = alone(t)
        if (b-a)/fps < lim['R6']['rest']: say('R6', f'the longest stretch left alone is {(b-a)/fps:.1f} s', [[0, round(t['project']['durationFrames']/fps, 2)]])

    images, drawn = tracks(t, 'image'), [l for l in tracks(t, 'graphics') if (l.get('width') or 0) < t['project']['width'] or l.get('shape') == 'part']
    made = {l.get('sceneId') for l in [*images, *drawn, *(l for l in tracks(t, 'visual', *SHOWN) if l.get('behind') or l.get('cutout'))]}
    made = len(made) > 1 or len(made) == len(scenes)          # once in a long film is an exception, not the film
    if not said and not made and not text and len(scenes) >= lim['S4']['shots']: say('S4', f'{len(scenes)} clips, no words, drawings or layers', scenes)
    travel = [l for l in tracks(t, 'visual') if any(abs(b-a) > .005 for a, b in (change(l, k) for k in ('scale', 'x', 'y')))]
    if text and not made and len(scenes) >= lim['M8']['shots'] and len(travel) > lim['M8']['share']*len(scenes): say('M8', f'{len(travel)} of {len(scenes)} shots pan or zoom, and nothing else happens in the film', travel)
    kin = {}
    for l in drawn:       # one animation again and again wears out like any other treatment
        if l.get('shape') == 'part': kin.setdefault('the part '+l['part'], {}).setdefault(l['sceneId'], l)
    for l in tracks(t, 'visual', *SHOWN):
        if l.get('mask'): kin.setdefault('a picture seen through '+dict(person='a person', text='words').get(l['mask']['kind'], 'a shape'), {}).setdefault(l['sceneId'], l)
    for l in images:
        f = l['file'].split('-')[0]
        if '-' in l['file'] and 'painted '+f not in skip: kin.setdefault(f, {}).setdefault(l['sceneId'], l)
    for f, at in kin.items():
        if len(at) >= lim['M7']['shots'] and len(at) >= lim['M7']['share']*len(scenes):       # the first two times it is still new
            say('M7', f'"{f}" in {len(at)} of {len(scenes)} shots', [x for x in scenes if x['id'] in at][2:])

    early = []
    for l in text if spoken else ():
        begin, stop = l['startFrame']/fps, (l['startFrame']+l['durationFrames'])/fps
        later, times = [x for x in spoken if begin-.3 <= x[1] <= stop+1], []
        for w in map(clean, l['text'].split()):
            i = next((i for i, x in enumerate(later) if clean(x[0]) == w), None)
            if i is None: break
            times.append(later[i][1]); later = later[i+1:]
        if times and l.get('reveal'):       # each word is judged by its own landing
            ahead = max(t-begin-f/fps for t, f in zip(times, moves.lands(l)))
            if ahead > lim['T5']['early']: early.append((ahead, ahead, l))
        elif times and (times[0]-begin > lim['T5']['early'] or times[-1]-begin > lim['T5']['ahead']): early.append((times[0]-begin, times[-1]-begin, l))
    if early: say('T5', f'{len(early)} of {len(text)} texts, up to {max(e[0] for e in early):.1f} s before their first word and {max(e[1] for e in early):.1f} s before their last', [e[2] for e in early])
    size = lambda l: (l.get('width') or 0)*(l.get('height') or 0)/(t['project']['width']*t['project']['height'])
    ink = text+[l for l in drawn if l.get('shape') == 'pen']
    def under(p, l): return p['startFrame'] < l['startFrame']+l['durationFrames'] and l['startFrame'] < p['startFrame']+p['durationFrames'] and p.get('x', 0)-20 <= l.get('x', 0) <= p.get('x', 0)+(p.get('width') or 0) and p.get('y', 0)-20 <= l.get('y', 0) <= p.get('y', 0)+(p.get('height') or 0)
    patch = [p for p in drawn if p.get('shape') in ('paint', 'card') and 0 < size(p) < lim['L4']['largest'] and any(under(p, l) for l in ink)]
    if patch: say('L4', f'{len(patch)} of them', patch)

    long = [s['durationFrames']/fps for s in scenes]
    if len(long) >= lim['R1']['shots'] and statistics.pstdev(long)/statistics.mean(long) < lim['R1']['variation']: say('R1', f'lengths vary by only {statistics.pstdev(long)/statistics.mean(long):.0%}', scenes)
    sound, total = tracks(t, 'audio'), t['project']['durationFrames']
    song = max((l for l in sound if not l['file'].startswith('voice') and l['file'] not in BUILT_IN), key=lambda l: l['durationFrames'], default=None)
    if not said and song and song['durationFrames'] >= lim['R2']['share']*total and len({k['value'] for k in (song.get('keyframes') or {}).get('volume', [])}) < 2: say('R2', 'its volume never changes. The song itself may still rise and fall', [song])
    up = [l for l in sound if l['file'] not in BUILT_IN and (l.get('volume') or 1) >= lim['R4']['volume']]
    if up: say('R4', f'{len(up)} recordings played at up to {max(l["volume"] for l in up):g} times their level', up)
    hits = [l for l in sound if l['file'] in BUILT_IN or l['id'].startswith('sfx-')]
    kind, n = next(iter(collections.Counter(l['file'] for l in hits).most_common(1)), (None, 0))
    if len(hits) >= lim['R3']['sounds'] and n > lim['R3']['share']*len(hits): say('R3', f'{kind} for {n} of {len(hits)} sounds', [l for l in hits if l['file'] == kind])

    hurried = []
    for s in scenes if not said else ():
        end = s['startFrame']+s['durationFrames']
        last = max((l for l in text if l['sceneId'] == s['id'] and not l.get('acrossCuts')), key=lambda l: l['startFrame'], default=None)
        if last:
            size = lambda k: (last.get(k) or {}).get('durationFrames', 0)
            rest = (min(end, last['startFrame']+last['durationFrames'])-last['startFrame']-size('entrance')-moves.done(last)-size('exit'))/fps
            if rest < lim['F1']['rest']: hurried.append((rest, last))
    if len(hurried) >= lim['F1']['shots']: say('F1', f'{len(hurried)} shots, the shortest rest {min(r for r, _ in hurried):.1f} s', [l for _, l in hurried])

    mine = surface(t)
    for name, other in list(earlier)[:lim['X1']['films']]:
        both = [k for k, v in mine.items() if v and v == other.get(k)]
        if len(both) >= lim['X1']['shared']: say('X1', f'{", ".join(both)} as in "{name}"', [[0, round(total/fps, 2)]])
    return out


# Finding films

def settings(): return read(HERE/'films.json') if (HERE/'films.json').exists() else {}


def title(job, t):
    p = read(job/'plan.json') if (job/'plan.json').exists() else {}
    return next((x['title'] for x in p.get('decisions', {}).get('treatment', []) if x.get('title')), None) or t['project'].get('id') or job.parent.name[:8]


def known(job):
    """Words from the cards of the clips and names in the request, so that a line can be seen to name something."""
    p, b = job/'understanding/moments.json', job/'brief.json'
    names = frozenset(w.lower() for w in re.findall(r"(?<=[a-z,] )[A-Z][a-z]{2,}", read(b).get('request', ''))) if b.exists() else frozenset()
    if not p.exists(): return names
    return names | frozenset(w.lower() for m in read(p)['moments'] for w in re.findall(r'[^\W\d_]{5,}', ' '.join(str(m.get(k, '')) for k in ('what', 'people', 'subject'))))


def spoken(job, t):
    """[(word, second in the film)] of everything said. Only word beginnings measured on the sound are used: an estimate would hide the fault.
    Older jobs have none, so they are measured here once and kept in workspace/slop/words. Without scripts/align.py's tool this is empty."""
    if not (job/'voice.json').exists() or not (job/'understanding/speech.json').exists(): return []
    voices, clips, fps, out = read(job/'voice.json'), read(job/'understanding/speech.json')['clips'], t['project']['fps'], []
    for name, v in voices.items():
        c = clips.get(v.get('source'))
        if not c or not c.get('words') or any('onset' in w for w in c['words']): continue
        keep = HERE/'words'/f"{v['sha256'][:12]}.json"
        if not keep.exists():
            if not Path(v['file']).exists(): continue
            with tempfile.TemporaryDirectory() as d:
                wav = Path(d)/'voice.wav'
                subprocess.run([str(ff), '-v', 'error', '-i', v['file'], '-ar', '16000', '-ac', '1', '-c:a', 'pcm_s16le', str(wav)], check=True)
                align.add([(wav, c)])
            if not any('onset' in w for w in c['words']): continue
            keep.parent.mkdir(parents=True, exist_ok=True)
            intake.save(keep, c['words'])
        clips[v['source']] = dict(c, words=read(keep))
    for l in tracks(t, 'audio'):
        first = (l.get('sourceStartFrame') or 0)/fps
        for w in clips.get((voices.get(l['file']) or {}).get('source'), {}).get('words') or []:
            if 'onset' in w and first <= w['onset'] < first+l['durationFrames']/fps: out.append((w['text'], round(w['onset']-first+l['startFrame']/fps, 2)))
    return sorted(out, key=lambda x: x[1])


def films():
    """The finished or planned films, oldest first, one for each: the approved copy, else the newest."""
    own, best = settings(), {}
    for h in [home, *map(Path, own.get('homes', []))]:
        for p in (home/h/'workspace/jobs').glob('*/v*/timeline.json'):
            job, name = p.parent, p.parent.parent.name
            t, b = read(p), read(p.parent/'brief.json') if (p.parent/'brief.json').exists() else {}
            raw = str(b.get('raw', ''))
            if b.get('mode') == 'rough' or 'samples' in raw or any(name.startswith(x) for x in own.get('leaveOut', [])): continue
            if t['project']['durationFrames']/t['project']['fps'] < SHORTEST: continue
            state = read(job/'state.json') if (job/'state.json').exists() else {}
            ok = read(job/'approvals.json').get('preview') if (job/'approvals.json').exists() else None
            film = job/state['preview'] if state.get('preview') and (job/state['preview']).exists() else None
            key = t['project'].get('id'), raw, tuple(sorted({l.get('font') or '' for l in tracks(t, 'text')}))
            rank = bool(ok), bool(film), p.stat().st_mtime
            if key not in best or rank > best[key][0]:
                called = next((v for k, v in own.get('names', {}).items() if name.startswith(k)), None) or title(job, t)
                best[key] = rank, dict(id=name[:8], name=called, job=job, timeline=t, approved=bool(ok), film=film, time=p.stat().st_mtime)
    return sorted((f for _, f in best.values()), key=lambda f: f['time'])


def measured():
    out, past = [], []
    for f in films():
        t = f['timeline']
        # A new version of a film may look like the old one.
        found = judge(t, known(f['job']), [(n, s) for n, s in reversed(past) if n != f['name']], spoken(f['job'], t))
        s = surface(t)
        out.append(dict(id=f['id'], name=f['name'], approved=f['approved'], film=str(os.path.relpath(f['film'], HERE)).replace('\\', '/') if f['film'] else None, seconds=round(t['project']['durationFrames']/t['project']['fps'], 2),
                        shots=len(t['scenes']), surface=s, found=found))
        if f['approved']: past.append((f['name'], s))
    return out


# The creator's marks

def page(report):
    """One page without any verdict of ours on it, so that the marks stay the creator's own."""
    show = sorted((f for f in report if f['film']), key=lambda f: f['id'])
    cards = ''.join(f'''<article data-id="{f['id']}"><h2>{html.escape(f['name'])}</h2><video src="{html.escape(f['film'])}" controls preload="metadata" playsinline></video>
<div class="row" role="group" aria-label="The whole film"><button data-v="generic">Generic</button><button data-v="between">In between</button><button data-v="mine">Mine</button></div>
<button class="mark">Mark this moment as generic</button><ul></ul></article>''' for f in show)
    return (Path(__file__).with_name('slop-marks.html')).read_text(encoding='utf8').replace('<!--FILMS-->', cards).replace('<!--COUNT-->', str(len(show)))


def inside(at, spans, slack=.5): return any(a-slack <= at <= b+slack for a, b in spans)


def compare(report, marks, cases=()):
    """How the rules agree with the creator. A rule that covers a whole film meets every moment in it, so meeting proves little.
    cases say which rules name the fault the creator described: [{id, at, rules}], with no rules where only a person can see it. Those decide."""
    strong, by, out = {r['id']: r['strength'] for r in rules()}, {f['id']: f for f in report}, dict(films=[], moments=[], wrong=[])
    odd = set(marks['films'])-set(by)
    if odd: raise ValueError(f'The marks name films that are not in the report: {", ".join(sorted(odd))}')
    for k, m in marks['films'].items():
        f, verdict = by[k], m.get('film')
        hit = sorted({x['rule'] for x in f['found']})
        if verdict: out['films'].append(dict(name=f['name'], creator=verdict, rules=hit))
        if verdict == 'mine': out['wrong'] += [dict(name=f['name'], rule=r) for r in hit if strong[r] == 'refuse']
        for x in m.get('moments', []):
            steps = [i/10 for i in range(round(f['seconds']*10))]
            covered = sum(any(inside(s, y['at'], 0) for y in f['found']) for s in steps)/max(1, len(steps))
            out['moments'].append(dict(name=f['name'], at=x['at'], words=x.get('words', ''), rules=sorted({y['rule'] for y in f['found'] if inside(x['at'], y['at'])}), covered=round(covered, 2)))
            want = next((c['rules'] for c in cases if c['id'] == k and abs(c['at']-x['at']) < .05), None)
            if want is not None: out['moments'][-1].update(wanted=want, right=bool(set(want) & set(out['moments'][-1]['rules'])))
    met = sum(bool(m['rules']) for m in out['moments'])
    luck = sum(m['covered'] for m in out['moments'])
    out['score'] = dict(met=met, of=len(out['moments']), byChance=round(luck, 1), refusedMine=len(out['wrong']))
    if cases: out['score']['right'] = met = sum(bool(m.get('right')) for m in out['moments'])
    out['passes'] = len(out['moments']) >= 5 and met >= .8*len(out['moments']) and not out['wrong']
    return out


def show(f):
    names = {r['id']: r for r in rules()}
    print(f"\n{f['name']} ({f['id']}, {f['seconds']} s, {f['shots']} shots{', approved' if f['approved'] else ''})")
    for x in f['found']: print(f"  {names[x['rule']]['strength']:7}{x['rule']}  {names[x['rule']]['name']}: {x['says']}")
    if not f['found']: print('  no rule fires')


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('job', type=Path, nargs='?')
    a.add_argument('--all', action='store_true')
    a.add_argument('--page', action='store_true')
    a.add_argument('--marks', type=Path)
    a = a.parse_args()
    if sum(map(bool, (a.job, a.all, a.page, a.marks))) != 1: raise ValueError('Give one job, --all, --page or --marks FILE')
    if a.job:
        job = a.job.resolve()
        t = read(job/'timeline.json')
        past = [(f['name'], surface(f['timeline'])) for f in reversed(films()) if f['approved'] and f['name'] != title(job, t) and f['time'] < (job/'timeline.json').stat().st_mtime]
        show(dict(id=job.parent.name[:8], name=title(job, t), approved=False, seconds=round(t['project']['durationFrames']/t['project']['fps'], 2), shots=len(t['scenes']), found=judge(t, known(job), past, spoken(job, t))))
        return print('\nA report only. Rules marked look, and those that need the film card, were not judged.')
    HERE.mkdir(parents=True, exist_ok=True)
    if a.marks:
        marks = read(a.marks)
        out = compare(measured(), marks, read(HERE/'cases.json') if (HERE/'cases.json').exists() else ())
        intake.save(HERE/'marks.json', marks)
        intake.save(HERE/'comparison.json', out)
        return print(json.dumps(out, ensure_ascii=False, indent=1))
    report = measured()
    intake.save(HERE/'report.json', dict(films=report))
    if a.page:
        (HERE/'marks.html').write_text(page(report), encoding='utf8')
        return print(HERE/'marks.html')
    for f in report: show(f)
    count = collections.Counter(r for f in report for r in {x['rule'] for x in f['found']})
    print(f'\n{len(report)} films. Fired in:', ', '.join(f'{k} {v}' for k, v in sorted(count.items())))


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'): sys.stdout.reconfigure(encoding='utf8')
    try: main()
    except (ValueError, OSError) as e: sys.exit(str(e))
