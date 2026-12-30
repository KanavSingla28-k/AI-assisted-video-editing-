"""Refuse a plan that is turning into the film anybody would get, and compare it with the last films. Phase A3 of ANTI_SLOP_PLAN.md.

  python scripts/original.py JOB                              what stops this plan, with ways out
  python scripts/original.py JOB --changed M1 2               the plan was changed, by way out 2 of rule M1. Or write the way in your own words
  python scripts/original.py JOB --keep M4 --because "..." --thing "..." --clip CLIP --at SECOND
                                                              an ask rule stays, for a reason that names something in this footage
  python scripts/original.py JOB --keep M1 --said "..."       any rule stays, because the person asked for it in these words
  python scripts/original.py --recent [--client NAME]         the last films and what was called generic. Read it before the film card
  python scripts/original.py JOB --generic "their words" [--at SECOND] [--rule M7]
                                                              the person called this film, or a moment of it, generic

What they chose to repeat in every film, their signature, never counts as a likeness (creator.py --signature).

The controller runs the first one after the timeline compiles and before sounds are chosen, for jobs with original: true. A plan can be refused
twice. After that the storyboard goes to the person with the open points on it. It offers ways out and never picks one.
JOB/understanding/original.json holds the rounds and answers. workspace/slop/memory.json holds the look and skeleton of every exported film, and
remarks.json their words. Both are private. Versions of one film, and films from mostly the same clips, are never compared with each other.
"""
import argparse, collections, json, subprocess, sys
from datetime import datetime, timezone
from pathlib import Path
import card, creator, intake, learn, slop, taste
from runtime_paths import ff, home

HERE = home/'workspace/slop'
ROUNDS, LAST, HABIT = 2, 5, 2        # refusals before the person decides, films compared, and uses after which a way out is itself a habit


def read(p, other=None): return card.read(p) if Path(p).exists() else other
def rules(): return {r['id']: r for r in slop.rules()}
def store(job): return job/'understanding/original.json'
def data(job): return read(store(job), {}) or {}
def owner(job): return learn.owner(read(learn.chain(job)[0]/'brief.json', {}))


# Memory of finished films

def skeleton(job, t):
    """What the film is made of, under its look: idea, number of shots, what each shows, opening and ending."""
    told = (read(job/'plan.json') or {}).get('decisions', {}).get('treatment', [])
    what = {s['sceneId']: f"{s.get('title', '')} {s.get('what', '')}" for x in told for s in x.get('shots', []) if s.get('sceneId')}
    c = read(card.path(job), {}) or {}
    idea = next((x['idea'] for x in c.get('ideas') or [] if x.get('chosen')), None) or next((x['oneLine'] for x in told if x.get('oneLine')), '')
    things = [what.get(s['id'], '').strip() for s in t['scenes']]
    return dict(idea=idea, shots=len(things), things=things, opening=things[0], ending=things[-1])


def near(a, b):
    """Whether two descriptions are mostly the same words. Short ones say too little to compare."""
    a, b = card.content(a), card.content(b)
    return min(len(a), len(b)) >= 3 and len(a & b) >= .6*min(len(a), len(b))


def without(s, own):
    """A sentence without the words of their signature."""
    skip = card.content(own)
    return ' '.join(w for w in card.words(s) if not card.content(w) & skip)


def alike(a, b, own=''):
    """The parts of the skeleton two films have in common, apart from their signature."""
    out = [k for k in ('idea', 'opening', 'ending') if near(without(a[k], own), without(b[k], own))]
    if abs(a['shots']-b['shots']) <= .1*max(a['shots'], b['shots']): out.append('number of shots')
    if near(' '.join(a['things']), ' '.join(b['things'])): out.append('what the shots show')
    return out


def strip(film, out):
    """Twelve pictures of a film in one row, without its name."""
    long = float(subprocess.run([str(ff), '-v', 'error', '-i', str(film), '-map', '0:v', '-c', 'copy', '-f', 'null', '-progress', '-', '-'], capture_output=True, text=True, check=True).stdout.split('out_time_us=')[-1].split()[0])/1e6
    out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([str(ff), '-v', 'error', '-y', '-i', str(film), '-frames:v', '1', '-vf', f'fps={12/long:.6f}:round=down,scale=160:-2,tile=12x1', '-q:v', '4', str(out)], check=True)
    return out


