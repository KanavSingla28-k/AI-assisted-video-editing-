"""Where a film's idea comes from: what the pictures mean to the person, and a real detail or gesture in them. In a sincere film it is about people and what the person said of them, in a playful one something impossible may happen to it, in a funny one a form gives every clip a job. Phase 1 of the better pipeline.

  python scripts/ideas.py JOB --ask "question" ...        up to three short questions to the person, once for each film
  python scripts/ideas.py JOB --answer 2 --words "..."    their exact answer to question 2
  python scripts/ideas.py JOB --alone "why"               no question was needed, or they did not answer. The storyboard says so
  python scripts/ideas.py JOB --library "words"           library ideas for this film, their loved ones first. What is shown is remembered
  python scripts/ideas.py JOB                             check the idea part of the film card
  python scripts/ideas.py --note "their exact words"      put a thought in their notebook, at any time. --client NAME for a client
  python scripts/ideas.py --notebook                      thoughts and ideas that no film has used yet

There is no second form. The film card, JOB/understanding/card.json (see card.py), holds for new jobs:

  brought   their own idea for this film, quoted. Left out when they named only a wish, an event or a look. Judge it by meaning, not by length
  limit     the one limit that helps this film: one place, one object, one sentence, one colour, no words. A sincere film may go without
  tone      {is: "sincere", "playful" or "funny", why}. Judged from what they said, never from the clips alone. It decides what leads: people, magic, or a form
  pairings  not for a sincere film. Twelve quick ones, written before judging any: [[A, B, C], ...]. A is a real gesture or thing, B what happens to it, C what the viewer feels
  library   [{film, used, why}] for at least three of the cards that --library showed: used in one of the three ideas, or refused, and why
  ideas     the three that survive: {idea, thing, clip, at, with, from, first, turn, feel, camera}. thing, clip and at are A, what is really in the picture.
            with is B, what happens to it. from says where B was found: {picture: "what in the frame makes it possible"}, {film: 51}, {said: "their words"}
            or {note: "n3"}. An outside form is only for a film they want funny: {form: "a news report", funny: "their words that ask for it"}.
            camera is what the camera does, from where to where: "starts on the wet sand and rises to the friends".
            first, turn and feel are C in plain words: what we see first, what changes, and what we feel at the end. The one that is made has chosen: true, and the others say in left why not, unless the person chose

The program checks that quotes, clips and cards are real and that nothing is missing. Whether an idea is good is for the person to say.
"""
import argparse, json, subprocess, sys
from pathlib import Path
import card, creator, intake, references, taste
from runtime_paths import home

MOST, PAIRS, ANSWERED = 3, 12, 3        # questions for each film, quick pairings, library cards that get an answer
FROM = ('picture', 'film', 'said', 'note', 'form')
TONES = ('sincere', 'playful', 'funny')


def read(p, other=None): return card.read(p) if Path(p).exists() else other
def wanted(job): return bool((read(job/'brief.json', {}) or {}).get('ideas')) and card.wanted(job)
def base(job): return creator.folder(read(job/'brief.json', {}).get('client'))


# Questions to the person

def asked(job): return read(job/'asked.json', {}) or {}
def replies(job): return [x['words'] for x in asked(job).get('questions', []) if x.get('words')]


def ask(job, questions):
    if asked(job): raise ValueError('They are asked once for each film, and that has been settled')
    questions = [q.strip() for q in questions]
    if not 1 <= len(questions) <= MOST or not all(questions) or len(set(questions)) != len(questions): raise ValueError(f'Ask one to {MOST} different questions')
    if any(len(q) > 160 or '\n' in q for q in questions): raise ValueError('Keep each question to one short line')
    intake.save(job/'asked.json', dict(questions=[dict(ask=q, words=None) for q in questions], time=creator.now()))


def answer(job, n, words):
    d = asked(job)
    if not 1 <= n <= len(d.get('questions', [])): raise ValueError('There is no question with that number')
    if not words.strip(): raise ValueError("Quote the person's own words")
    d['questions'][n-1]['words'] = words.strip()
    intake.save(job/'asked.json', d)


def alone(job, why):
    if not why.strip(): raise ValueError('Say why the film goes on without their answers')
    if replies(job): raise ValueError('They answered. Use what they said')
    intake.save(job/'asked.json', dict(asked(job), alone=why.strip()))


# The library

