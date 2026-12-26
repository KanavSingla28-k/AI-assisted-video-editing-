"""The creator's profile: who they are as an editor, in voice.md, with the evidence behind every line.

  python scripts/creator.py --start --words "their exact words" [--automatic]     --automatic when they agreed to updates after every film
  python scripts/creator.py --add-reference "<file>" ... --words "what they love in it" [--own]     --own for a film of theirs
  python scripts/creator.py --said "their exact words" --about "what it was about"   something they said about their taste
  python scripts/creator.py --ideas [words]             idea cards from the library that lie close to their references
  python scripts/creator.py --draft                     check draft.json, write voice.md and the page they answer
  python scripts/creator.py --answer answers.txt        record what they answered, in the words of that page
  python scripts/creator.py --undo [N] --words "..."    go back to version N, or one version
  python scripts/creator.py --show

Add --client "<name>" to any of them for a client. Each person has a folder of their own in workspace/creators, which Git
ignores. draft.json is the only file there that Claude writes by hand. It holds, all optional:

  cards    [{id: "r1", ...}]     one card for each reference, with the fields of a library card
  traits   [{area, text, kind, when, seen, said, part, set}]
             area   one of AREAS. kind is like (usual) or avoid. when is a list from WHEN, left out for every film
             seen   [{ref: "r1", at: 3.2, saw: "..."}]      said  ["words they really wrote"]      one of the two is needed
             part and set   real settings, as in flavour.py
             id     only to add evidence to a trait that exists. A trait they have not answered may get a new text too,
                    and so may one that holds a long answer of theirs: the answer stays under it, word for word
             from   "t9" when it was said in their answer to t9. They said it, so it is a habit at once, not a guess
  cannot   [{text, why}]         what they want and the editor cannot do
  ideas    [{film: 453, why}]    up to six idea cards for them to mark

A new draft replaces the hints of the last one that nobody answered, so repeat those that still hold. Hints never count as
approved taste: only their answer, or their own edit of voice.md, makes a trait usual or a rule.
"""
import argparse, contextlib, difflib, hashlib, html, json, msvcrt, os, re, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import analyze, directions, flavour, intake, preferences, references, songmap, speech, storyboard
from directions import now, read
from runtime_paths import home, root

store = home/'workspace/creators'
AREAS = dict(who='As a storyteller', feeling='Feeling', story='Story', ends='Openings and endings', pace='Pace', words='Words on screen', colour='Colour', joins='Joins', sound='Sound', framing='Framing', other='Other')
WHEN = ('travel', 'event', 'everyday', 'talking', 'explainer', 'product', 'story')
LEVELS = dict(rule='Always', habit='Usually', hint='Maybe')
NEVER, LEARNING, CANNOT, IDEAS, FROM, NOTES = 'Never', 'Still learning', 'Wanted, but not possible yet', 'Ideas you love', 'Learned from', 'Your own notes'
TASTE = ('traits', 'dropped', 'cards', 'cannot', 'ideas', 'notes')
TRAIT = {'id', 'area', 'text', 'kind', 'when', 'seen', 'said', 'part', 'set', 'from'}
LONG = 120      # an answer longer than this may get a short sentence above it


# One folder for each person

def folder(client=None):
    if not client: return store/'me'
    n = preferences.named(client)
    # Two names never share a folder, whatever Windows does with dots and spaces.
    return store/('client-'+re.sub(r'[^a-z0-9]+', '-', n).strip('-')+'-'+hashlib.sha256(n.encode()).hexdigest()[:6])


@contextlib.contextmanager
def alone(base):
    base.mkdir(parents=True, exist_ok=True)
    with (base/'lock').open('a+b') as f:
        try: msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as e: raise ValueError('This profile is in use. Try again in a moment') from e
        yield


def journal(base, kind, words, **more):
    """Everything they said, in their words. Lines are only ever added."""
    with (base/'journal.jsonl').open('a', encoding='utf8') as f: f.write(json.dumps(dict(time=now(), kind=kind, words=words, **more), ensure_ascii=False)+'\n')


def told(base):
    p = base/'journal.jsonl'
    return [json.loads(x) for x in p.read_text(encoding='utf8').splitlines() if x.strip()] if p.exists() else []