def asked(job):
    """The biggest question of a film, so that the next ones do not always ask the same kind."""
    import story
    holds = story.mapped(read(job/'plan.json') or {})
    big = story.biggest(holds['questions']) if holds else None
    return dict(asks=big['ask']) if big else {}


def remember():
    """Bring the memory up to date from the exports themselves, so that no export is forgotten and a film whose job was deleted stays known."""
    p = HERE/'memory.json'
    was = read(p, []) or []
    known = [dict(f) for f in was]
    for job, _, when in learn.exported():
        line = learn.chain(job)
        name, clips = line[0].parent.name, learn.footage(line[0])
        old = next((f for f in known if f['id'] == name or learn.same(f['clips'], clips)), None)
        if old and old['time'] >= when: continue
        t, film = read(job/'timeline.json'), job/read(job/'state.json')['preview']
        picture = f"{read(job/'state.json')['encoded'][:16]}.jpg"
        if film.exists() and not (HERE/'strips'/picture).exists(): strip(film, HERE/'strips'/picture)
        f = dict(id=name, name=learn.title(job) or 'Untitled', time=when, client=owner(job), clips=clips, look=slop.surface(t), skeleton=skeleton(job, t), strip=picture if (HERE/'strips'/picture).exists() else None, **asked(job),
                 ways=[dict(rule=k, way=v) for k, v in data(job).get('changed', {}).items()])
        if old: known.remove(old)
        known.append(f)
    known.sort(key=lambda f: f['time'])
    if known != was:
        HERE.mkdir(parents=True, exist_ok=True)
        intake.save(p, known)
    return known


def recent(job=None, client=None, before=None):
    """The last films of the same person, newest first, without other versions of this one."""
    mine, clips = (owner(job), learn.footage(learn.chain(job)[0])) if job else (creator.preferences.named(client) if client else None, [])
    name = learn.chain(job)[0].parent.name if job else None
    return [f for f in reversed(remember()) if f.get('client') == mine and f['id'] != name and not learn.same(f['clips'], clips) and (not before or f['time'] < before)][:LAST]


def remarks(client=None):
    """[(rule or None, their words)] of what this person called generic, oldest first."""
    out = []
    if not client:
        marks = (read(HERE/'creator-marks.json', {}) or {}).get('films', {})
        for c in read(HERE/'cases.json', []) or []:
            m = next((m for m in marks.get(c['id'], {}).get('moments', []) if abs(m['at']-c['at']) < .05), None)
            if m and m.get('words'): out += [(r, m['words'].strip()) for r in c['rules'] or [None]]
    return out+[(x.get('rule'), x['words']) for x in read(HERE/'remarks.json', []) or [] if x.get('client') == client]


# The gate

def findings(job, t, past):
    """What the rules a program can judge say, without those that only a person looks at. The film card has already asked where every look comes from."""
    law, c = rules(), read(card.path(job), {}) or {}
    fps, out = t['project']['fps'], {}
    sign = (taste.of(job) or {}).get('signature') or {}
    past = [dict(f, look={k: None if k in sign.get('keep', []) else v for k, v in f['look'].items()}) for f in past]
    alone = 'none' in (c.get('made') or {})        # the card already says why nothing was made, and the person reads it
    for x in slop.judge(t, slop.known(job), [(f['name'], f['look']) for f in past], slop.spoken(job, t)):
        if law[x['rule']]['strength'] == 'look' or x['rule'] == 'T1' or alone and x['rule'] in ('S4', 'M8'): continue
        shots = [i for i, s in enumerate(t['scenes'], 1) if any(a < (s['startFrame']+s['durationFrames'])/fps-.05 and s['startFrame']/fps+.05 < b for a, b in x['at'])]
        y = out.setdefault(x['rule'], dict(rule=x['rule'], says=x['says'], shots=[]))
        if x['says'] not in y['says']: y['says'] += '; '+x['says']
        y['shots'] = sorted({*y['shots'], *shots})
    mine = skeleton(job, t)
    for f in past:
        both = alike(mine, f['skeleton'], sign.get('words', ''))
        if 'idea' in both and len(both) >= law['X2']['limit']['shared']:
            out['X2'] = dict(rule='X2', says=f"{', '.join(both)} as in \"{f['name']}\"", shots=list(range(1, len(t['scenes'])+1)))
            break
    return list(out.values())