def lately():
    """Library films behind the ideas of earlier films, so the same ones do not come back every time."""
    out = set()
    for p in (home/'workspace/jobs').glob('*/v001/understanding/card.json'):
        try: out |= {x['from']['film'] for x in card.read(p).get('ideas') or [] if x.get('chosen') and 'film' in (x.get('from') or {})}
        except (ValueError, KeyError, TypeError, AttributeError): pass
    return out


def look(job, words):
    """Library ideas for this film. Their loved ones come first, and the ones they turned down never come."""
    if not words.strip(): raise ValueError('Say in a few words what this film is about, its feeling and its form')
    own, have = taste.of(job) or {}, references.cards()
    love, no = own.get('love', []), set(own.get('no', []))
    first = [have[str(i)] for i in love if have.get(str(i), {}).get('usable')]
    near = lambda c: taste.near(own or None, c['moods'], [c['id']])[0]
    out = first+[c for c in references.search(words, have, 10+len(love)+len(no), near) if c['id'] not in {*love, *no}][:10]
    p = job/'understanding/library.json'
    old = read(p, dict(words=[], shown=[]))
    p.parent.mkdir(exist_ok=True)
    intake.save(p, dict(words=list(dict.fromkeys([*old['words'], words.strip()])), shown=list(dict.fromkeys([*old['shown'], *(c['id'] for c in out)]))))
    return out, set(love)


# The notebook

def notes(where):
    p = where/'notebook.jsonl'
    return [json.loads(x) for x in p.read_text(encoding='utf8').splitlines() if x.strip()] if p.exists() else []


def unused(where):
    rows = notes(where)
    gone = {x['used'] for x in rows if 'used' in x}
    return [x for x in rows if 'id' in x and x['id'] not in gone]


def note(where, words, **more):
    """One line is added. A thought or idea that is already there is not written twice."""
    if not words.strip(): raise ValueError('There is nothing to write down')
    with creator.alone(where):
        rows = [x for x in notes(where) if 'id' in x]
        same = next((x for x in rows if taste.plain(x['words']) == taste.plain(words)), None)
        if same: return same['id']
        x = dict(id=f'n{len(rows)+1}', words=words.strip(), time=creator.now(), **(more or dict(kind='thought')))
        with (where/'notebook.jsonl').open('a', encoding='utf8') as f: f.write(json.dumps(x, ensure_ascii=False)+'\n')
        return x['id']


def away(job):
    """After the storyboard is approved, the ideas that were not made go to the notebook with the reason."""
    if not wanted(job) or read(job/'brief.json').get('noProfile'): return
    ideas, where, chose = read(card.path(job), {}).get('ideas') or [], base(job), (read(job/'direction.json', {}) or {}).get('chosen')
    for x in ideas:
        if not x.get('chosen'): note(where, x['idea'], kind='idea', film=job.parent.name, why=x.get('left') or (f"They chose \"{chose['title']}\"" if chose else 'Another idea was made'))
        elif 'note' in x['from'] and not any(y.get('used') == x['from']['note'] for y in notes(where)):
            with creator.alone(where), (where/'notebook.jsonl').open('a', encoding='utf8') as f: f.write(json.dumps(dict(used=x['from']['note'], film=job.parent.name, time=creator.now()))+'\n')


def turned_down(job, words):
    """Three ideas they refused are kept with their reason, and may not come back in this film."""
    c = read(card.path(job), {}) or {}
    if not wanted(job): return []
    if not read(job/'brief.json').get('noProfile'):
        for x in c.get('ideas') or []: note(base(job), x['idea'], kind='idea', film=job.parent.name, why=f'They said: "{words.strip()}"')
    return [x['idea'] for x in c.get('ideas') or []]


# The idea part of the film card

def quoted(words, said): return bool(taste.plain(words)) and any(f' {taste.plain(words)} ' in f' {s} ' for s in said)


def brought(job):
    """Their own idea for this film, or nothing. A quote that is not theirs counts as nothing."""
    c = read(card.path(job), {}) or {}
    return c['brought'] if wanted(job) and quoted(c.get('brought', ''), taste.spoken(job)) else None


def pick(job, n):
    """They chose idea n on the page."""
    c = card.read(card.path(job))
    for i, x in enumerate(c['ideas'], 1):
        x.pop('chosen', None)
        if i == n: x['chosen'] = True
    intake.save(card.path(job), c)


def sincere(c): return isinstance(c.get('tone'), dict) and c['tone'].get('is') == 'sincere'


