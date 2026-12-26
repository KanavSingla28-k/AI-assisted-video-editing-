"""The person's own flavour on top of the direction they chose.

  python scripts/flavour.py --adjust JOB change.json --words "their exact words"
  python scripts/flavour.py --measure JOB                    cuts, light and colour of the references they added
  python scripts/flavour.py --keep JOB --parts colour words --words "Remember this look"
  python scripts/flavour.py --show JOB

References are added with edit.py --resume JOB --add-reference "<file>" --words "...". A saved look is forgotten with
review.py forget flavour --approved. change.json may hold, in this order of effect:

  parts    {"colour": 1}                 take a part from another direction on the page. ending takes only its last picture
  look     ["colour", "words"]           use parts of their saved look
  theirs   [{part, file, at, saw, take, set}]   what one of their references gives. set holds real settings and say
  unused   {"file.mp4": "why nothing was taken"}
  set      {"story": {"idea": "..."}} is needed when the first or last picture changes. Others: {"colour": {"grade": {...}, "say": "..."}}   what they asked for directly
  push     {"pacing": -2, "brightness": -0.1}    dials by steps, colour by amounts. Needs a new say for pace or colour in set
  insist   [{kind, said, ...}]           fixed choices: open, end, use, leave (moment), noText, straightCuts, noMusic, song (file), atMost (seconds)
  lift     ["noText"]                    a fixed choice they take back
  over     ["colour"]                    they said that this may replace what came from their own reference

A part that is not named never changes. Fixed choices come first, then their words, then their reference, then the library.
"""
import argparse, json, os, re, sys, tempfile
from pathlib import Path
import directions, intake, overlays, preferences, references, story
from directions import read
from runtime_paths import home

SETTINGS = dict(colour={'grade', 'say'}, pace={'dials', 'say'}, words={'style', 'font', 'say'}, joins={'use', 'fromBlack', 'toBlack', 'say'}, sound={'say'}, story={'title', 'idea', 'onlyHere', 'shape'})
STORY = ('recipe', 'title', 'idea', 'onlyHere', 'board', 'shape', 'cannot')
FIXED = {'open', 'end', 'use', 'leave', 'noText', 'straightCuts', 'noMusic', 'song', 'atMost'}
OURS = 'your reference '
TOUCHED = ', changed by your words'
plain = lambda s: ' '.join(re.findall(r'\w+', str(s).lower()))


def copy(x): return json.loads(json.dumps(x))


def mine(job):
    """The person's own references in this job, by file name."""
    return {Path(x['file']).name: x for x in read(job/'media.json') if x['role'] == 'reference' and 'duplicateOf' not in x} if (job/'media.json').exists() else {}


def cards(job):
    """Each reference gets the same kind of card as a library film."""
    p = job/'understanding/reference-cards.json'
    given = read(p) if p.exists() else []
    bad = [x for c in given for x in references.problems(c, mine(job))]
    if bad: raise ValueError('reference-cards.json: '+'; '.join(bad))
    return {c['id']: c for c in given}


def taken(entry, job, known=None):
    """Problems with one thing taken from a reference."""
    have, name = mine(job), entry.get('file')
    if name not in have: return [f'{name} is not one of their references. They are: {", ".join(have) or "none"}']
    bad = [f'{name}: say {k}' for k in ('saw', 'take') if not str(entry.get(k, '')).strip()]
    if name not in (known if known is not None else cards(job)): bad.append(f'{name}: write its card in reference-cards.json first')
    if entry.get('part') not in SETTINGS: return bad+[f'{name}: part must be one of {", ".join(SETTINGS)}']
    long = float(have[name].get('format', {}).get('duration', 0)) if have[name]['kind'] == 'video' else 0
    if not isinstance(entry.get('at'), (int, float)) or not 0 <= entry['at'] <= long: bad.append(f'{name}: at must be a second in it, from 0 to {long:.1f}')
    if set(entry.get('set', {})) <= {'say'}: bad.append(f'{name}: set must hold a real setting for {entry["part"]}')
    return bad+settings(entry['part'], entry.get('set', {}))


