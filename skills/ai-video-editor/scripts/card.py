"""The film card: what makes this film this person's and nobody else's, decided before any plan. Phase A2 of ANTI_SLOP_PLAN.md.

  python scripts/card.py JOB                        check the card, and the plan against it when there is one
  python scripts/card.py JOB --colours CLIP SECOND  the colours really in a frame, to choose from

Claude writes JOB/understanding/card.json, once, in this order:

  obvious   the five films anybody would get for this request, most likely first. Each: chance (0 to 1), opening, ending, words,
            device, joins. opening and ending are moment ids when there is a moments.json. words is the line it would carry, or "".
            joins is the usual join: cut, dissolve, fade ... Write these before any idea of your own. This film may share at most two of the five parts with any one.
  ideas     three, each {idea, thing, clip, at}: one sentence that names a thing seen in that clip at that second. Mark the one that is made with
            chosen: true. Leave ideas out when the person was shown three directions, because those are the three.
            New jobs (ideas: true in brief.json) hold more here, and brought, limit, pairings and library too. The top of ideas.py lists it
  made      the one thing made for this film out of its own clips: {what, thing, clip, at, shots, rests}. shots are the numbers of the shots that have it, and
            rests says why the others go without. Add files, a list, when it lives inside a clip or picture a script made. Or {none: why the clips carry the film alone}, which the person is told
  sources   where each look comes from: {colours: {"#aabbcc": SOURCE}, fonts: {"serif": SOURCE}, place: SOURCE}, only for what the plan uses.
            SOURCE is one of {thing, clip, at} for something in frame, {said: "their exact words"}, or {subject: "what it has to do with what the film is about"}
  movement  {way, means}: the one way things move here, and what it says
  peak      {shot, what}: the one moment that gets the strongest effect
  ends      how the first and the last picture answer each other

The program checks that clips, seconds, colours and quotes are real and that the plan keeps to the card. It cannot judge whether an idea is good.
"""
import argparse, colorsys, html, json, re, subprocess, sys
from pathlib import Path
import numpy as np
import taste, typefaces
from runtime_paths import ff, root

PARTS = ('opening', 'ending', 'words', 'device', 'joins')
FIELDS = {'obvious', 'ideas', 'made', 'sources', 'movement', 'peak', 'ends'}
NEW = {'brought', 'limit', 'tone', 'pairings', 'library'}        # what a job with ideas: true holds as well. See ideas.py
# Praise is not a reason. A source made of nothing else says nothing.
EMPTY = set('''cinematic aesthetic premium emotional emotion vibe vibes engaging dynamic modern clean beautiful stunning nostalgic nostalgia elegant classy
professional looks look feels feel good nice great best style stylish warm mood moody readable legible it is the a an and for very more film video this that
fits fit suits suit with of to in on makes make because so simple minimal minimalist trendy popular standard default classic timeless'''.split())
PLAIN = {'the', 'and', 'with', 'for', 'that', 'this', 'from', 'over', 'into', 'their', 'your', 'one', 'who', 'its', 'then', 'are', 'was', 'has'}


def read(p): return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def words(s): return re.findall(r"[^\W_]+", str(s).lower())
def empty(s): return not [w for w in words(s) if w not in EMPTY]
def content(s): return {w[:-1] if w.endswith('s') and len(w) > 3 else w for w in words(s) if len(w) > 2 and w not in PLAIN}
def path(job): return job/'understanding/card.json'
def limit(rule, key): return next(r['limit'][key] for r in read(root/'slop-rules.json')['rules'] if r['id'] == rule)


# What is really in a frame

def media(job):
    """{name in the job: (file, seconds, or None for a still)} of the pictures the person gave."""
    out, files = {}, read(job/'sources.json') if (job/'sources.json').exists() else {}
    seconds = {Path(m['file']).name: None if m.get('kind') == 'still' else float(m['format'].get('duration') or 0) for m in read(job/'media.json') if m.get('kind') in ('video', 'still')} if (job/'media.json').exists() else {}
    for name, s in seconds.items():
        out[name] = next((p for p in (job/'assets'/name, Path(files.get(name, ''))) if p.is_file()), None), s
    return out