def start(base, words, client=None, automatic=False):
    if (base/'profile.json').exists(): raise ValueError('This profile exists already')
    if not words.strip(): raise ValueError("Quote the person's own words")
    intake.save(base/'profile.json', dict(version=0, client=client, automatic=automatic, started=dict(words=words.strip(), time=now()), next=1,
                                          references=[], traits=[], dropped=[], cards=[], cannot=[], ideas=dict(love=[], no=[], offered=[]), notes=[]))
    journal(base, 'started', words.strip(), automatic=automatic)


def load(base):
    """The profile, after taking in whatever they changed in voice.md themselves."""
    if not (base/'profile.json').exists(): raise ValueError('There is no profile yet. Make one with --start')
    p = read(base/'profile.json')
    if p['version'] and (base/'voice.md').exists():
        mine, was = [x.read_text(encoding='utf-8-sig').splitlines() for x in (base/'voice.md', base/f"versions/{p['version']}.md")]
        if mine != was:
            changed = take(p, mine, was)
            diff = '\n'.join(x for x in difflib.unified_diff(was, mine, lineterm='', n=0) if x[:1] in '+-' and x[:3] not in ('+++', '---'))
            commit(base, p, 'You edited voice.md')
            journal(base, 'edited voice.md', diff)
            print('Taken from their own edit of voice.md:', '; '.join(changed) or 'only the layout')
    return p


def commit(base, p, why):
    """Every change of taste is a new version, so any of them can be undone."""
    p.update(version=p['version']+1, changed=dict(why=why, time=now()))
    (base/'versions').mkdir(exist_ok=True)
    text = voice(p)
    intake.save(base/f"versions/{p['version']}.json", p)
    (base/f"versions/{p['version']}.md").write_text(text, encoding='utf8', newline='\n')
    intake.save(base/'profile.json', p)
    temp = base/'voice.tmp'
    temp.write_text(text, encoding='utf8', newline='\n')
    temp.replace(base/'voice.md')


def undo(base, p, to, words):
    if not words.strip(): raise ValueError("Quote the person's own words")
    to = p['version']-1 if to is None else to
    if not 1 <= to < p['version']: raise ValueError(f"Choose a version from 1 to {p['version']-1}" if p['version'] > 1 else 'There is no earlier version')
    p.update({k: v for k, v in read(base/f'versions/{to}.json').items() if k in TASTE})
    commit(base, p, f'Back to version {to}')
    journal(base, 'undone', words.strip(), to=to)


# voice.md, written and read back

def because(t, p):
    names = {r['id']: r['name'] for r in p['references']}
    return '; '.join([*(f"\"{q}\"" for q in t.get('said', [])), *(f"{names.get(s['ref'], s['ref'])} at {s['at']:g} s: {s['saw'].rstrip('.')}" for s in t.get('seen', [])), *(f"{'but ' if x.get('against') else ''}\"{x['words']}\" (your film {x['name']})" for x in t.get('films', []))])


def line(t, p):
    out = f"- **{LEVELS[t['level']] if t['kind'] == 'like' or t['level'] != 'rule' else 'Never'}:** {'avoid: ' if t['kind'] == 'avoid' and t['level'] != 'rule' else ''}{t['text']}{' *('+', '.join(t['when'])+')*' if t.get('when') else ''} <!--{t['id']}-->"
    why = because(t, p)
    return [out, *(['  From: '+why] if why else [])]


def voice(p):
    whose = f"{p['client']}'s voice" if p.get('client') else 'My voice'
    out = [f'# {whose}', '', f"Version {p['version']}, {p['changed']['time'][:10]}. {p['changed']['why']}.", '',
           'Change any line, delete it, or add one that starts with "- ". Your edit counts as your own words. Always is a rule, Usually is a habit that a request can set aside.', '']
    part = lambda name, rows: out.extend([f'## {name}', '', *rows, '']) if rows else None
    sure, rows = [t for t in p['traits'] if t['level'] != 'hint'], lambda ts: [x for t in ts for x in line(t, p)]
    for k, name in AREAS.items(): part(name, rows(t for t in sure if t['area'] == k and t['kind'] == 'like'))
    part(NEVER, rows(t for t in sure if t['kind'] == 'avoid'))
    part(LEARNING, rows(t for t in p['traits'] if t['level'] == 'hint'))
    part(CANNOT, [f"- {c['text']} *({c['why']})*" for c in p['cannot']])
    known = references.cards()
    part(IDEAS, [f"- {known.get(str(i), {}).get('idea', f'Film {i}')} <!--f{i}-->" for i in p['ideas']['love']])
    part(FROM, [f"- {r['name']}{', your own film' if r['own'] else ''}{': '+' / '.join(r['words']) if r['words'] else ''}" for r in p['references']]+[f"- {f['name']}, a film you finished on {f['time'][:10]}" for f in p.get('films', []) if f.get('heard')])
    out += [f'## {NOTES}', '', *(p['notes'] or ['Write anything here. It is kept as it is.'])]
    return '\n'.join(out).rstrip()+'\n'


