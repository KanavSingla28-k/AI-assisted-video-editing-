"""What one film does with the creator's profile.

  python scripts/taste.py JOB [--kind talking event]     the traits this film must answer, rules first

A new job keeps a copy of the profile in brief.json, so a later change of taste never alters a film that has begun, and a job
without a copy works as it always did. The order is: this film's request, what they fixed or brought for it, the direction they
chose, their rules, their habits, the library.

Each direction, concept or talk.json says what it does with the profile, in the field taste:

  kind    what sort of film it is, a list from travel, event, everyday, talking, explainer, product, story
  uses    {"t2": "what in this film shows it"}
  aside   {"t8": "why not here"}. A rule needs more: {"said": "their words for this film"} or {"clips": "what the clips cannot give"}

The program checks that every trait which counts is answered and that quotes are real. Whether the film truly shows a trait is
for the person to say. The independent reviewer is never told any of this.
"""
import argparse, json, re, sys
from pathlib import Path

WHEN = ('travel', 'event', 'everyday', 'talking', 'explainer', 'product', 'story')
WEIGHT = dict(rule=2, habit=1, hint=.25)
MOST = .8       # what loved ideas or moods can add at most, so that one word of the request always counts for more


def read(p): return json.loads(p.read_text(encoding='utf-8-sig'))
def plain(s): return ' '.join(re.findall(r'\w+', str(s).lower()))


# The copy a job keeps

def take(client=None):
    """What a new job needs of the profile: the traits, and which ideas lie close. Their long quotes and references stay at home."""
    import creator
    base = creator.folder(client)
    if not (base/'profile.json').exists(): return None
    with creator.alone(base): p = creator.load(base)
    if not p['version'] or not p['traits']: return None
    return dict(version=p['version'], traits=[{k: t[k] for k in ('id', 'area', 'text', 'kind', 'level', 'when', 'part', 'set') if k in t} for t in p['traits']],
                moods=leaning(p), love=p['ideas']['love'], no=p['ideas']['no'], **{k: p[k] for k in ('signature', 'techniques') if p.get(k)})


def leaning(p):
    """Mood words of the library that this person's own lines and loved ideas lean to, from 0 to 1."""
    import directions, references
    cards, out = references.cards(), {}
    known = {m for r in directions.recipes().values() for m in r['moods']} | {m for c in cards.values() for m in c.get('moods', [])}
    for t in p['traits']:
        if t['kind'] != 'like' or t.get('when'): continue
        words = {w for w in plain(' '.join([t['text'], *(q for q in t.get('said', []) if len(q) <= 120)])).split() if len(w) >= 4}
        for m in known:
            if any(w.startswith(m[:max(4, len(m)-2)]) for w in words): out[m] = out.get(m, 0)+WEIGHT[t['level']]
    for i in p['ideas']['love']:
        for m in cards.get(str(i), {}).get('moods', []): out[m] = out.get(m, 0)+1
    top = max(out.values(), default=1)
    return {m: round(v/top, 2) for m, v in sorted(out.items())}


def of(job):
    p = job/'brief.json'
    return read(p).get('profile') if p.exists() else None


def near(profile, moods, films):
    """How close an idea lies to this person, and why. Never enough to outweigh one word of the request."""
    if not profile: return 0, []
    shared = sorted((m for m in set(moods) if profile['moods'].get(m)), key=lambda m: -profile['moods'][m])
    love, no = set(films) & set(profile['love']), set(films) & set(profile['no'])
    score = min(MOST, sum(profile['moods'][m] for m in shared)*MOST/2)+(MOST if love else 0)-(.3 if no else 0)
    return score, [*shared, *(['an idea they love'] if love else []), *(['an idea they turned down'] if no else [])]


# What a film says about it

def spoken(job):
    """Everything they said about this film."""
    out = [read(job/'brief.json').get('request', '')] if (job/'brief.json').exists() else []
    if (job/'notes.jsonl').exists(): out += [json.loads(x)['words'] for x in (job/'notes.jsonl').read_text(encoding='utf8').splitlines() if x.strip()]
    if (job/'direction.json').exists(): out += [x['words'] for x in read(job/'direction.json').get('history', [])]
    if (job/'asked.json').exists(): out += [x['words'] for x in read(job/'asked.json').get('questions', []) if x.get('words')]
    for n in ('approvals-past.json', 'directions-past.json'):
        if (job/n).exists(): out += [x.get('reopenedBecause') or x.get('words') or '' for x in read(job/n)]
    return [plain(x) for x in out]


def counts(t, kind): return not t.get('when') or bool(set(t['when']) & set(kind))