def problems(job, c, final=False):
    """What is missing or untrue. final also asks which one is made, as the storyboard needs to know."""
    said, bad, d = taste.spoken(job), [], asked(job)
    if not (d.get('alone') or replies(job)): bad.append('ask them up to three short questions with ideas.py --ask and record the answers, or say with --alone why the film goes on without')
    if 'brought' in c and not quoted(c['brought'], said): bad.append(f"brought: they never said \"{c['brought']}\" about this film")
    tone = c.get('tone')
    calm = sincere(c)
    if card.empty(c.get('limit', '')) and not (calm and 'limit' not in c): bad.append('limit: name the one limit that helps this film')
    if not isinstance(tone, dict) or tone.get('is') not in TONES or len(card.words(tone.get('why', ''))) < 3: bad.append('tone: say whether the film is sincere, playful or funny, and why')
    pairs = c.get('pairings') or []
    if calm and not pairs: pass        # both films lost in blind tests began with a thing and what happens to it
    elif len(pairs) != PAIRS or any(not isinstance(p, list) or len(p) != 3 or not all(isinstance(x, str) and x.strip() for x in p) for p in pairs): bad.append(f'pairings: write {PAIRS} quick ones, each [A, B, C]')
    elif len({taste.plain(' '.join(p)) for p in pairs}) < PAIRS: bad.append('pairings: two are the same')

    ideas = c.get('ideas') or []
    bad += card.trio(ideas, card.media(job))
    old = {taste.plain(t) for p in read(job/'directions-past.json', []) or [] for t in p.get('ideas', [])}
    have, book = references.cards(), {x['id']: x for x in notes(base(job))if 'id' in x}
    for i, x in enumerate(ideas, 1):
        if taste.plain(x.get('idea', '')) in old: bad.append(f'idea {i}: they turned this one down')
        if card.empty(x.get('with', '')): bad.append(f'idea {i}: say in with what happens to the thing')
        for k, what in (('first', 'we see first'), ('turn', 'changes'), ('feel', 'we feel at the end')):
            if len(card.words(x.get(k, ''))) < 3 or card.empty(x[k]): bad.append(f'idea {i}: say in {k} what {what}')
        if len(card.words(x.get('camera', ''))) < 3 or card.empty(x['camera']): bad.append(f'idea {i}: say in camera what the camera does, from where to where')
        f = x.get('from')
        if not isinstance(f, dict) or len(set(f)-{'funny'}) != 1 or not set(f)-{'funny'} <= set(FROM): bad.append(f"idea {i}: from is one of {', '.join(FROM)}")
        elif 'said' in f and not quoted(f['said'], said): bad.append(f"idea {i}: they never said \"{f['said']}\" about this film")
        elif 'note' in f and f['note'] not in book: bad.append(f"idea {i}: their notebook has no {f['note']}")
        elif 'picture' in f and card.empty(f['picture']): bad.append(f'idea {i}: say in picture what in the frame makes it possible')
        elif 'form' in f and card.empty(f['form']): bad.append(f'idea {i}: name the form')
        elif 'form' in f and not quoted(f.get('funny', ''), said): bad.append(f'idea {i}: an outside form is only for a film they asked to be funny. Quote them in funny')

    shown, rows = (read(job/'understanding/library.json', {}) or {}).get('shown', []), c.get('library') or []
    if not shown and have: bad.append('search the library for this film with ideas.py --library, whatever the request says')
    for x in rows:
        if x.get('film') not in shown: bad.append(f"library: card {x.get('film')} was not looked at for this film")
        if not isinstance(x.get('used'), bool) or len(card.words(x.get('why', ''))) < 4 or card.empty(x['why']): bad.append(f"library: say of card {x.get('film')} whether it is used, and why")
    if len({x.get('film') for x in rows}) < min(ANSWERED, len(shown)): bad.append(f'library: say of at least {ANSWERED} cards that were shown why they are used or refused')
    lent = {x['from']['film'] for x in ideas if isinstance(x.get('from'), dict) and 'film' in x['from']}
    if lent != {x.get('film') for x in rows if x.get('used')}: bad.append('library: the cards marked used must be the ones the ideas name in from')

    if final:
        chose = (read(job/'direction.json', {}) or {}).get('chosen') or {}
        if chose.get('card') and not (len(ideas) >= chose['card'] and ideas[chose['card']-1].get('chosen')): bad.append(f"they chose idea {chose['card']}, and the card has another one")
        if not chose.get('card') and any(card.empty(x.get('left', '')) for x in ideas if not x.get('chosen')): bad.append('say in left why each of the other two ideas is not made')
    return bad