def bullet(x):
    """Level, text, contexts and id of one line, however it was typed."""
    name = re.search(r'<!--\s*(\w+)\s*-->', x)
    x = re.sub(r'<!--.*?-->', '', x[1:]).strip()
    lead = re.match(r'\**(always|usually|maybe|never)\s*:?\**\s*:?\s*', x, re.I)
    level = lead[1].lower() if lead else None
    x = x[lead.end():] if lead else x
    avoid = re.match(r'avoid:\s*', x, re.I)
    x = x[avoid.end():] if avoid else x
    tail = re.search(r'\s*\*\(([^)]*)\)\*$', x)
    when = [w.strip().lower() for w in tail[1].split(',')] if tail else []
    if tail and set(when) <= set(WHEN): x = x[:tail.start()]
    else: when = []
    return dict(id=name and name[1], level={'always': 'rule', 'never': 'rule', 'usually': 'habit', 'maybe': 'hint'}.get(level), avoid=bool(avoid) or level == 'never', when=when, text=x.strip())


def new_id(p):
    p['next'] += 1
    return f"t{p['next']-1}"


def take(p, mine, was):
    """Bring their edit into the profile. A line is matched by its hidden number or, without one, by its text."""
    places, seen, love, cannot, notes, out = {v: k for k, v in AREAS.items()}, set(), [], [], [], []
    by_text = {flavour.plain(t['text']): t['id'] for t in p['traits']}
    have, section, old = {t['id']: t for t in p['traits']}, '', set(was)
    for x in mine:
        if x.startswith('## '): section = x[3:].strip()
        if section == NOTES:
            if not x.startswith('## '): notes.append(x)
            continue
        if not x.startswith(('- ', '* ')) or section == FROM:
            if x.strip() and x not in old: notes.append(x)      # nothing they wrote is thrown away
            continue
        if section == CANNOT:
            m = re.fullmatch(r'- (.*?)(?: \*\((.*)\)\*)?', x)
            cannot.append(dict(text=m[1], why=m[2] or 'you added this') if m else dict(text=x[2:], why='you added this'))
            continue
        b = bullet(x)
        if section == IDEAS:
            if b['id'] and b['id'][1:].isdigit(): love.append(int(b['id'][1:]))
            elif x not in old: notes.append(x)
            continue
        if not b['text']: continue
        k = b['id'] if b['id'] in have and b['id'] not in seen else by_text.get(flavour.plain(b['text']))
        level = b['level'] or ('rule' if section == NEVER else 'hint' if section == LEARNING else 'habit')
        avoid = b['avoid'] or section == NEVER
        if k in have and k not in seen:
            t = have[k]
            new = dict(text=b['text'], level=level, when=b['when'], kind='avoid' if avoid else 'like')
            if any(t.get(f) != v for f, v in new.items()):
                if t['text'] != b['text']:
                    for f in ('part', 'set'): t.pop(f, None)       # the old settings belonged to the old words
                out.append(f'{k} changed')
                t.update(new, by='you')
        else:
            k = new_id(p)
            t = dict(id=k, area=places.get(section, 'other'), text=b['text'], kind='avoid' if avoid else 'like', when=b['when'], level=level, by='you', seen=[], said=[])
            p['traits'].append(t)
            out.append(f'{k} added')
        seen.add(k)
    for t in [t for t in p['traits'] if t['id'] not in seen]:
        drop(p, t)
        out.append(f"{t['id']} removed")
    while notes and not notes[0].strip(): notes.pop(0)
    while notes and not notes[-1].strip(): notes.pop()
    p.update(cannot=cannot, notes=[x for x in notes if x != 'Write anything here. It is kept as it is.'])
    p['ideas']['love'] = love
    return out


def replies(base):
    """What they last wrote about each trait, by its number, with the mark they gave it."""
    rows = [re.match(r'(t\d+)\s*:\s*(always|usually|not me)\s+-\s+(.+)', x.strip(), re.I) for e in told(base) if e['kind'] == 'answered' for x in e['words'].splitlines()]
    return {m[1].lower(): (m[2].lower(), m[3]) for m in rows if m}