def settings(part, given):
    """Problems with settings, so that nothing is promised that the editor cannot do."""
    odd = set(given)-SETTINGS.get(part, set())
    if odd: return [f'{part} has no setting called {", ".join(sorted(odd))}']
    bad = [f'{part}: {k} is empty' for k, v in given.items() if k in ('say', 'title', 'idea', 'onlyHere') and not str(v).strip()]
    if 'grade' in given and not story.graded(given['grade']): bad.append('the colour is outside what the editor can do')
    if 'dials' in given and (not set(given['dials']) <= story.DIALS or not all(isinstance(v, (int, float)) and 0 <= v <= 10 for v in given['dials'].values())): bad.append('dials must be known and between 0 and 10')
    if 'use' in given and (not given['use'] or not set(given['use']) <= directions.JOINS): bad.append('the editor has no such join')
    if 'style' in given and given['style'] not in directions.WORDS: bad.append(f'words must be one of {", ".join(sorted(directions.WORDS))}')
    for k in ('fromBlack', 'toBlack'):
        if k in given and not (isinstance(given[k], (int, float)) and 0 <= given[k] <= 3): bad.append(f'{k} lasts 0 to 3 seconds')
    return bad


def lay(chosen, part, given, label):
    """Put settings on one part and nothing else."""
    for k, v in given.items():
        where = chosen if part == 'story' else chosen[part]
        where[k] = where[k] | v if k in ('grade', 'dials') and isinstance(where.get(k), dict) else copy(v)
    if set(given) == {'say'}: return
    # What they adjust keeps its origin, so "like my video, but darker" still counts as taken from the video.
    chosen['parts'][part] = chosen['parts'][part].removesuffix(TOUCHED)+TOUCHED if label == TOUCHED else label


def mixed(parts):
    """Every part that differs from the direction they chose, and where it comes from."""
    base = parts['story'].removesuffix(TOUCHED)
    return [f'{k} from {v}' for k, v in parts.items() if v != base]


def tidy(chosen):
    """Pictures keep a colour or words of their own only while those still come from the same direction."""
    parts, base = chosen['parts'], chosen['parts']['story'].removesuffix(TOUCHED)
    for b in chosen['board']:
        if parts['colour'] != base: b.pop('grade', None)
        if parts['words'] != base: b.pop('line', None)


def fix(chosen, x, m):
    """What a fixed choice does to the direction. The plan itself is checked later, in kept()."""
    cards_ = {c['id']: c for c in m['moments']}
    if x['kind'] in ('open', 'end', 'use', 'leave'):
        if x.get('moment') not in cards_: raise ValueError(f"No moment called {x.get('moment')}")
        board = [b for b in chosen['board'] if b['moment'] != x['moment']]
        pic = next((b for b in chosen['board'] if b['moment'] == x['moment']), None)
        if x['kind'] == 'leave':
            if len(board) < 2: raise ValueError('Too little of this direction is left without that moment. Offer another direction')
            chosen['board'] = board
        elif not pic or x['kind'] != 'use':
            if not pic:
                c = cards_[x['moment']]
                at = x.get('at', c['peak'])     # not in this direction yet, so its card tells what to show
                if not isinstance(at, (int, float)) or not c['start'] <= at <= c['end']: raise ValueError(f"{x['moment']} runs from {c['start']} to {c['end']} s")
                pic = dict(moment=x['moment'], at=at, beat=x.get('beat', 'Yours'), see=x.get('see') or c['what'])
            chosen['board'] = [pic]+board if x['kind'] == 'open' else board+[pic] if x['kind'] == 'end' else board[:-1]+[pic]+board[-1:]
    if x['kind'] == 'noText': lay(chosen, 'words', dict(style='none', say='No words, as you asked'), 'you')
    if x['kind'] == 'straightCuts': lay(chosen, 'joins', dict(use=['cut'], say='Straight cuts only, as you asked'), 'you')


def clash(fixed):
    """Two fixed choices that cannot both hold."""
    at = lambda k: {x['moment'] for x in fixed if x['kind'] == k}
    if at('leave') & (at('open') | at('end') | at('use')): raise ValueError('A moment is both wanted and left out. Ask which they mean')
    if {'song', 'noMusic'} <= {x['kind'] for x in fixed}: raise ValueError('They asked for a song and for no music. Ask which they mean')