def frame(file, at, still=False):
    """A small picture of one second, as rows of red, green and blue from 0 to 1."""
    raw = subprocess.run([str(ff), '-v', 'error', *([] if still else ['-ss', str(at)]), '-i', str(file), '-frames:v', '1', '-vf', 'scale=96:96', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], capture_output=True, check=True).stdout
    if len(raw) != 96*96*3: raise ValueError(f'{Path(file).name} has no picture at {at} s')
    return np.frombuffer(raw, np.uint8).reshape(-1, 3)/255


def parse(c):
    c = str(c or '').lower()
    if re.fullmatch('#[0-9a-f]{3}', c): c = '#'+''.join(2*x for x in c[1:])
    return c if re.fullmatch('#[0-9a-f]{6}', c) else None


def split(rgb): return np.array([colorsys.rgb_to_hls(*p) for p in rgb])


def there(colour, pixels):
    """Whether a colour is really in the frame. It may be lighter or darker than the thing, so that it can be read, but not another colour."""
    h, l, s = colorsys.rgb_to_hls(*(int(colour[i:i+2], 16)/255 for i in (1, 3, 5)))
    p = split(pixels)
    if s < .15 or l > .93 or l < .07:      # white, black and greys are judged by how light they are
        return float(np.mean((np.abs(p[:, 1]-l) < .15) & ((p[:, 2] < .3) | (p[:, 1] > .85) | (p[:, 1] < .15)))) >= .01
    d = np.abs(p[:, 0]-h)
    return float(np.mean((np.minimum(d, 1-d) < 18/360) & (p[:, 2] > .15) & (p[:, 1] > .06) & (p[:, 1] < .95))) >= .004