def problems(given, profile, said=(), full=False, name='', joins=None):
    """What is missing or untrue. full asks for every habit too, as the film that is really made must. joins are the ones it has."""
    if not profile: return []
    n = name+': ' if name else ''
    if not isinstance(given, dict) or set(given)-{'kind', 'uses', 'aside'}: return [n+'write taste with kind, uses and aside, to say what this does with their profile. See scripts/taste.py']
    kind, uses, aside = given.get('kind') or [], given.get('uses') or {}, given.get('aside') or {}
    if not isinstance(kind, list) or not kind or not set(kind) <= set(WHEN): return [f"{n}taste.kind is a list from {', '.join(WHEN)}"]
    if not isinstance(uses, dict) or not isinstance(aside, dict): return [n+'uses and aside name traits, as in {"t2": "..."}']
    have, bad = {t['id']: t for t in profile['traits']}, []
    for k in [*uses, *aside]:
        if k not in have: bad.append(f'{n}their profile has no {k}')
        elif not counts(have[k], kind): bad.append(f"{n}{k} is only for {', '.join(have[k]['when'])}")
    bad += [f'{n}{k} is both used and set aside' for k in set(uses) & set(aside)]
    bad += [f'{n}say what shows {k}' for k, v in uses.items() if not isinstance(v, str) or not v.strip()]
    for k, v in aside.items():
        if have.get(k, {}).get('level') == 'rule':
            if not isinstance(v, dict) or len(v) != 1 or set(v)-{'said', 'clips'} or not str(next(iter(v.values()))).strip(): bad.append(f'{n}{k} is a rule of theirs. Set it aside only with {{"said": "their words for this film"}} or {{"clips": "what the clips cannot give"}}')
            elif 'said' in v and not (plain(v['said']) and any(f" {plain(v['said'])} " in f' {x} ' for x in said)): bad.append(f"{n}they never said \"{v['said']}\" about this film")
        elif not isinstance(v, str) or not v.strip(): bad.append(f'{n}say why {k} is set aside')
    for t in profile['traits']:
        if t['id'] in uses or t['id'] in aside or not counts(t, kind): continue
        if t['level'] == 'rule' or full and t['level'] == 'habit': bad.append(f"{n}use or set aside {t['id']}: {t['text']}")
    if joins is not None:
        for k in uses:
            t = have.get(k, {})
            if t.get('part') == 'joins' and t['kind'] == 'like' and t.get('set', {}).get('use') and not set(t['set']['use']) & set(joins): bad.append(f"{n}it claims {k}, and has none of these joins: {', '.join(t['set']['use'])}")
    return bad


def record(given, profile):
    """What the plan remembers and the storyboard shows."""
    have, name = {t['id']: t for t in profile['traits']}, dict(rule='Always', habit='Usually', hint='Maybe')
    def rows(xs): return [dict(id=k, level=('Never' if have[k]['level'] == 'rule' else 'Usually avoids') if have[k]['kind'] == 'avoid' else name[have[k]['level']], text=have[k]['text'], how=v if isinstance(v, str) else f"You said: \"{v['said']}\"" if 'said' in v else v['clips'])
                          for k, v in sorted(xs.items(), key=lambda x: [*WEIGHT].index(have[x[0]]['level']))]
    return dict(profile=dict(version=profile['version'], given=given, uses=rows(given.get('uses') or {}), aside=rows(given.get('aside') or {})))


def kept(job, plan):
    """Refuse a plan that says nothing about the profile its job was started with."""
    profile = of(job)
    if not profile: return
    told = next((x['profile'] for x in plan['decisions']['treatment'] if 'profile' in x), None)
    bad = ['the plan says nothing about it'] if not told or told.get('version') != profile['version'] else problems(told['given'], profile, spoken(job), True)
    if bad: raise ValueError('Their profile: '+'; '.join(bad)+'. Fill in taste and make the plan again with story.py or talk.py')
    # The page repeats the profile's own words, whatever the plan claims they are.
    told.update(record(told['given'], profile)['profile'])


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf8')
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('job', type=Path)
    a.add_argument('--kind', nargs='*', default=[], choices=WHEN)
    a = a.parse_args()
    p = of(a.job)
    if not p: sys.exit('This job has no profile. It works as before')
    for t in sorted(p['traits'], key=lambda t: [*WEIGHT].index(t['level'])):
        if not a.kind or counts(t, a.kind): print(f"{t['id']} | {t['level']} | {'avoid: ' if t['kind'] == 'avoid' else ''}{t['text']}{' | only '+', '.join(t['when']) if t.get('when') else ''}")