def adjust(job, change, words):
    directions.undecided(job)
    if not words.strip(): raise ValueError("Quote the person's own words")
    d = read(job/'direction.json') if (job/'direction.json').exists() else {}
    if not d.get('chosen'): raise ValueError('They have not chosen a direction yet')
    odd = set(change)-{'parts', 'look', 'theirs', 'unused', 'set', 'push', 'insist', 'lift', 'over'}
    if odd or not change: raise ValueError(f"Unknown or empty change: {', '.join(sorted(odd)) or 'nothing in it'}")
    book, (m, _) = directions.recipes(), directions.folder(job)
    before, chosen = copy(d['chosen']), copy(d['chosen'])
    fixed, theirs, parts, limits = d.get('fixed', []), d.get('theirs', []), chosen['parts'], []

    # Fixed choices: lifted first, because their latest words decide.
    for k in change.get('lift', []):
        if k not in {x['kind'] for x in fixed}: raise ValueError(f'{k} is not a fixed choice')
        fixed = [x for x in fixed if x['kind'] != k]
    held = {'noText': 'words', 'straightCuts': 'joins'}
    locked = {held[x['kind']]: x for x in fixed if x['kind'] in held}

    def free(part, direct=False):
        if part in locked: raise ValueError(f"{part} is fixed by their words \"{locked[part]['said']}\". Lift it only if they said so")
        if not direct and str(parts.get(part, '')).startswith(OURS) and part not in change.get('over', []): raise ValueError(f"{part} comes from {parts[part]}, which outranks the library. Use over only if they said to replace it")

    named = set()
    for part, n in change.get('parts', {}).items():
        page = read(job/'understanding/directions.json')['directions']
        if part not in (*directions.PARTS, 'ending') or type(n) is not int or not 1 <= n <= len(page): raise ValueError('parts takes story, colour, pace, words, joins, sound or ending, each with the number of a direction')
        free('story' if part == 'ending' else part)
        other = directions.describe(page[n-1], n, book)
        named.add('story' if part == 'ending' else part)
        if part == 'ending':
            last = other['board'][-1]
            chosen['board'] = [b for b in chosen['board'] if (b['moment'], b['at']) != (last['moment'], last['at'])]
            chosen['board'] = (chosen['board'] if len(chosen['board']) < len(before['board']) else chosen['board'][:-1])+[{k: v for k, v in last.items() if k != 'slot'}]
            parts['ending'] = f'direction {n}'
        else:
            for k in STORY if part == 'story' else (part,): chosen[k] = other[k]
            if part == 'story': parts.pop('ending', None)
            parts[part] = other['parts'][part]
        chosen['films'] = list(dict.fromkeys(chosen['films']+other['films']))

    look = change.get('look', [])
    if look:
        saved = read(job/'brief.json').get('preferences', {}).get('flavour') or {}
        for part in look:
            if part not in saved: raise ValueError(f'Their saved look has no {part}')
            free(part)
            lay(chosen, part, saved[part], 'your saved look')
            named.add(part)

    known = cards(job) if change.get('theirs') else {}
    for x in change.get('theirs', []):
        bad = taken(x, job, known)
        if bad: raise ValueError('; '.join(bad))
        free(x['part'], direct=True)
        lay(chosen, x['part'], x['set'], OURS+x['file'])
        theirs = [t for t in theirs if t['part'] != x['part']]+[x]
        named.add(x['part'])
    unused = d.get('unused', {}) | change.get('unused', {})
    for f, why in change.get('unused', {}).items():
        if f not in mine(job) or not str(why).strip(): raise ValueError('unused names one of their references and says why')

    push = change.get('push', {})
    for part, given in change.get('set', {}).items():
        bad = settings(part, given) if part in SETTINGS else [f'There is no part called {part}']
        if bad: raise ValueError('; '.join(bad))
        free(part, direct=True)
        lay(chosen, part, given, TOUCHED)
        named.add(part)
    for k, step in push.items():
        part, inside, low, high = ('colour', 'grade', *story.GRADE[k]) if k in story.GRADE else ('pace', 'dials', 0, 10)
        if part == 'pace' and k not in story.DIALS or not isinstance(step, (int, float)) or not step: raise ValueError(f'Cannot push {k}')
        if 'say' not in change.get('set', {}).get(part, {}): raise ValueError(f'Pushing {k} changes the {part}. Say it anew in set.{part}.say')
        free(part, direct=True)
        old = chosen[part][inside].get(k, 1 if part == 'colour' else 5)
        new = round(min(high, max(low, old+step)), 3)
        if new == old: raise ValueError(f'{k} is already at its limit of {old:g}')
        if new != round(old+step, 3): limits.append(f'{k} stops at its limit of {new:g}')
        lay(chosen, part, {inside: {k: new}}, TOUCHED)
        named.add(part)

    asked = change.get('insist', [])
    for k in ('open', 'end'):   # said later it replaces the earlier one, said at once it is a contradiction
        if len({x.get('moment') for x in asked if x.get('kind') == k}) > 1: raise ValueError(f'Two moments cannot both {k} the film. Ask which one')
    for x in asked:
        if x.get('kind') not in FIXED: raise ValueError(f"A fixed choice is one of {', '.join(sorted(FIXED))}")
        if not plain(x.get('said')) or plain(x['said']) not in plain(words): raise ValueError(f"said must quote what they wrote for {x['kind']}")
        if x['kind'] == 'song' and x.get('file') not in {Path(y['file']).name for y in read(job/'media.json') if y['role'] == 'raw' and y['kind'] == 'audio'}: raise ValueError('That song is not among the files of this job. Start again with it in the folder')
        if x['kind'] == 'atMost' and not (isinstance(x.get('seconds'), (int, float)) and x['seconds'] >= 3): raise ValueError('atMost needs seconds, three or more')
        fixed = [y for y in fixed if (y['kind'], y.get('moment') if y['kind'] in ('use', 'leave') else '') != (x['kind'], x.get('moment') if x['kind'] in ('use', 'leave') else '')]+[x]
        if x['kind'] in ('open', 'end', 'use', 'leave'): named.add('story')
        if x['kind'] in held: named.add(held[x['kind']])
    clash(fixed)
    last = chosen['board'][-1]['moment']
    # Every fixed choice is laid on again, so a new story or ending cannot quietly undo one.
    for x in sorted(fixed, key=lambda x: x['kind'] in ('open', 'end')): fix(chosen, x, m)
    if chosen['board'][-1]['moment'] != last: parts.pop('ending', None)
    ends = lambda c: (c['board'][0]['moment'], c['board'][-1]['moment'])
    if ends(chosen) != ends(before) and 'story' not in change.get('parts', {}) and 'idea' not in change.get('set', {}).get('story', {}):
        raise ValueError(f"The film now opens on {ends(chosen)[0]} and ends on {ends(chosen)[1]}, so its idea must be told anew. Put idea, and title and onlyHere if they changed too, in set.story")
    tidy(chosen)
    theirs = [t for t in theirs if parts[t['part']].removesuffix(TOUCHED) == OURS+t['file']]   # a reference counts only while its part still comes from it

    moved = [p for p in directions.PARTS if (any(chosen.get(k) != before.get(k) for k in STORY) if p == 'story' else chosen[p] != before[p])]
    if set(moved)-named-({'story'} if named & {'colour', 'words'} else set()): raise ValueError(f"This would also change {', '.join(set(moved)-named)}, which they did not name")
    again = {k: v for k, v in d.items() if k not in ('history',)}
    d.update(chosen=chosen, fixed=fixed, theirs=theirs, unused=unused, version=d.get('version', 1)+(chosen != before),   # a fixed choice alone does not make an older plan wrong: kept() tests it
            
             history=d.get('history', [])+[dict(words=words.strip(), time=directions.now(), change=change, before=again)])
    intake.save(job/'direction.json', d)
    return dict(changed=[p for p in moved if p in named], limits=limits, page=agreed(job, d))