def colours(pixels, most=8):
    """The main colours of a frame and how much of it each fills. A small bright thing is listed even when it fills little."""
    q = split(pixels)
    key = [(-1, int(l*4)) if s < .15 or l > .93 or l < .07 else (int(h*18), int(l*3)) for h, l, s in q]
    out = []
    for k in set(key):
        at = [i for i, x in enumerate(key) if x == k]
        if len(at) >= .004*len(key):
            strong = sorted(at, key=lambda i: -np.ptp(pixels[i]))[:max(1, len(at)//5)] if k[0] >= 0 else at      # the thing itself, not its dusty edge
            c = np.median(pixels[strong], 0)
            out.append(('#'+''.join(f'{round(x*255):02x}' for x in c), len(at)/len(key), k[0] >= 0))
    out.sort(key=lambda x: -x[1]*(3 if x[2] else 1))
    return [(c, round(share, 3)) for c, share, _ in out[:most]]


# The card alone

def seen(x, files, name):
    """Problems with a thing said to be in a clip at a second."""
    bad = []
    if empty(x.get('thing', '')): bad.append(f'{name}: name the thing in the picture')
    clip, at = x.get('clip'), x.get('at')
    if clip not in files: bad.append(f'{name}: there is no clip {clip}')
    elif files[clip][1] is not None and not (isinstance(at, (int, float)) and 0 <= at <= files[clip][1]): bad.append(f'{name}: {clip} has no second {at}')
    return bad


def source(x, files, said, name, colour=None):
    if not isinstance(x, dict): return [f'{name}: a source is {{thing, clip, at}}, {{said}} or {{subject}}']
    if 'said' in x: return [] if taste.plain(x['said']) and any(f" {taste.plain(x['said'])} " in f' {s} ' for s in said) else [f"{name}: they never said \"{x['said']}\" about this film"]
    if 'subject' in x: return [f'{name}: "{x["subject"]}" is praise. Say what it has to do with what the film is about'] if empty(x['subject']) else []
    bad = seen(x, files, name)
    if not bad and colour and files[x['clip']][0]:
        got = frame(files[x['clip']][0], x.get('at', 0), files[x['clip']][1] is None)
        if not there(colour, got): bad.append(f"{name}: that colour is not in {x['clip']} at {x.get('at', 0)} s. In it are {', '.join(c for c, _ in colours(got, 5))}")
    return bad


def trio(ideas, files):
    """Three ideas, each naming a different thing that is really in a clip."""
    if len(ideas) != 3: return ['write three ideas']
    bad = []
    for i, x in enumerate(ideas, 1):
        bad += seen(x, files, f'idea {i}')
        if not content(x.get('thing', '')) & content(x.get('idea', '')): bad.append(f'idea {i}: the sentence must name the thing')
    if len({' '.join(sorted(content(x.get('thing', '')))) for x in ideas}) < 3: bad.append('two ideas grow from the same thing')
    return bad


def alone(card, job):
    """What is missing or untrue on the card itself."""
    import ideas as source_of
    files, said, bad, new = media(job), taste.spoken(job), [], source_of.wanted(job)
    fields = FIELDS | NEW if new else FIELDS
    if not isinstance(card, dict) or set(card)-fields: return ['the card may hold only '+', '.join(sorted(fields))]
    cards = {m['id'] for m in read(job/'understanding/moments.json')['moments']} if (job/'understanding/moments.json').exists() else set()

    odd = card.get('obvious') or []
    if len(odd) != 5: bad.append('write the five films anybody would get, in obvious')
    for i, o in enumerate(odd, 1):
        gone = [k for k in PARTS if k != 'words' and not str(o.get(k) or '').strip()]+([] if isinstance(o.get('words'), str) else ['words'])
        if gone: bad.append(f'obvious {i}: missing {", ".join(gone)}')
        if not isinstance(o.get('chance'), (int, float)) or not 0 < o['chance'] <= 1: bad.append(f'obvious {i}: chance is between 0 and 1')
        if cards: bad += [f'obvious {i}: {k} must be the id of a moment' for k in ('opening', 'ending') if o.get(k) and o[k] not in cards]
    if len(odd) == 5 and len({tuple(str(o.get(k)) for k in PARTS) for o in odd}) < 5: bad.append('two of the five obvious films are the same')

    offered = (job/'direction.json').exists() and len(read(job/'direction.json').get('offered', [])) == 3
    ideas = card.get('ideas') or []
    if new or ideas or not offered:
        bad += source_of.problems(job, card, True) if new else trio(ideas, files)
        if len(ideas) == 3 and sum(bool(x.get('chosen')) for x in ideas) != 1: bad.append('mark the one idea that is made with chosen')

    m = card.get('made') or {}
    if 'none' in m:
        if len(words(m['none'])) < 8 or empty(m['none']): bad.append('made: none needs a real reason, because the person is told')
    else:
        bad += seen(m, files, 'made')
        if empty(m.get('what', '')): bad.append('made: say what is made')
        if not m.get('shots') or not all(isinstance(n, int) for n in m['shots']): bad.append('made: shots lists the numbers of the shots that have it')
    v, p = card.get('movement') or {}, card.get('peak') or {}
    if empty(v.get('way', '')) or empty(v.get('means', '')): bad.append('movement: say the way and what it means')
    if not isinstance(p.get('shot'), int) or empty(p.get('what', '')): bad.append('peak: give the shot and what happens')
    if len(words(card.get('ends', ''))) < 6: bad.append('ends: say how the first and the last picture answer each other')
    s = card.get('sources') or {}
    if set(s)-{'colours', 'fonts', 'place'}: bad.append('sources holds colours, fonts and place')
    for c, x in (s.get('colours') or {}).items():
        if not parse(c): bad.append(f'sources: {c} is not a colour such as #aabbcc')
        else: bad += source(x, files, said, c, parse(c))
    for f, x in (s.get('fonts') or {}).items(): bad += source(x, files, said, f)
    if 'place' in s: bad += source(s['place'], files, said, 'place')
    return bad


# The plan against the card

def inks(plan):
    """The colours and typefaces of everything written or drawn, with the engine's own when none is named."""
    d, w = plan['decisions'], plan['project']['width']
    text = [l for l in d.get('type', []) if str(l.get('text', '')).strip()]
    drawn = [l for l in d.get('motion', []) if l.get('shape') and l['shape'] != 'part' and (l.get('width') or 0) < w]       # a part brings its own colours, and says itself where it comes from
    cols = {l.get('color') for l in [*text, *drawn]} | {l.get('background') for l in drawn if l.get('background')}
    return text, {c for c in cols if c != 'transparent'}, {l.get('font') for l in text}


def shares(o, plan, card, job):
    """Which of the five parts this film has in common with one obvious film. A straight cut and no words are never counted."""
    d, out = plan['decisions'], []
    board = [b['id'] for b in d['board']]
    where = lambda i: re.sub(r'^s\d+-', '', board[i])
    if o['opening'] == where(0): out.append('opening')
    if o['ending'] == where(-1): out.append('ending')
    text = content(' '.join(l['text'] for l in d.get('type', []) if l.get('text')))
    line = content(o['words'])
    if line and len(line & text) >= .6*len(line): out.append('words')
    what = content((card.get('made') or {}).get('what', ''))
    if what and len(what & content(o['device'])) >= .5*len(content(o['device'])): out.append('device')
    kinds = [j['type'] for j in d.get('joins', [])]
    if o['joins'] not in ('cut', 'none') and kinds.count(o['joins'])*2 > len(board)-1: out.append('joins')
    return out


def carries(plan, files=()):
    """The numbers of the shots in which there is anything besides a plain clip. A pan or zoom, a dissolve, wipe, brush or fade is no made thing."""
    d, out = plan['decisions'], set()
    for i, b in enumerate(d['board'], 1):
        a, z = b['startFrame'], b['startFrame']+b['durationFrames']
        extra = [l for k in ('layout', 'motion', 'type') for l in d.get(k, []) if l.get('startFrame', 0) < z and a < l.get('startFrame', 0)+l.get('durationFrames', 0)]
        own = [l for l in d.get('selects', []) if l['sceneId'] == b['id'] and (l.get('cutout') or l.get('backdrop') or l.get('keep') or l['file'] in files or any(len((l.get('keyframes') or {}).get(k) or []) > 1 for k in ('tiltX', 'tiltY', 'rotate')))]
        if extra or own: out.add(i)
        if any(j['sceneId'] == b['id'] and j['type'] not in ('dissolve', 'wipe', 'brush', 'fade', 'speed') for j in d.get('joins', [])): out |= {i-1, i}
    return out


def against(card, plan, job):
    """Where the plan leaves the card."""
    bad, n = [], len(plan['decisions']['board'])
    text, cols, fonts = inks(plan)
    s = card.get('sources') or {}
    known = {parse(c) for c in s.get('colours') or {}}
    for c in sorted(cols, key=str):
        if c is None: bad.append('something is drawn without a colour, so the program would choose one')
        elif parse(c) and parse(c) not in known: bad.append(f'{c} is used and has no source on the card')
    for f in sorted(fonts, key=str):
        if f is None: bad.append('some words have no typeface, so the program would choose one')
        elif f not in (s.get('fonts') or {}): bad.append(f'the typeface {f} has no source on the card')
    if text and 'place' not in s: bad.append('say why the words stand where they do, in sources, place')
    m = card['made']
    if 'none' not in m:
        shots = set(m['shots'])
        if not shots <= set(range(1, n+1)): bad.append(f'made: the film has {n} shots, and the card names {sorted(shots)}')
        # The creator called one good treatment generic once it was in nearly every shot.
        elif n >= limit('M7', 'shots') and len(shots) >= limit('M7', 'share')*n: bad.append(f"made: it is in {len(shots)} of {n} shots, and by the third time it says nothing new. Keep it for the shots it was made for")
        missing = sorted(shots-carries(plan, m.get('files') or ()))
        if missing: bad.append(f"made: the card promises it in shot {', '.join(map(str, missing))}, and the plan has only a plain clip there")
        if len(shots) < n and empty(m.get('rests', '')): bad.append('made: say in rests why the other shots go without')
    if not 1 <= card['peak']['shot'] <= n: bad.append(f"peak: the film has no shot {card['peak']['shot']}")
    for i, o in enumerate(card['obvious'], 1):
        same = shares(o, plan, card, job)
        if len(same) >= limit('S2', 'shared'): bad.append(f"this is the obvious film {i}: it has the same {', '.join(same)}. Change one of them")
    return bad


def wanted(job):
    b = read(job/'brief.json') if (job/'brief.json').exists() else {}
    return bool(b.get('original')) and not (job/'revision.json').exists()      # a revision changes what was asked and nothing else


def problems(job, plan=None):
    if not path(job).exists(): return ['there is no understanding/card.json. The content-director and originality skills say how to write it']
    card = read(path(job))
    return alone(card, job) or (against(card, plan, job) if plan else [])


def kept(job, plan):
    """Refuse a plan whose film was never told apart from the obvious one."""
    if not wanted(job): return
    bad = problems(job, plan)
    if bad: raise ValueError('The film card: '+'; '.join(bad))


# What the person sees on the storyboard

def section(job, plan):
    """The heart of the card in plain words, or nothing for a job without one."""
    if not path(job).exists() or not read(job/'brief.json').get('original') : return ''
    c, e = read(path(job)), lambda s: html.escape(str(s))
    _, cols, fonts = inks(plan)
    s, m = c.get('sources') or {}, c['made']
    why = lambda x: f"You said: \"{x['said']}\"" if 'said' in x else x['subject'] if 'subject' in x else f"{x['thing']}, {x['clip']} at {x.get('at', 0):g} s"
    names = dict(serif='Serif lettering', sans='Plain bold lettering', italic='Slanted lettering', script='Calligraphy', heavy='Tall heavy lettering', hindi='Hindi lettering', **{k: x['name'] for k, x in typefaces.ALL.items()})
    rows = [('Made only for this film', m['none'] if 'none' in m else f"{m['what']}. From {why(m)}. In shot {', '.join(map(str, sorted(m['shots'])))}"+(f". The others go without: {m['rests']}" if m.get('rests') else ''))]
    if 'none' in m: rows[0] = ('Nothing was made for this film', m['none'])
    idea = next((x for x in c.get('ideas') or [] if x.get('chosen')), None)
    if idea: rows.insert(0, ('The idea', idea['idea']))
    if idea and 'from' in idea:
        import ideas
        rows[1:1] = ideas.told(job, c)
    dt = ''.join(f'<dt>{e(k)}</dt><dd>{e(v)}</dd>' for k, v in rows)
    used = {parse(x) for x in cols}
    dt += ''.join(f"<dt><span style='display:inline-block;width:1em;height:1em;vertical-align:-.15em;border:1px solid #8888;background:{parse(k)}'></span> {e(k)}</dt><dd>{e(why(x))}</dd>" for k, x in (s.get('colours') or {}).items() if parse(k) in used)
    dt += ''.join(f'<dt>{e(names.get(k, k))}</dt><dd>{e(why(x))}</dd>' for k, x in (s.get('fonts') or {}).items() if k in fonts)
    dt += ''.join(f'<dt>{e(k)}</dt><dd>{e(v)}</dd>' for k, v in [('How things move', f"{c['movement']['way']}. {c['movement']['means']}"), ('The peak', f"Shot {c['peak']['shot']}: {c['peak']['what']}"), ('First and last picture', c['ends'])])
    title = {x['id']: x.get('title') or x.get('what') or x['id'] for x in read(job/'understanding/moments.json')['moments']} if (job/'understanding/moments.json').exists() else {}
    o = max(c['obvious'], key=lambda x: x['chance'])
    line = f"opens on {title.get(o['opening'], o['opening'])}, ends on {title.get(o['ending'], o['ending'])}, {o['device']}"+(f", with the words \"{o['words']}\"" if o['words'] else '')
    left = [f"<li>{e(x['idea'])}</li>" for x in c.get('ideas') or [] if not x.get('chosen')]
    other = f"<details><summary>The two ideas that were not made</summary><ul>{''.join(left)}</ul></details>" if left else ''
    return f"<section class='new'><h2>What makes this one yours</h2><dl>{dt}</dl><p>The film anybody would get, which this one avoids: {e(line)}.</p>{other}</section>"


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('job', type=Path)
    a.add_argument('--colours', nargs=2, metavar=('CLIP', 'SECOND'))
    a = a.parse_args()
    if a.colours:
        files, (clip, at) = media(a.job), a.colours
        if clip not in files or not files[clip][0]: raise ValueError('The clips are: '+', '.join(files))
        for c, share in colours(frame(files[clip][0], float(at), files[clip][1] is None)): print(f'{c}  {share:.1%} of the picture')
        return
    plan = read(a.job/'plan.json') if (a.job/'plan.json').exists() else None
    bad = problems(a.job, plan)
    if bad: raise ValueError('\n'.join(bad))
    print('The card holds, and the plan keeps to it' if plan else 'The card holds. The plan is checked against it later')


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'): sys.stdout.reconfigure(encoding='utf8')
    try: main()
    except (ValueError, OSError, KeyError, subprocess.SubprocessError) as e: sys.exit(str(e))