def shortens(t, old):
    """Their own long answer may get a short sentence, never a different one of their short ones."""
    return bool(old) and old.get('by') == 'you' and len(old['text']) > LONG and 0 < len(str(t.get('text', '')).strip()) <= LONG


def drop(p, t):
    """What they turned down is remembered, so it is never proposed again."""
    p['traits'].remove(t)
    p['dropped'].append(dict(text=t['text'], area=t['area'], kind=t['kind'], time=now()))


# References

def study(f, mark, pics):
    """Frames, cuts, light, colour, words and tempo of one file. The file itself is only read."""
    item = analyze.scan(f, 'reference', pics, None, {})
    long = float(item['format']['duration']) if item['kind'] == 'video' else 0
    seen = flavour.measured(f, pics/mark[:16], item)
    if any(b < .2 for b in seen.get('shotLengths', [])): seen['note'] += '. Cuts closer than 0.2 s are usually a flash or an effect, not shots'
    if any(s['codec_type'] == 'audio' for s in item['streams']): seen['sound'] = heard(f, long, pics/mark[:16])
    return dict(seconds=long, sheet='references/'+item['sheet'], samples=[[s['seconds'], s['image']] for s in item['samples']], measured=seen)


def add(base, p, files, words, own=False):
    """Study videos or pictures they like, or films of their own."""
    if not words.strip(): raise ValueError('Quote what they said about it, or their request to use it')
    files = [Path(f).resolve() for f in files]
    for f in files:
        if not f.is_file() or f.suffix.lower() not in intake.VIDEO | intake.STILLS: raise ValueError(f'{f.name} is not a video or picture that can be read')
    marks, have, pics = {f: intake.digest(f) for f in files}, {r['sha256']: r for r in p['references']}, base/'references'
    pics.mkdir(exist_ok=True)
    fresh = {m: f for f, m in marks.items() if m not in have}
    with ThreadPoolExecutor(2) as pool: made = dict(zip(fresh, pool.map(lambda x: study(x[1], x[0], pics), fresh.items())))
    out = []
    for mark in dict.fromkeys(marks.values()):
        if mark in have:
            r = have[mark]
            if words.strip() not in r['words']: r['words'].append(words.strip())
        else:
            f = fresh[mark]
            r = dict(id=f"r{len(p['references'])+1}", name=f.name, file=str(f), sha256=mark, own=own, words=[words.strip()], added=now(), **made[mark])
            p['references'].append(r)
        out.append(r)
    intake.save(base/'profile.json', p)     # nothing about taste changed yet, so this is no new version
    for r in out: journal(base, 'reference', words.strip(), ref=r['id'], name=r['name'], own=r['own'])
    return out


def heard(f, seconds, out):
    """Words and tempo. Nobody listens, so this says nothing about how it sounds."""
    said = {}
    if speech.TOOL.is_file() and speech.MODEL.is_file():
        w = speech.hear(f)
        # Given noise, the program makes words up by repeating itself.
        apart = len({x['text'] for x in w['words']})/max(1, len(w['words']))
        said = dict(speech='none that can be trusted') if not w['words'] or apart < .3 or any(len(x['text']) > 40 for x in w['words']) else dict(language=w['language'], sure=w['sure'], text=w['text'][:1500], note='Written by a program. A song may be among it')
    if seconds >= 20:
        m = songmap.run(f, out/'song.json')
        said['tempo'] = {k: m['beat'][k] for k in ('perMinute', 'confidence')}
    return said


def ideas(p, words=''):
    """Library ideas close to their references, without those they have already marked."""
    draft = p.get('_draft', {})
    if not words: words = ' '.join(w for c in [*p['cards'], *draft.get('cards', [])] if c.get('usable') for w in c['moods']+c['requests'])
    if not words: raise ValueError('Write the cards of their references in draft.json first, or name a few mood words')
    done = {*p['ideas']['love'], *p['ideas']['no']}
    return [c for c in references.search(words, top=30) if c['id'] not in done and c['fits'] != 'no'][:12]


# What Claude proposes