def agreed(job, d):
    """The direction as it now stands, drawn again."""
    m, s = directions.folder(job)
    name = f"agreed-{len(d['history'])}.html"
    (job/name).write_text(directions.sheet(d, job, m, s), encoding='utf8')
    return name


# Does the plan keep what was agreed?

def shown(plan):
    """File and source seconds of each shot, in film order. A steadied or slowed shot is a copy, so its entry tells the source."""
    fps, calm = plan['project']['fps'], {x['sceneId']: x for x in plan.get('steady', [])}
    out = []
    for c in sorted(plan['decisions']['selects'], key=lambda c: c['startFrame']):
        x = calm.get(c.get('sceneId'))
        if x and x.get('speed'): a, b = x['start'], max(t for t, _ in x['speed'])
        elif x: a, b = x['start'], x['start']+x['frames']/fps
        else: a, b = c.get('sourceStartFrame', 0)/fps, (c.get('sourceStartFrame', 0)+c['durationFrames'])/fps
        out.append(((x or c)['file'], a, b))
    return out


def kept(job, plan):
    """Refuse a plan that is older than the latest change, breaks a fixed choice or forgets one of their references."""
    p = job/'direction.json'
    d = read(p) if p.exists() else {}
    if not d.get('chosen'): return
    told = next((x['direction'] for x in plan['decisions']['treatment'] if 'direction' in x), {})
    if told.get('version', 1) != d.get('version', 1): raise ValueError('The direction changed after this plan was made. Make the plan again with story.py')
    told['fixed'] = [x['said'] for x in d.get('fixed', [])]
    bad = [f'Say what was taken from {f}, or why nothing was' for f in mine(job) if f not in {t['file'] for t in d.get('theirs', [])} and f not in d.get('unused', {})]
    dec, clips = plan['decisions'], shown(plan)
    if d.get('fixed'): cards_ = {c['id']: c for c in directions.folder(job)[0]['moments']}
    here = lambda clip, name: clip[0] == cards_[name]['file'] and min(clip[2], cards_[name]['end'])-max(clip[1], cards_[name]['start']) > .1
    songs = [x for x in dec['mix'] if x.get('id') == 'song']
    for x in d.get('fixed', []):
        k, q = x['kind'], f"They said \"{x['said']}\", and "
        if k == 'open' and not here(clips[0], x['moment']): bad.append(q+f"{x['moment']} does not open the film")
        if k == 'end' and not here(clips[-1], x['moment']): bad.append(q+f"{x['moment']} does not end the film")
        if k == 'use' and not any(here(c, x['moment']) for c in clips): bad.append(q+f"{x['moment']} is missing")
        if k == 'leave' and any(here(c, x['moment']) for c in clips): bad.append(q+f"{x['moment']} is in the film")
        if k == 'noText' and (dec['type'] or any('strokes' in l for l in dec['motion'])): bad.append(q+'the plan has words')
        if k == 'straightCuts' and dec['joins']: bad.append(q+'the plan has effects between shots')
        if k == 'noMusic' and songs: bad.append(q+'the plan has a song')
        if k == 'song' and not any(s['file'] == x['file'] for s in songs): bad.append(q+f"the song is not {x['file']}")
        if k == 'atMost' and plan['project']['durationFrames']/plan['project']['fps'] > x['seconds']+.05: bad.append(q+f"the film lasts {plan['project']['durationFrames']/plan['project']['fps']:.1f} s")
    if bad: raise ValueError('; '.join(bad))


