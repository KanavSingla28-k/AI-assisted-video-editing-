"""What a finished film teaches the creator's profile. Runs after a full-size export, never before.

  python scripts/learn.py --show                         finished films with words the profile has not learned from yet
  python scripts/learn.py --answer FILM --words "..."    their answer to the one question asked after a film
  python scripts/learn.py --apply [--words "yes"]        check draft.json and make one new version. --words where they want to be asked first
  python scripts/learn.py --skip FILM --why "..."        learn nothing from it

Add --client "<name>" for a client. Only what the person said about their film is evidence: the request, notes, reasons for
changes, and choices they explained. A plain approval, a repair, a retry and anything Claude decided say nothing about taste.
Claude writes draft.json in the profile's folder:

  film     the id that --show prints
  traits   [{id: "t8", said: ["their words"]}]                      the film supports a trait
           [{id: "t5", against: ["their words"], always: true}]     the film speaks against one. always only when they meant all films
           [{area, text, kind, when, said: [...], always: true}]    something new, fields as in creator.py
  left     {"e2": "only about this film"}                           why the other words teach nothing. Every one is answered

The program decides how sure a trait is. New in one film: a guess. In two different films, or in one film and a reference they
explained: usual. Always: only when their words say so. Two films against a trait lower it one step. Versions of a film, and
films from mostly the same clips, count as one film.
"""
import argparse, difflib, hashlib, json, os, re, sys
from datetime import datetime
from pathlib import Path
import creator, flavour, intake
from creator import AREAS, WHEN, now, read
from runtime_paths import home, root

jobs, reviews = home/'workspace/jobs', home/'workspace/reviews'
EMPTY = set('''a an the i we you me my it is this that and or to of for in on with so now yes yeah ok okay sure fine good great nice perfect cool thanks thank please just go ahead do did done all
approve approved approval accept accepted storyboard preview version number direction choose choice option export render continue proceed start make made making change changes them it's its looks look like video film reel haan ha theek hai thik karo kar do'''.split())
FOREVER = re.compile(r'\b(always|never|whenever|every (video|film|reel|time)|all (of )?(my |the )?(videos|films|reels)|from now on|in (the )?future|hamesha|har (video|reel|baar)|kabhi (bhi )?nahi)\b|हमेशा|कभी नहीं|हर (वीडियो|रील|बार)', re.I)
ORDER = ('hint', 'habit', 'rule')


def says(words):
    """Whether words hold more than a yes. 'Approve storyboard 6' is no evidence of taste."""
    return bool([w for w in re.findall(r"[^\W\d_]+(?:'\w+)?", words.lower()) if w not in EMPTY])


# Finding finished films

def chain(job):
    """A job and the ones it was revised from, oldest first."""
    out = [job]
    while (out[0]/'revision.json').exists():
        parent = Path(read(out[0]/'revision.json')['parent'])
        if not parent.exists() or parent in out: break
        out.insert(0, parent)
    return out


def earlier(job):
    """Unfinished copies of the same film, oldest first. New artwork needs a new job, and what the person said about the old one still counts."""
    b, out = read(job/'brief.json'), []
    if not b.get('raw'): return out
    for p in jobs.glob('*/v001/brief.json'):
        o = p.parent
        if o == job or p.stat().st_mtime >= (job/'brief.json').stat().st_mtime or (o/'master-qa.json').exists() or (o/'revision.json').exists(): continue
        x = read(p)
        if all(x.get(k) == b.get(k) for k in ('raw', 'request', 'client', 'noProfile')): out.append((p.stat().st_mtime, o))
    return [o for _, o in sorted(out, key=lambda y: y[0])]