def stands(x, answer):
    """An answer holds while the finding is the one it was given for, and their own words hold for the whole film."""
    return bool(answer) and ('said' in answer or answer.get('about') == x['says'])


def ways(rule, past):
    """[(number, way, films that used it lately)], the worn ones last."""
    used = collections.Counter(w['way'] for f in past for w in f.get('ways', []) if w['rule'] == rule['id'])
    return sorted(((i, w, used[w]) for i, w in enumerate(rule['ways'], 1)), key=lambda x: (x[2] >= HABIT, x[0]))


def advice(x, past, said=()):
    r = rules()[x['rule']]
    out = [f"{x['rule']}, {r['name'].lower()}: {x['says']}. Shots {', '.join(map(str, x['shots']))}", f"   Ask: {r['question']}"]
    out += [f"   They once said: \"{w[:200]}\"" for k, w in list(said)[::-1] if k == x['rule']][:1]
    out += [f"   Way {i}: {w}"+(f'. Used in {n} of the last {len(past)} films, so it is becoming a habit itself' if n >= HABIT else '') for i, w, n in ways(r, past)]
    return '\n'.join(out+['   It can stay only if the person asked for it: --keep '+x['rule']+' --said "their words"' if r['strength'] == 'refuse' else f"   Or keep it for a reason in this footage: --keep {x['rule']} --because"])


def waiting(job, t, key):
    """Why the storyboard cannot be shown yet, or None. Called for every compiled plan that is not approved."""
    if not card.wanted(job): return None
    d, past = data(job), recent(job)
    found = findings(job, t, past)
    answers, told, rounds = d.get('answers', {}), d.get('told', []), d.setdefault('rounds', [])
    open_ = [x for x in found if not stands(x, answers.get(x['rule']))]
    new = [x for x in open_ if x['rule'] not in told]          # what a storyboard already showed is theirs to decide
    d.update(open=open_, kept=[dict(x, **{k: v for k, v in answers[x['rule']].items() if k != 'about'}) for x in found if stands(x, answers.get(x['rule']))])
    here = {x['rule'] for x in found}
    gone = sorted({r for q in rounds for r in q['rules']}-here-set(d.get('changed', {})))
    again = bool(rounds) and rounds[-1]['key'] == key
    stop = None
    if new and (again or sum(not q.get('shown') for q in rounds) < ROUNDS):
        if not again: rounds.append(dict(key=key, rules=[x['rule'] for x in new]))
        n = sum(not q.get('shown') for q in rounds)
        said = remarks(owner(job))
        stop = f'This plan is turning into the film anybody would get. Refusal {n} of {ROUNDS}.\n\n'+'\n\n'.join(advice(x, past, said) for x in new)
    elif gone: stop = 'Say which way out was taken, so that it does not become the next habit: '+' '.join(f'--changed {r} NUMBER' for r in gone)
    store(job).parent.mkdir(exist_ok=True)
    if d != data(job): intake.save(store(job), d)
    return stop


def shown(job):
    """A storyboard reached the person. What is still open on it is theirs to decide, and a changed plan gets its own rounds."""
    d = data(job)
    if not d: return
    d['told'] = sorted({*d.get('told', []), *(x['rule'] for x in d.get('open', []))})
    for q in d.get('rounds', []): q['shown'] = True
    if d != data(job): intake.save(store(job), d)


def section(job):
    """The open points and the ones kept on purpose, in plain words for the storyboard."""
    import html
    if not card.wanted(job): return ''
    d, law, e = data(job), rules(), lambda s: html.escape(str(s))
    row = lambda x, more: f"<li><b>{e(law[x['rule']]['name'])}</b>, shot{'s' if len(x['shots']) != 1 else ''} {', '.join(map(str, x['shots']))}: {e(x['says'])}. {more}</li>"
    out = ''
    if d.get('open'): out += '<h3>Still like many other films</h3><p>Two attempts did not solve these. You decide whether they matter.</p><ul>'+''.join(row(x, e(law[x['rule']]['question'])) for x in d['open'])+'</ul>'
    if d.get('kept'): out += '<h3>Usual, and kept on purpose</h3><ul>'+''.join(row(x, f"You said: \"{e(x['said'])}\"" if 'said' in x else e(x['why'])) for x in d['kept'])+'</ul>'
    return f"<section class='new'>{out}</section>" if out else ''


# Answers