def carry(d, concept, made):
    """What the plan must remember: where each part came from, their fixed choices, and every departure from the direction."""
    c, away = d['chosen'], []
    own = {b['moment']: b['grade'] for b in c.get('board', []) if 'grade' in b}     # the direction itself gave these pictures another colour
    for i, s in enumerate(concept['shots'], 1):
        if 'grade' in s and s['grade'] not in (c['colour']['grade'], own.get(s['moment'], c['colour']['grade'])): away.append(f'shot {i} has a colour of its own')
        if s.get('effect') and s['effect']['type'] not in c['joins']['use']: away.append(f"shot {i} comes in with a {s['effect']['type']}")
    if 'grade' in concept and concept['grade'] != c['colour']['grade']: away.append('the colour differs')
    away += [f'{k} is {concept["dials"][k]:g} instead of {v:g}' for k, v in c['pace']['dials'].items() if abs(concept['dials'][k]-v) >= 2]
    if c['words']['style'] == 'none' and (made['decisions']['type'] or any('strokes' in l for l in made['decisions']['motion'])): away.append('it has words')
    made['decisions']['treatment'].append(dict(direction=dict({k: c[k] for k in ('recipe', 'title', 'idea')}, version=d.get('version', 1),
        mixed=mixed(c['parts']), fixed=[x['said'] for x in d.get('fixed', [])], away=away)))