def words(job):
    """[(their words, what they were about)] for one job, in the order of the work."""
    b, out = read(job/'brief.json'), []
    if not (job/'revision.json').exists(): out += [(b['request'], 'their request')]+[(x['words'], 'a reference they brought') for x in b.get('added', [])]
    elif not read(job/'revision.json')['words'].startswith('TEST'): out.append((read(job/'revision.json')['words'], 'a change to the finished preview'))
    if (job/'asked.json').exists() and not (job/'revision.json').exists(): out += [(x['words'], f"your question before the film: {x['ask']}") for x in read(job/'asked.json').get('questions', []) if x.get('words')]
    if (job/'directions-past.json').exists(): out += [(x['words'], 'three ideas they turned down') for x in read(job/'directions-past.json')]
    if (job/'direction.json').exists() and not (job/'revision.json').exists():
        d = read(job/'direction.json')
        out += [(x['words'], f"the idea they chose, {d['chosen']['title']}") for x in d.get('history', []) if d.get('chosen')]
    if (job/'notes.jsonl').exists():
        for x in map(json.loads, filter(str.strip, (job/'notes.jsonl').read_text(encoding='utf8').splitlines())): out.append((x['words'], f"storyboard {x['storyboard']}" if 'storyboard' in x else 'the preview' if 'preview' in x else 'the plan'))
    if (job/'approvals-past.json').exists(): out += [(x['reopenedBecause'], 'why the film was opened again') for x in read(job/'approvals-past.json')]
    if (job/'approvals.json').exists(): out += [(v['words'], f'approving the {k}') for k, v in read(job/'approvals.json').items()]
    return out


def footage(job):
    """The pictures and clips a job was made from, so that two films of the same clips are known as one."""
    if not (job/'media.json').exists(): return []
    return sorted({m['sha256'] for m in read(job/'media.json') if m.get('role') == 'raw' and m.get('kind') in ('video', 'still')})


def same(a, b): return bool(a) and bool(b) and len(set(a) & set(b))*2 >= min(len(set(a)), len(set(b)))


def title(job):
    p = job/'plan.json'
    return next((x['title'] for x in read(p)['decisions']['treatment'] if x.get('title')), None) if p.exists() else None


def exported():
    """[(job, words, time)] of every film that was exported in full size after an approval. Read from the work itself, so no export can be forgotten."""
    out, by_preview = [], {}
    for p in jobs.glob('*/v*/state.json'):
        s = read(p)
        if s.get('encoded'): by_preview[s['encoded']] = p.parent
        ok = read(p.parent/'approvals.json').get('preview') if (p.parent/'approvals.json').exists() else None
        if ok and (p.parent/'master-qa.json').exists() and ok['sha256'] == s.get('encoded'): out.append((p.parent, [], ok['time']))
    for p in reviews.glob('*/history.json'):
        h = read(p)
        vs, first = h['versions'], h['versions'].get('v001', {}).get('preview')
        for v in {e['version'] for e in h.get('events', []) if e['action'] == 'export'}:
            ok = vs.get(v, {}).get('accepted')
            if not ok or not (p.parent/'masters'/v/'master.mp4').exists() or first not in by_preview: continue
            said, k = [(ok['words'], 'approving the preview')], v
            while k:
                if vs[k].get('feedback'): said.insert(0, (vs[k]['feedback'], 'a small change in review'))
                k = vs[k].get('parent')
            out.append((by_preview[first], said, ok['time']))
    return sorted(out, key=lambda x: x[2])


def owner(b): return creator.preferences.named(b['client']) if b.get('client') else None