def advice(c):
    """Something to think about. It never stops a film."""
    if sincere(c): return ['A sincere film: is the idea about somebody, and about what the person said of them? And would a stranger get it with no circle, arrow or caption to explain it? If not, take another idea']
    if (c.get('tone') or {}).get('is') != 'funny' or any('form' in (x.get('from') or {}) for x in c.get('ideas') or []): return []
    return ['A funny film, and none of the three ideas is a form that gives every clip a job (a manual, an exam, house rules). Is there none that fits?']


# What the person reads

def born(x, job):
    """Where an idea begins and what happens to it, in one line."""
    f = x['from']
    where = f"the picture itself: {f['picture']}" if 'picture' in f else f"a form from outside video: {f['form']}" if 'form' in f else 'an idea from the reference library' if 'film' in f else f"your words: \"{f['said']}\"" if 'said' in f else 'your notebook'
    return f"{x['thing']} ({x['clip']}, {x.get('at', 0):g} s): {x['with']}. Found in {where}"


def plainly(x): return f"First: {x['first'].rstrip('.')}. Then: {x['turn'].rstrip('.')}. At the end: {x['feel'].rstrip('.')}. The camera: {x['camera'].rstrip('.')}"


def told(job, c):
    """Rows for the storyboard."""
    x, d = next(x for x in c['ideas'] if x.get('chosen')), asked(job)
    rows = c.get('library') or []
    used = [r for r in rows if r['used'] and r['film'] == x['from'].get('film')]
    n = len((read(job/'understanding/library.json', {}) or {}).get('shown', []))
    out = [('Where it comes from', born(x, job)), ('What we see and feel', plainly(x))]+([('The one limit', c['limit'])] if c.get('limit') else [])
    out.append(('Your part', ' / '.join(f'"{w}"' for w in replies(job)) if replies(job) else f"No answer from you is in this film. {d.get('alone', '')}"))
    out.append(('The library', f"{n} ideas looked at. "+(f"Used here: {used[0]['why']}" if used else 'None is in this film. '+'; '.join(r['why'].rstrip('.') for r in rows if not r['used'])[:300])))
    return out


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('job', type=Path, nargs='?')
    a.add_argument('--ask', nargs='+', metavar='QUESTION')
    a.add_argument('--answer', type=int, metavar='NUMBER')
    a.add_argument('--alone', metavar='WHY')
    a.add_argument('--library', metavar='WORDS')
    a.add_argument('--note', metavar='WORDS')
    a.add_argument('--notebook', action='store_true')
    a.add_argument('--client')
    a.add_argument('--words', default='')
    a = a.parse_args()
    if a.note is not None: return print('Written down as', note(creator.folder(a.client), a.note))
    if a.notebook:
        for x in unused(creator.folder(a.client)): print(f"{x['id']} | {x['kind']} | {x['words']}"+(f" | {x['why']}" if x.get('why') else ''))
        return
    if not a.job: raise ValueError('Name a job, or use --note or --notebook')
    job = a.job.resolve()
    if a.ask:
        ask(job, a.ask)
        print(*(f'{i}. {q}' for i, q in enumerate(a.ask, 1)), sep='\n')
    elif a.answer is not None: answer(job, a.answer, a.words)
    elif a.alone is not None: alone(job, a.alone)
    elif a.library is not None:
        found, love = look(job, a.library)
        worn = lately()
        for c in found: print(f"{c['id']} | {c['idea']} | shape: {', '.join(c['shape'])} | with a phone: {c['fits']}{' | they love this one' if c['id'] in love else ''}{' | behind an earlier film' if c['id'] in worn else ''}")
        print('Take only the idea. Refusing all of them is a real answer. Say of at least three on the card why they are used or refused')
    else:
        if not card.path(job).exists(): raise ValueError('There is no understanding/card.json yet')
        bad = problems(job, card.read(card.path(job)))
        if bad: raise ValueError('\n'.join(bad))
        for x in advice(card.read(card.path(job))): print(x)
        print('The three ideas can be shown')


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'): sys.stdout.reconfigure(encoding='utf8')
    try: main()
    except (ValueError, OSError, KeyError, subprocess.SubprocessError) as e: sys.exit(str(e))