def influence(job):
    """What the plan says about their references. The library never appears here."""
    p, q = job/'direction.json', job/'understanding/influence.json'
    d = read(p) if p.exists() else {}
    return [dict(reference=t['file'], trait=t['part'], time=t['at'], evidence=t['saw'], transfer=t['take'], requested=True) for t in d.get('theirs', [])] + \
        [dict(reference=f, trait='none', transfer='nothing taken', reason=w) for f, w in d.get('unused', {}).items() if f not in {t['file'] for t in d.get('theirs', [])}] + (read(q) if q.exists() else [])


# Measuring their references, and keeping a look

def measured(file, pictures, x):
    """One video or picture that was scanned into the folder pictures."""
    import understand
    from PIL import Image
    if x['kind'] == 'video':
        with tempfile.TemporaryDirectory(dir=home/'workspace') as t: c = understand.run(file, t)['clips'][0]
        edges = [0, *c['sceneCuts'], c['seconds']]
        lengths = [round(b-a, 2) for a, b in zip(edges, edges[1:])]
        out = dict(file=Path(file).name, seconds=c['seconds'], cuts=c['sceneCuts'], shotLengths=lengths, camera=[m_['move'] for m_ in c['camera']], light=c['quality'].get('light'))
    else: out = dict(file=Path(file).name, still=True)
    seen = [directions.look(Image.open(pictures/p['image'])) for p in x['samples'][::max(1, len(x['samples'])//12)]]
    out.update(averageLight=round(sum(v['light'] for v in seen)/len(seen), 2), note='Only hard cuts are found. Look at the sheet for dissolves and wipes', strongColours={k: round(sum(v['colours'][k] for v in seen)/len(seen), 3) for k in seen[0]['colours'] if sum(v['colours'][k] for v in seen)/len(seen) > .005})
    return out


def measure(job):
    return [measured(x['file'], job/x['sha256'][:16], x) for x in mine(job).values() if x['kind'] in ('video', 'still')]


def keep(job, parts, words):
    """Save parts of the agreed look for later films. Only on clear words, and apart for each client."""
    if not re.search(r'\b(remember|save|always|future|next (time|film|video)s?|from now on|all my (films|videos|reels)|yaad)\b', words, re.I): raise ValueError('Saving needs their clear words, such as "remember this look". Liking a film is not enough')
    d, b = read(job/'direction.json') if (job/'direction.json').exists() else {}, read(job/'brief.json')
    if not d.get('chosen'): raise ValueError('There is no agreed direction to save')
    if not parts or not set(parts) <= {'colour', 'pace', 'words', 'joins'}: raise ValueError('A look can hold colour, pace, words and joins. A story belongs to its clips')
    look = {p: d['chosen'][p] for p in parts}
    look['source'] = dict(said=words.strip(), time=directions.now(), film=d['chosen']['title'])
    return preferences.remember('flavour', look, True, b.get('client'))['flavour']


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('--adjust', nargs=2, metavar=('JOB', 'CHANGE'))
    a.add_argument('--measure', type=Path)
    a.add_argument('--keep', type=Path)
    a.add_argument('--show', type=Path)
    a.add_argument('--parts', nargs='+', default=[])
    a.add_argument('--words', default='')
    a = a.parse_args()
    job = Path(a.adjust[0]) if a.adjust else a.measure or a.keep or a.show
    if not job: raise ValueError('Choose one action. See --help')
    job = job.resolve()
    if job.parent.parent != (home/'workspace/jobs').resolve(): raise ValueError('Name a job')
    if a.adjust:
        done = adjust(job, read(Path(a.adjust[1])), a.words)
        print('Changed:', ', '.join(done['changed']) or 'only the fixed choices', *done['limits'], sep='\n  ')
        print('Shown on', job/done['page'])
    elif a.measure: print(json.dumps(measure(job), indent=1))
    elif a.keep: print('Saved:', ', '.join(k for k in keep(job, a.parts, a.words) if k != 'source'))
    else: print(json.dumps({k: v for k, v in read(job/'direction.json').items() if k != 'history'}, indent=1, ensure_ascii=False))


if __name__ == '__main__':
    os.chdir(directions.root)
    try: main()
    except ValueError as e: sys.exit(str(e))