def problems(d, p, base):
    bad = [f'draft.json: unknown {k}' for k in sorted(set(d)-{'cards', 'traits', 'cannot', 'ideas'})]
    refs, have = {r['id']: r for r in p['references']}, {t['id']: t for t in p['traits']}
    spoken = [flavour.plain(x['words']) for x in told(base) if x['kind'] not in ('started', 'undone')]
    bad += [x for c in d.get('cards', []) for x in references.problems(c, refs)]
    carded = {c['id'] for c in [*p['cards'], *d.get('cards', [])]}
    bad += [f"{r['name']} ({k}) has no card yet" for k, r in refs.items() if k not in carded]
    wrote = replies(base)
    no, texts = {flavour.plain(x['text']) for x in p['dropped']}, []
    for i, t in enumerate(d.get('traits', []), 1):
        n = f'trait {i}'
        bad += [f'{n}: does not understand {k}' for k in sorted(set(t)-TRAIT)]
        old = have.get(t.get('id'))
        if t.get('id') and not old: bad.append(f"{n}: there is no {t['id']}")
        if old and old.get('answered', old['level'] != 'hint') and set(t)-{'id', 'seen', 'said'}-({'text', 'area'} if shortens(t, old) else set()): bad.append(f"{n}: they answered {t['id']}, so only evidence can be added")
        if not old:
            if t.get('area') not in AREAS: bad.append(f"{n}: area must be one of {', '.join(AREAS)}")
            if not str(t.get('text', '')).strip(): bad.append(f'{n}: say it in one sentence')
        if t.get('kind', 'like') not in ('like', 'avoid'): bad.append(f'{n}: kind is like or avoid')
        if not set(t.get('when', [])) <= set(WHEN): bad.append(f"{n}: when takes {', '.join(WHEN)}")
        if '\n' in str(t.get('text', '')): bad.append(f'{n}: one line only')
        words = flavour.plain(t.get('text', ''))
        if words and words in no: bad.append(f'{n}: they already said this is not them')
        if words and words in texts: bad.append(f'{n}: said twice')
        texts.append(words)
        if not t.get('seen') and not t.get('said') and not shortens(t, old): bad.append(f'{n}: needs something seen or something they said')
        for s in t.get('seen', []):
            r = refs.get(s.get('ref'))
            if not r: bad.append(f"{n}: no reference called {s.get('ref')}")
            elif not isinstance(s.get('at'), (int, float)) or not 0 <= s['at'] <= r['seconds']: bad.append(f"{n}: {s['ref']} runs from 0 to {r['seconds']:.1f} s")
            if not str(s.get('saw', '')).strip(): bad.append(f'{n}: say what was seen')
        bad += [f'{n}: they never said "{q}"' for q in t.get('said', []) if not flavour.plain(q) or not any(f' {flavour.plain(q)} ' in f' {x} ' for x in spoken)]
        if t.get('from') and (old or t['from'] not in wrote or not t.get('said')): bad.append(f'{n}: from needs a new trait, a number they answered in words, and a quote from that answer')
        elif t.get('from'): bad += [f'{n}: "{q}" is not in their answer to {t["from"]}' for q in t['said'] if f' {flavour.plain(q)} ' not in f' {flavour.plain(wrote[t["from"]][1])} ']
        if old and 'area' in t and t['area'] not in AREAS: bad.append(f"{n}: area must be one of {', '.join(AREAS)}")
        if bool(t.get('part')) != bool(t.get('set')): bad.append(f'{n}: part and set belong together')
        elif t.get('part'): bad += [f'{n}: {x}' for x in ([] if t['part'] in ('colour', 'pace', 'words', 'joins') else ['part must be colour, pace, words or joins']) or flavour.settings(t['part'], t['set'])]
    bad += [f'cannot {i}: needs text and why' for i, c in enumerate(d.get('cannot', []), 1) if not all(str(c.get(k, '')).strip() for k in ('text', 'why'))]
    known, films = references.cards(), [x.get('film') for x in d.get('ideas', [])]
    if len(films) > 6 or len(set(films)) != len(films): bad.append('Offer up to six different ideas')
    bad += [f'idea {x}: no usable card with this number' for x in films if not known.get(str(x), {}).get('usable')]
    bad += [f"idea {x.get('film')}: say why it may suit them" for x in d.get('ideas', []) if not str(x.get('why', '')).strip()]
    return bad