def finished(p):
    """Finished films with words this profile has not taken in. Films from before the profile, samples and films made without it teach nothing."""
    mine, out = creator.preferences.named(p['client']) if p.get('client') else None, []
    for job, more, time in exported():
        line = chain(job)
        b = read(line[0]/'brief.json')
        if not b.get('review') or b.get('noProfile') or owner(b) != mine or datetime.fromisoformat(time) < datetime.fromisoformat(p['started']['time']): continue
        clips = footage(line[0])
        known = next((f for f in p.get('films', []) if f['id'] == line[0].parent.name or same(f['clips'], clips)), None)
        x = next((x for x in out if x['id'] == (known or {}).get('id', line[0].parent.name) or same(x['clips'], clips)), None)
        if not x:
            x = dict(id=known['id'] if known else line[0].parent.name, name=title(job) or 'Untitled', clips=clips, time=time, evidence=[], job=str(job))
            out.append(x)
        x.update(time=time, job=str(job), name=title(job) or x['name'])
        have = {e['mark'] for e in x['evidence']} | set((known or {}).get('heard', []))
        for w, about in [y for j in [*earlier(line[0]), *line] for y in words(j)]+more:
            m = hashlib.sha256(flavour.plain(w).encode()).hexdigest()[:12]
            if says(w) and m not in have:
                have.add(m)
                x['evidence'].append(dict(mark=m, words=w.strip(), about=about))
    # An answer they gave after a film is about that film, whatever happened to its job since.
    for f in p.get('films', []):
        if not f.get('answers'): continue
        x = next((x for x in out if x['id'] == f['id']), None)
        if not x: out.append(x := dict({k: f[k] for k in ('id', 'name', 'clips', 'time')}, evidence=[], job=None))
        for w in f['answers']:
            m = hashlib.sha256(flavour.plain(w).encode()).hexdigest()[:12]
            if m not in f['heard'] and m not in {e['mark'] for e in x['evidence']}: x['evidence'].append(dict(mark=m, words=w, about='their answer after the film'))
    for x in out:
        for i, e in enumerate(x['evidence'], 1): e['id'] = f'e{i}'
    return out


def entry(p, x):
    """The profile's own record of a film, made when it is first heard of."""
    films = p.setdefault('films', [])
    f = next((f for f in films if f['id'] == x['id']), None)
    if not f: films.append(f := dict(id=x['id'], clips=x['clips'], heard=[]))
    f.update(name=x['name'], time=x['time'], clips=sorted({*f['clips'], *x['clips']}))
    return f


def waiting(base, p):
    """Films that still have something to teach. One whose words hold nothing new is closed at once, without a new version."""
    out, closed = [], False
    for x in finished(p):
        if x['evidence']: out.append(x)
        elif not any(f['id'] == x['id'] for f in p.get('films', [])):
            entry(p, x)
            closed = True
    if closed: intake.save(base/'profile.json', p)
    return out


# Turning words into taste

def problems(d, p, x):
    bad = [f'draft.json: unknown {k}' for k in sorted(set(d)-{'film', 'traits', 'left'})]
    have, no = {t['id']: t for t in p['traits']}, {flavour.plain(t['text']) for t in p['dropped']}
    used, named = set(), [t.get('id') for t in d.get('traits', []) if t.get('id')]
    if len(set(named)) != len(named): bad.append('Name each trait once')
    for i, t in enumerate(d.get('traits', []), 1):
        n, old = t.get('id') or f'trait {i}', have.get(t.get('id'))
        bad += [f'{n}: does not understand {k}' for k in sorted(set(t)-({'id', 'said', 'against', 'always'} if t.get('id') else {'area', 'text', 'kind', 'when', 'said', 'always'}))]
        if t.get('id') and not old: bad.append(f'{n}: there is no such trait')
        quotes = t.get('said', [])+t.get('against', [])
        if not quotes or t.get('said') and t.get('against'): bad.append(f'{n}: needs their words, either for it or against it')
        for q in quotes:
            hit = [e['id'] for e in x['evidence'] if flavour.plain(q) and f' {flavour.plain(q)} ' in f" {flavour.plain(e['words'])} "]
            if not hit: bad.append(f'{n}: they never said "{q}" about this film')
            elif not says(q): bad.append(f'{n}: "{q}" is a yes, not a taste')
            used.update(hit)
        if t.get('always') and not any(FOREVER.search(q) for q in quotes): bad.append(f'{n}: always needs their words for all films, such as "always" or "in every video"')
        if t.get('always') and t.get('id') and not t.get('against'): bad.append(f'{n}: write a new trait for a rule, or let them raise this one themselves')
        if t.get('id'): continue
        text = str(t.get('text', '')).strip()
        if not text or '\n' in text or len(text) > creator.LONG: bad.append(f'{n}: say it in one short sentence')
        if t.get('area') not in AREAS: bad.append(f"{n}: area must be one of {', '.join(AREAS)}")
        if t.get('kind', 'like') not in ('like', 'avoid'): bad.append(f'{n}: kind is like or avoid')
        if not set(t.get('when', [])) <= set(WHEN): bad.append(f"{n}: when takes {', '.join(WHEN)}")
        if flavour.plain(text) in no: bad.append(f'{n}: they already said this is not them')
        if flavour.plain(text) in {flavour.plain(y['text']) for y in p['traits']}: bad.append(f'{n}: the profile has this already. Name it by its id')
    left = d.get('left', {})
    ids = {e['id'] for e in x['evidence']}
    bad += [f'left: there is no {k}' for k in left if k not in ids]
    bad += [f"{e['id']}: use it, or say in left why it teaches nothing: \"{e['words'][:80]}\"" for e in x['evidence'] if e['id'] not in used and not str(left.get(e['id'], '')).strip()]
    return bad