def keep(job, rule, said=None, because=None, thing=None, clip=None, at=None):
    law, d = rules(), data(job)
    x = next((x for x in d.get('open', [])+d.get('kept', []) if x['rule'] == rule), None)
    if not x: raise ValueError(f'{rule} does not stop this plan')
    if said:
        bad = card.source(dict(said=said), {}, taste.spoken(job), rule)
        a = dict(said=said.strip())
    else:
        if law[rule]['strength'] == 'refuse': raise ValueError(f'{rule} can stay only in the person\'s own words, with --said')
        where = dict(thing=thing or '', clip=clip, at=at)
        bad = card.seen(where, card.media(job), rule)
        if len(card.words(because or '')) < 6 or card.empty(because): bad.append(f'{rule}: say in a sentence what this footage gains from it')
        elif not card.content(thing or '') & card.content(because): bad.append(f'{rule}: the reason must name the thing')
        a = dict(why=because, **where)
    if bad: raise ValueError('; '.join(bad))
    d.setdefault('answers', {})[rule] = dict(a, about=x['says'])
    intake.save(store(job), d)


def changed(job, rule, way):
    law, d = rules(), data(job)
    if rule not in {r for q in d.get('rounds', []) for r in q['rules']}: raise ValueError(f'{rule} never stopped this plan')
    if way.isdigit():
        if not 1 <= int(way) <= len(law[rule]['ways']): raise ValueError(f"{rule} has {len(law[rule]['ways'])} ways out")
        way = law[rule]['ways'][int(way)-1]
    elif len(card.words(way)) < 3: raise ValueError('Say in a few words what was done')
    d.setdefault('changed', {})[rule] = way.strip()
    intake.save(store(job), d)


def generic(job, words, at=None, rule=None):
    if not words.strip(): raise ValueError("Quote the person's own words")
    if rule and rule not in rules(): raise ValueError(f'There is no rule {rule}')
    HERE.mkdir(parents=True, exist_ok=True)
    intake.save(HERE/'remarks.json', (read(HERE/'remarks.json', []) or [])+[dict(film=learn.chain(job)[0].parent.name, client=owner(job), at=at, rule=rule, words=words.strip(), time=datetime.now(timezone.utc).isoformat())])


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('job', type=Path, nargs='?')
    a.add_argument('--recent', action='store_true')
    a.add_argument('--client')
    a.add_argument('--changed', nargs=2, action='append', default=[], metavar=('RULE', 'WAY'))
    a.add_argument('--keep', metavar='RULE')
    a.add_argument('--rule')
    a.add_argument('--generic', metavar='WORDS')
    a.add_argument('--at', type=float)
    for k in ('said', 'because', 'thing', 'clip'): a.add_argument('--'+k)
    a = a.parse_args()
    if a.recent:
        for f in recent(client=a.client):
            s, look = f['skeleton'], ', '.join(f'{k} {v}' for k, v in f['look'].items() if v)
            print(f"{f['name']}: {s['idea']}\n   {s['shots']} shots. Opens on {s['opening'][:120]}. Ends on {s['ending'][:120]}\n   {look or 'no repeated look'}"+''.join(f"\n   way out used for {w['rule']}: {w['way']}" for w in f['ways']))
        said = {}
        for r, w in remarks(creator.preferences.named(a.client) if a.client else None): said.setdefault(w, []).append(r)
        for w, r in list(said.items())[-LAST:]: print(f'Called generic ({", ".join(filter(None, r)) or "no rule yet"}): "{w[:240]}"')
        return
    if not a.job: raise ValueError('Name a job, or use --recent')
    job = a.job.resolve()
    if a.generic is not None: return generic(job, a.generic, a.at, a.rule)
    if a.keep: keep(job, a.keep, a.said, a.because, a.thing, a.clip, a.at)
    for r, w in a.changed: changed(job, r, w)
    if a.keep or a.changed: return print('Recorded. Resume the job')
    past = recent(job)
    found = findings(job, card.read(job/'timeline.json'), past)
    given, said = data(job).get('answers', {}), remarks(owner(job))
    print('\n\n'.join(advice(x, past, said) for x in found if not stands(x, given.get(x['rule']))) or 'Nothing stops this plan. A program cannot see whether the film is good')


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'): sys.stdout.reconfigure(encoding='utf8')
    try: main()
    except (ValueError, OSError, KeyError, subprocess.SubprocessError) as e: sys.exit(str(e))