def draft(base, p):
    d, wrote = read(base/'draft.json'), replies(base)
    bad = problems(d, p, base)
    if bad: raise ValueError('\n'.join(bad))
    given = {t['id'] for t in d.get('traits', []) if t.get('id')}
    p['traits'] = [t for t in p['traits'] if t.get('answered') or t.get('by') == 'you' or t.get('films') or t['id'] in given]
    have = {t['id']: t for t in p['traits']}
    for t in d.get('traits', []):
        if t.get('id'):
            old = have[t['id']]
            if shortens(t, old): old['said'] = [old['text']]+[x for x in old.get('said', []) if x != old['text']]
            for k in ('seen', 'said'): old[k] = old.get(k, [])+[x for x in t.get(k, []) if x not in old.get(k, [])]
            old.update({k: v for k, v in t.items() if k not in ('id', 'seen', 'said')})
        else: p['traits'].append(dict(dict(kind='like', when=[], seen=[], said=[]), **t, id=new_id(p), by='Claude', **(dict(level='rule' if wrote[t['from']][0] == 'always' else 'habit', answered=now()) if t.get('from') else dict(level='hint'))))
    fresh = {c['id'] for c in d.get('cards', [])}
    p['cards'] = [c for c in p['cards'] if c['id'] not in fresh]+d.get('cards', [])
    if 'cannot' in d: p['cannot'] = d['cannot']
    p['ideas']['offered'] = d.get('ideas', [])
    ask = d.get('ideas') or any(t['level'] == 'hint' and not t.get('answered') for t in p['traits'])
    commit(base, p, 'A new draft for you to answer' if ask else 'Your answers, written as clear traits')
    out = base/(f"review-{p['version']}.html" if ask else 'voice.md')
    if ask: out.write_text(page(base, p), encoding='utf8')
    (base/'draft.json').replace(base/f"versions/{p['version']}-draft.json")
    return out


# The page they answer

SCRIPT = """
const say=document.getElementById('say'),out=document.getElementById('out'),val=id=>document.getElementById(id).value.trim();
const one=s=>s.trim().replace(/\\s*\\n\\s*/g,' ');
document.getElementById('copy').onclick=async()=>{const r=[];
for(const a of document.querySelectorAll('[data-id]')){const c=a.querySelector('input:checked'),t=a.querySelector('textarea'),n=t?one(t.value):'';if(c||n)r.push(a.dataset.id+': '+(c?c.value:'usually')+(n?' - '+n:''))}
for(const [k,w] of [['more','add always'],['never','add never']])for(const l of val(k).split('\\n'))if(l.trim())r.push(w+': '+l.trim());
if(!r.length){say.textContent='Nothing is marked yet.';return}
out.value='My answers on the profile\\n'+r.join('\\n');out.hidden=false;out.style.minHeight='160px';out.focus();out.select();let ok=false;try{await navigator.clipboard.writeText(out.value);ok=true}catch(e){}
say.textContent=ok?'Copied. Paste it into the chat.':'Select the text below, copy it and paste it into the chat.'};
"""
LOOK = """<style>.trait{grid-template-columns:minmax(0,300px) minmax(0,1fr)}.trait.plain{grid-template-columns:1fr}.shots{display:grid;grid-template-columns:repeat(auto-fill,minmax(90px,1fr));gap:6px;align-self:start}.shots img{width:100%;display:block}
.pick{display:flex;flex-wrap:wrap;gap:6px 20px;border:0;margin:0;padding:10px 0}.pick label{display:flex;gap:8px;align-items:center;font-size:15px;color:var(--ink);padding:6px 0;cursor:pointer}.pick input{width:18px;height:18px;accent-color:var(--mark)}
h2.head{margin-top:44px;font-size:26px}article h3{margin:0;font-size:20px;line-height:1.3;font-weight:400}article textarea{min-height:44px}.why{margin:8px 0 0;color:var(--soft);max-width:68ch}@media(max-width:760px){.trait{grid-template-columns:1fr}}</style>"""