def weigh(t, refs):
    """How sure a trait is after a film. Films only raise a guess to usual. A rule comes from their words alone."""
    seen = t['films']
    if not seen[-1].get('against'):
        films = {y['film'] for y in seen if not y.get('against')}
        explained = any(not refs[s['ref']]['own'] for s in t.get('seen', []) if s['ref'] in refs)
        if t['level'] == 'hint' and (len(films) >= 2 or explained): t['level'] = 'habit'
        return
    lately = set()
    for y in reversed(seen):
        if not y.get('against') or y.get('counted'): break
        lately.add(y['film'])
    if len(lately) >= 2:
        for y in seen: y['counted'] = True
        t['level'] = ORDER[max(0, ORDER.index(t['level'])-1)]


def apply(base, p, d, consent=''):
    """One film, one new version. Nothing is stored unless all of it holds."""
    x = next((x for x in waiting(base, p) if x['id'].startswith(str(d.get('film') or '?'))), None)
    if not x: raise ValueError('No finished film with this id is waiting. See --show')
    if not p['automatic'] and not consent.strip(): raise ValueError('They want to be asked before their profile changes. Show them what you would change, and quote their yes in --words')
    bad = problems(d, p, x)
    if bad: raise ValueError('\n'.join(bad))
    refs, have, was = {r['id']: r for r in p['references']}, {t['id']: t for t in p['traits']}, creator.voice(p) if p['version'] else ''
    for t in d.get('traits', []):
        got = [dict(film=x['id'], name=x['name'], words=q, **({'against': True} if t.get('against') else {})) for q in t.get('said') or t['against']]
        if t.get('id'):
            old = have[t['id']]
            # A guess they speak against is gone, and so is anything they now rule out for good.
            if t.get('against') and (old['level'] == 'hint' or t.get('always')):
                creator.drop(p, old)
                continue
        else:
            old = dict(dict(kind='like', when=[]), **{k: t[k] for k in ('area', 'text', 'kind', 'when') if k in t}, id=creator.new_id(p), seen=[], said=[], by='Claude', level='rule' if t.get('always') else 'hint', films=[])
            p['traits'].append(old)
        old.setdefault('films', []).extend(got)
        weigh(old, refs)
    f = entry(p, x)
    f['heard'] = sorted({*f['heard'], *(e['mark'] for e in x['evidence'])})
    f['left'] = {**f.get('left', {}), **{e['words']: d['left'][e['id']] for e in x['evidence'] if e['id'] in d.get('left', {})}}
    if not d.get('traits'):
        intake.save(base/'profile.json', p)
        creator.journal(base, 'nothing learned', '', film=x['name'])
        changed = []
    else:
        creator.commit(base, p, f"Learned from your film {x['name']}")
        creator.journal(base, 'learned', '\n'.join(q for t in d['traits'] for q in t.get('said') or t['against']), film=x['name'], version=p['version'], **({'agreed': consent.strip()} if consent.strip() else {}))
        changed = [l for l in difflib.unified_diff(was.splitlines(), creator.voice(p).splitlines(), lineterm='', n=0) if l[:1] in '+-' and l[:3] not in ('+++', '---') and l[1:].strip() and not l[1:].startswith('Version ')]
    if (base/'draft.json').exists(): (base/'draft.json').replace(base/f"versions/film-{x['id'][:8]}-{len(list((base/'versions').glob('film-*')))+1}.json")
    return x, changed