def page(base, p):
    e = lambda x: html.escape(str(x))
    refs, known, body = {r['id']: r for r in p['references']}, references.cards(), []

    def shot(s):
        r = refs[s['ref']]
        near = min(r['samples'], key=lambda x: abs(x[0]-s['at']))
        from PIL import Image
        im = Image.open(base/'references'/r['sha256'][:16]/near[1])
        im.thumbnail((240, 420))
        return f"<figure><img alt='{e(s['saw'])}' src='{storyboard.embed(im)}'><figcaption>{e(r['name'])}, {near[0]:.1f} s</figcaption></figure>"

    spoken = [x for x in told(base) if x['kind'] == 'said']

    def about(q):
        """What a short quote was about, so it still means something on its own."""
        x = next((x for x in spoken if flavour.plain(q) in flavour.plain(x['words'])), None)
        return f" (about {e(x['about'])})" if x else ''

    def choice(name, options):
        return "<fieldset class='pick'>"+''.join(f"<label><input type='radio' name='{name}' value='{v}'>{label}</label>" for v, label in options)+'</fieldset>'

    open_ = [t for t in p['traits'] if t['level'] == 'hint' and not t.get('answered')]
    for k, name in AREAS.items():
        mine = [t for t in open_ if t['area'] == k]
        if mine: body.append(f"<h2 class='head'>{e(name)}</h2>")
        for t in mine:
            pics = ''.join(shot(s) for s in t['seen'][:3])
            only = f"<p class='sans soft'>Only for: {e(', '.join(t['when']))}</p>" if t['when'] else ''
            why = [f"You said: “{e(q)}”{about(q)}" for q in t['said']]+[f"You said about {e(x['name'])}: “{e(x['words'])}”" for x in t.get('films', [])]+[f"Seen in {e(refs[s['ref']]['name'])} at {s['at']:g} s: {e(s['saw'])}" for s in t['seen']]
            body.append(f"<article class='trait{'' if pics else ' plain'}' data-id='{t['id']}'>{f'<div class=shots>{pics}</div>' if pics else ''}<div><h3>{'Avoid: ' if t['kind'] == 'avoid' else ''}{e(t['text'])}</h3>{only}<p class='why'>{'<br>'.join(why)}</p>"
                        +choice(t['id'], [('always', 'Never do this' if t['kind'] == 'avoid' else 'Always me'), ('usually', 'Usually avoid' if t['kind'] == 'avoid' else 'Usually me'), ('not me', 'Not me')])+f"<label>Say it better, in your own words<textarea></textarea></label></div></article>")
    marks = []
    for x in p['ideas']['offered']:
        c = known[str(x['film'])]
        steps, pick = e(' \u2192 '.join(c['shape'])), choice(f"f{x['film']}", [('love', 'I want films like this'), ('no', 'Not for me')])
        marks.append(f"<article class='trait plain' data-id='idea {x['film']}'><div><h3>{e(c['idea'])}</h3><p class='why'>{steps}<br>Look: {e(c['look'])}<br>Why it may suit you: {e(x['why'])}</p>{pick}</div></article>")
    if marks: body.append("<h2 class='head'>Would you make a film like this?</h2><p class='lead soft'>Ideas from the library, close to what you showed.</p>"+''.join(marks))
    wishes = ''.join(f"<li>{e(c['text'])}: {e(c['why'])}</li>" for c in p['cannot'])
    cannot = f"<h2 class='head'>{CANNOT}</h2><ul>{wishes}</ul>" if wishes else ''
    return directions.shell('Is this you?', f"""{LOOK}<h1>Is this you?</h1><p class="lead">These are guesses about how you make films, each with what it rests on. Mark what is right. Anything you skip stays a guess and is not used as your taste.</p>
{''.join(body)}{cannot}<section class="end"><h2>What is missing?</h2><label>What you always want, one per line<textarea id="more"></textarea></label><label>What you never want, one per line<textarea id="never"></textarea></label>
<div class="row"><button class="main" id="copy">Copy my answers</button></div><p id="say" class="sans" role="status"></p><textarea id="out" hidden aria-label="Text to paste into the chat"></textarea></section>""", SCRIPT)