def film(p, name):
    hits = [f for f in p.get('films', []) if f['id'].startswith(name)]
    if len(name) < 4 or len(hits) != 1: raise ValueError('Name a finished film by its id. See --show')
    return hits[0]


def answer(base, p, name, said):
    """What they said when asked about the film. It waits to be learned like the rest."""
    if not says(said): raise ValueError('That holds no taste. There is nothing to learn from it')
    for x in finished(p):
        if x['id'].startswith(name): entry(p, x)
    f = film(p, name)
    f.setdefault('answers', []).append(said.strip())
    intake.save(base/'profile.json', p)
    creator.journal(base, 'said', said.strip(), about=f"the finished film {f['name']}")


def skip(base, p, name, why):
    if not why.strip(): raise ValueError('Say why nothing is learned')
    x = next((x for x in waiting(base, p) if len(name) >= 4 and x['id'].startswith(name)), None)
    if not x: raise ValueError('No finished film with this id is waiting. See --show')
    f = entry(p, x)
    f.update(heard=sorted({*f['heard'], *(e['mark'] for e in x['evidence'])}), skipped=why.strip())
    intake.save(base/'profile.json', p)


# Called by the export and by the next film

def left(client=None):
    """(films still waiting, whether the profile updates itself). Nothing when there is no profile."""
    base = creator.folder(client)
    if not (base/'profile.json').exists(): return [], False
    with creator.alone(base):
        p = creator.load(base)
        return (waiting(base, p), p['automatic']) if p['version'] else ([], False)


def remind(client=None, preview=None, out=sys.stdout):
    """After an export. The film is already safe, so nothing here may fail it. A review knows its film only by the first preview."""
    try:
        if preview: client = next((read(p.parent/'brief.json').get('client') for p in jobs.glob('*/v*/state.json') if read(p).get('encoded') == preview), None)
        films, automatic = left(client)
        for x in films: print(f"\"{x['name']}\" can teach their profile ({len(x['evidence'])} things they said). Follow creator-profile, \"After a film\": python scripts/learn.py --show{f' --client \"{client}\"' if client else ''}{'' if automatic else '. Ask them first'}", file=out, flush=True)
    except Exception as e: print(f'The film is exported. The profile has not learned from it yet ({e}). The next film will ask for it', file=out, flush=True)


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('--show', action='store_true')
    a.add_argument('--apply', action='store_true')
    a.add_argument('--answer', metavar='FILM')
    a.add_argument('--skip', metavar='FILM')
    a.add_argument('--client')
    a.add_argument('--words', default='')
    a.add_argument('--why', default='')
    a = a.parse_args()
    if sum(map(bool, (a.show, a.apply, a.answer, a.skip))) != 1: raise ValueError('Choose one action. See --help')
    base = creator.folder(a.client)
    if not (base/'profile.json').exists(): raise ValueError('There is no profile yet. Make one with creator.py --start')
    with creator.alone(base):
        p = creator.load(base)
        if a.answer:
            answer(base, p, a.answer, a.words)
            print('Written down. Run --show, then write draft.json')
        elif a.skip:
            skip(base, p, a.skip, a.why)
            print('Nothing is learned from it')
        elif a.apply:
            x, changed = apply(base, p, read(base/'draft.json'), a.words)
            print(f"Learned from {x['name']}, version {p['version']}:" if changed else f"Nothing new to learn from {x['name']}. The profile stays at version {p['version']}", *changed, sep='\n')
        else:
            films = waiting(base, p)
            if not films: print('Every finished film has been learned from')
            for x in films:
                print(f"\n{x['id'][:8]} | {x['name']} | exported {x['time'][:10]}")
                for e in x['evidence']: print(f"  {e['id']} about {e['about']}: \"{e['words']}\"")
            if films: print('\nChanges need no question first' if p['automatic'] else '\nAsk them before you apply anything')


if __name__ == '__main__':
    os.chdir(root)
    sys.stdout.reconfigure(encoding='utf8')
    try: main()
    except (ValueError, OSError) as e: sys.exit(str(e))