def answer(base, p, text):
    """Their answers, one per line. Nothing is stored unless every line is understood."""
    have, rows = {t['id']: t for t in p['traits']}, []
    offered = {x['film'] for x in p['ideas']['offered']} | set(p['ideas']['love']) | set(p['ideas']['no'])
    for x in text.splitlines():
        x = x.strip()
        if not x or x.lower().startswith('my answers on the profile'): continue
        m = re.fullmatch(r'(t\d+|idea \d+|add(?: always| never)?)\s*:\s*(.+)', x, re.I)
        if not m: raise ValueError(f'Not understood: {x}')
        who, what = m[1].lower(), m[2].strip()
        if who.startswith('add'): rows.append((who, what, ''))
        elif who.startswith('idea'):
            if int(who[5:]) not in offered or what.lower() not in ('love', 'no'): raise ValueError(f'Not understood: {x}')
            rows.append(('idea', int(who[5:]), what.lower()))
        else:
            a = re.fullmatch(r'(always|usually|not me)(?:\s+-\s+(.+))?', what, re.I)
            if who not in have or not a: raise ValueError(f'Not understood: {x}. Each trait takes always, usually or not me, and may add " - " with their own words')
            rows.append((who, a[1].lower(), a[2]))
    named = [r[:1] if r[0] != 'idea' else r[:2] for r in rows if not r[0].startswith('add')]
    if not rows: raise ValueError('There is no answer in it')
    if len(set(named)) != len(named): raise ValueError('Something is answered twice. Ask which one they mean')
    done = []
    for who, a, b in rows:
        if who == 'idea':
            for k in ('love', 'no'): p['ideas'][k] = [i for i in p['ideas'][k] if i != a]
            p['ideas'][b].append(a)
        elif who.startswith('add'):
            k = new_id(p)
            p['traits'].append(dict(id=k, area='other', text=a, kind='avoid' if 'never' in who else 'like', when=[], seen=[], said=[a], level='habit' if who == 'add' else 'rule', by='you', answered=now()))
            done.append(k+' added')
        elif a == 'not me':
            drop(p, have[who])
            done.append(who+' removed')
        else:
            t = have[who]
            t.update(level='rule' if a == 'always' else 'habit', answered=now())
            if b:
                t.update(text=b, by='you')
                for f in ('part', 'set'): t.pop(f, None)
            done.append(f"{who} {LEVELS[t['level']].lower()}")
    p['ideas']['offered'] = [x for x in p['ideas']['offered'] if x['film'] not in p['ideas']['love']+p['ideas']['no']]
    commit(base, p, 'You answered the draft')
    journal(base, 'answered', text.strip())
    return done


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('--start', action='store_true')
    a.add_argument('--automatic', action='store_true')
    a.add_argument('--add-reference', nargs='+', type=Path)
    a.add_argument('--own', action='store_true')
    a.add_argument('--said')
    a.add_argument('--about', default='')
    a.add_argument('--ideas', nargs='*')
    a.add_argument('--draft', action='store_true')
    a.add_argument('--answer', type=Path)
    a.add_argument('--undo', nargs='?', type=int, const=0)
    a.add_argument('--show', action='store_true')
    a.add_argument('--client')
    a.add_argument('--words', default='')
    a = a.parse_args()
    if sum((a.start, bool(a.add_reference), a.said is not None, a.ideas is not None, a.draft, bool(a.answer), a.undo is not None, a.show)) != 1: raise ValueError('Choose one action. See --help')
    base = folder(a.client)
    if not a.start and not (base/'profile.json').exists(): raise ValueError('There is no profile yet. Make one with --start')
    with alone(base):
        if a.start:
            start(base, a.words, a.client, a.automatic)
            return print('Started', base)
        p = load(base)
        if a.add_reference:
            for r in add(base, p, a.add_reference, a.words, a.own): print(r['id'], r['name'], '| look at', base/r['sheet'], '|', json.dumps(r['measured'], ensure_ascii=False))
        elif a.said is not None:
            if not a.said.strip() or not a.about.strip(): raise ValueError('Give their exact words, and what they were about in --about')
            journal(base, 'said', a.said.strip(), about=a.about.strip())
            print('Written down')
        elif a.ideas is not None:
            if (base/'draft.json').exists(): p = dict(p, _draft=read(base/'draft.json'))
            for c in ideas(p, ' '.join(a.ideas)): print(c['id'], '|', c['idea'], '|', ', '.join(c['moods']), '|', c['fits'])
        elif a.draft: print('Send them', draft(base, p))
        elif a.answer: print(f"Version {p['version']+1}:", ', '.join(answer(base, p, a.answer.read_text(encoding='utf-8-sig'))) or 'only the ideas')
        elif a.undo is not None:
            undo(base, p, a.undo or None, a.words)
            print('Now at version', p['version'])
        else:
            n = lambda k: sum(t['level'] == k for t in p['traits'])
            print(base/'voice.md' if p['version'] else base, f"\nVersion {p['version']}: {n('rule')} rules, {n('habit')} habits, {n('hint')} guesses, {len(p['references'])} references. Updates after a film: {'automatic' if p['automatic'] else 'ask first'}")


if __name__ == '__main__':
    os.chdir(root)
    sys.stdout.reconfigure(encoding='utf8')
    try: main()
    except (ValueError, OSError) as e: sys.exit(str(e))
