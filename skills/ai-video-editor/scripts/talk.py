"""Cut a person talking to camera: find the takes, propose a cut list, and turn the agreed list into plan.json.

  python scripts/talk.py "<job>"          write understanding/talk.json, the proposed cut list
  python scripts/talk.py "<job>" --plan   check the list again and write plan.json for the storyboard
  python scripts/talk.py "<job>" --check  write down the finished preview and compare it with the list

The words come from speech.json and the pauses from the sound itself, because the times of words drift by a few tenths
of a second. A cut may only fall in quiet. Nothing here has listened: it cannot judge which take was said better.
"""
import argparse, json, re, subprocess, sys, unicodedata
from difflib import SequenceMatcher
from pathlib import Path
import numpy as np
import cutouts
import depth
import intake
import overlays
import speech
import story
import taste
import voice
from runtime_paths import ff

FPS, HOP, W = 30, .01, 1080
BREAK = .15        # quiet this long separates two pieces of speech, so a cut can fit
PAUSE = .45        # a longer pause is shortened. Cutting a shorter one saves too little to be worth a jump in the picture
LEAD, TAIL = .08, .12
FILLERS = {'um', 'umm', 'uh', 'uhh', 'uhm', 'er', 'erm', 'err', 'hm', 'hmm', 'mm', 'mmm', 'अम', 'उम', 'अं'}
MEANING = {'no', 'not', 'never', 'none', 'without', 'नहीं', 'मत', 'ना', 'बिना'}
NUMBERS = set('zero one two three four five six seven eight nine ten eleven twelve twenty thirty forty fifty sixty seventy eighty ninety hundred thousand lakh crore million billion half double twice एक दो तीन चार पांच पाँच छह सात आठ नौ दस सौ हजार हज़ार लाख करोड़'.split())
EDIT = {'id', 'file', 'start', 'end', 'text', 'sure', 'keep', 'why', 'said', 'holdBefore', 'holdAfter', 'closer', 'focus', 'focusY', 'title', 'job', 'ask', 'show', 'plain'}
EXTRA = ('overlays', 'sounds', 'music', 'grade', 'questions', 'turn', 'stakes', 'quiet', 'techniques')
STYLE = dict(fontSize=84, y=1490, color='#ffffff', accent='#ffd84a', outline=8, words=3)
# Large calligraphy above the head, tucked behind the hair. y is the lower edge of the last line. Each line is as large as fits.
BEHIND = dict(fontSize=230, y=622, color='#2b1d14', accent='#9c2417', words=3, font='script', width=960)
IN, OUT = 6, 5     # frames of a swish
MARKS = r'[*/_~<@]|(?<!\S)[+](?!\S)'     # signs in show that are not words
WEAK = set('a an the to of in on at and or but for with my your his her its our their this is was it i you we'.split())


def natural(name):
    """take-2 comes before take-10."""
    return [int(x) if x.isdigit() else x for x in re.split(r'(\d+)', name.lower())]


def tokens(text):
    """Bare words for comparing. Keeps the vowel signs of Hindi."""
    clean = ''.join(' ' if c in '-–—/' else c for c in text.lower().replace('’', "'"))
    return [t for t in (''.join(c for c in w if unicodedata.category(c)[0] in 'LNM' or c == "'").strip("'") for w in clean.split()) if t]


def loudness(path):
    """Level every hundredth of a second, in dB."""
    raw = subprocess.run([str(ff), '-v', 'error', '-i', str(path), '-vn', '-ac', '1', '-ar', '16000', '-f', 's16le', '-'], capture_output=True, check=True).stdout
    x = np.frombuffer(raw, np.int16).astype(np.float32)/32768
    n = int(16000*HOP)
    x = x[:len(x)//n*n].reshape(-1, n)
    return 10*np.log10((x**2).mean(1)+1e-7) if len(x) else np.zeros(0)


def runs(mask):
    edge = np.flatnonzero(np.diff(np.r_[0, mask.astype(int), 0]))
    return list(zip(edge[::2], edge[1::2]))


def islands(level):
    """Stretches of sound in seconds, split at every quiet place of BREAK or more. None when no quiet stands out."""
    if len(level) < 50: return None
    low, high = np.percentile(level, 5), np.percentile(level, 95)
    if high-low < 15: return None
    loud = level > low+max(6, .25*(high-low))
    for a, b in runs(~loud):
        if b-a < BREAK/HOP and a and b < len(level): loud[a:b] = True
    return [(round(float(a)*HOP, 2), round(float(b)*HOP, 2)) for a, b in runs(loud) if b-a >= 4]


def units(name, clip, found):
    """The sounds of one clip with the words said in each. A sound without words is a breath, an um or a knock."""
    out = [dict(file=name, start=a, end=b, words=[]) for a, b in found]
    if not out: return out
    # Word times drift late, and the last word before a pause is stretched across it. So a word that seems to start in the
    # quiet belongs to the sound before it, unless the next sound is only a moment away.
    # exact, when there, is measured inside the word and needs no such allowance.
    for w in clip['words']:
        at = w['onset']+.05 if 'onset' in w else w['exact'] if 'exact' in w else w['start']+.1
        out[max(0, int(np.searchsorted([u['start'] for u in out], at, 'right'))-1)]['words'].append(w)
    for u in out:
        u['text'] = ' '.join(w['text'] for w in u['words'])
        u['tokens'] = tokens(u['text'])
        u['sure'] = round(min((w['sure'] for w in u['words']), default=0), 2)
        u['keep'], u['why'] = True, ''
    return out


def alike(a, b):
    """How far the words a are the beginning of the words b: yes, maybe or no."""
    b = b[:len(a)]
    if len(a) < 2 or len(b) < len(a): return 'no'
    if a[:-1] == b[:-1] and len(a) > 2 and len(a[-1]) > 1 and b[-1].startswith(a[-1]): return 'yes'   # broken off inside a word
    differ = set(a) ^ set(b)
    ratio = SequenceMatcher(None, a, b, False).ratio()
    if any(t in MEANING | NUMBERS or t.endswith("n't") or any(c.isdigit() for c in t) for t in differ): return 'maybe' if ratio >= .6 else 'no'
    if a == b or len(a) > 4 and ratio >= .8: return 'yes'
    return 'maybe' if len(a) > 3 and ratio >= .6 else 'no'


def drop(us, why):
    for u in us: u['keep'], u['why'] = False, why


def choose(us):
    """Mark what to leave out. Returns questions about likely repeats that a program must not decide."""
    for u in us:
        if not u['tokens']: drop([u], 'a sound without words: a breath, an um or a knock')
        elif all(t in FILLERS for t in u['tokens']): drop([u], 'only a filler')
    far = lambda p, q: p['file'] != q['file'] or q['start']-p['end'] >= .5
    ask, again = {}, True
    while again:
        again, live = False, [u for u in us if u['keep']]
        for j in range(1, len(live)):
            after = [t for u in live[j:] for t in u['tokens']]
            before = []
            for i in range(j-1, -1, -1):
                before = live[i]['tokens']+before
                if len(before) > 80: break
                same = alike(before, after)
                if same == 'yes':
                    drop(live[i:j], f"said again at {live[j]['start']:.2f} s of {live[j]['file']}, the later take is kept")
                    again = True
                    break
                if same == 'maybe': ask[id(live[i]), id(live[j])] = (live[i], live[j])
            if again: break
            # A take that stops partway while an earlier one is whole.
            if not far(live[j-1], live[j]): continue
            k = j+1
            while k < len(live) and not far(live[k-1], live[k]): k += 1
            part = [t for u in live[j:k] for t in u['tokens']]
            for i in range(j):
                whole = [t for u in live[i:j] for t in u['tokens']]
                if len(part) > 2 and len(whole) > len(part)+1 and whole[:len(part)] == part:
                    drop(live[j:k], f"stops partway, the whole line at {live[i]['start']:.2f} s of {live[i]['file']} is kept")
                    again = True
                    break
            if again: break
    return [(a, b) for a, b in ask.values() if a['keep'] and b['keep']]


def propose(folder, media):
    heard = json.loads((folder/'speech.json').read_text(encoding='utf8')) if (folder/'speech.json').exists() else None
    if not heard or not any(c['words'] for c in heard['clips'].values()):
        raise ValueError('No speech was found. The speech model may be missing, or nobody talks in these clips. Use the normal route')
    us, notes, asks = [], [], []
    for name in sorted(heard['clips'], key=natural):
        clip = heard['clips'][name]
        if not clip['words']:
            notes.append(f'{name}: no words, not used here')
            continue
        found = islands(loudness(media/name))
        if found is None:
            notes.append(f'{name}: no quiet between the words, because of music or steady noise. Cuts cannot be placed safely, so it is not used here')
            continue
        us += units(name, clip, found)
    if not any(u['words'] for u in us): raise ValueError('. '.join(notes) or 'No words to cut')
    for a, b in choose(us):
        asks.append(f"\"{a['text']}\" ({a['file']}, {a['start']:.2f} s) and \"{b['text']}\" ({b['file']}, {b['start']:.2f} s) may be two takes of one line. Both are kept")
    lines = []
    for u in us:
        l = lines[-1] if lines else None
        joined = l and l['file'] == u['file'] and u['start']-l['end'] <= PAUSE
        if joined and l['keep'] and u['keep'] and not re.search(r'[.?!।]$', l['text']):
            l.update(end=u['end'], text=l['text']+' '+u['text'], sure=min(l['sure'], u['sure']))
        else: lines.append({k: u[k] for k in ('file', 'start', 'end', 'text', 'sure', 'keep', 'why')})
        inside = [w['text'] for w in u['words'] if u['keep'] and tokens(w['text']) and tokens(w['text'])[0] in FILLERS]
        if inside: notes.append(f"{u['file']}, {u['start']:.2f} to {u['end']:.2f} s: {', '.join(inside)} runs into the next word, so it stays")
    for i, l in enumerate(lines, 1): l['id'] = f'l{i}'
    # The creator's first choice for somebody talking to the camera. It needs the person model, and without it the words stay in front.
    first = dict(place='depth') if cutouts.MODEL.is_file() else {}
    return dict(version=1, title='', oneLine='', note='A proposal. Words were written by a program and nobody has listened.', captions=first, lines=lines, maybe=asks, notes=notes)


def pieces(data, sounds, seconds):
    """Kept lines as shots on whole frames. Lines that follow on in the clip stay one shot."""
    out = []
    kept = [l for l in data['lines'] if l['keep']]
    for l in kept:
        name, found = f"line {l.get('id', '?')}", sounds[l['file']]
        a = next((x for x in found if abs(x[0]-l['start']) < .02), None)
        b = next((x for x in found if abs(x[1]-l['end']) < .02), None)
        if not a or not b or b[1] <= a[0]:
            raise ValueError(f"{name}: start and end must fall where a stretch of sound starts and ends. Near it: {', '.join(f'{x:.2f} to {y:.2f}' for x, y in found if y > l['start']-1 and x < l['end']+1)}")
        before = max((y for x, y in found if y <= a[0]), default=0)
        after = min((x for x, y in found if x >= b[1]), default=seconds[l['file']])
        hold = l.get('holdAfter', 0)
        early = l.get('holdBefore', 0)
        if not 0 <= hold <= 3 or not 0 <= early <= 3: raise ValueError(f'{name}: holdAfter and holdBefore must be 0 to 3 seconds')
        # Whole frames, never reaching into the sound next door.
        first = max(int(np.floor((a[0]-max(LEAD, early))*FPS)), int(np.ceil(before*FPS)), 0)
        last = min(int(np.ceil((b[1]+max(TAIL, hold))*FPS)), int(np.floor(after*FPS)), int(seconds[l['file']]*FPS))
        view = {k: l[k] for k in ('closer', 'focus', 'focusY') if k in l}
        p = out[-1] if out else None
        follows = p and p['file'] == l['file'] and before == p['sound'][1]
        if follows: first = max(first, p['last'])   # a held pause is not shown twice
        near = follows and view == p['view'] and (a[0]-p['sound'][1] <= PAUSE or first == p['last'])
        apart = near and bool(l.get('plain')) != bool(p['lines'][0].get('plain'))
        if apart: p['last'] = first       # a line left alone is a shot of its own, and the clip runs straight on
        if near and not apart:
            p.update(last=last, sound=(p['sound'][0], b[1]), lines=p['lines']+[l])
        else: out.append(dict(file=l['file'], first=first, last=last, sound=(a[0], b[1]), lines=[l], view=view))
    for p in out:
        if p['last']-p['first'] < 6: raise ValueError(f"line {p['lines'][0].get('id')}: too short to be a shot")
    for i, p in enumerate(out):
        for q in out[i+1:]:
            if p['file'] == q['file'] and p['sound'][0] < q['sound'][1] and q['sound'][0] < p['sound'][1]: raise ValueError(f"{p['file']}: the same words are used twice, at {q['sound'][0]:.2f} s")
    return out


def said(l): return (l.get('said') or l['text']).strip()


def concept(data, cuts):
    shots, cards = [], []
    for i, p in enumerate(cuts, 1):
        words = ' '.join(map(said, p['lines']))
        old = cuts[i-2] if i > 1 else None
        if not old: joins = ''
        elif old['file'] != p['file']: joins = 'Goes on in another clip'
        elif p['first'] == old['last']: joins = 'The clip runs straight on, only the view changes'
        elif p['first'] >= old['last']: joins = f"Skips {(p['first']-old['last'])/FPS:.2f} s of the clip. The same view on both sides, so the picture jumps" if p['view'] == old['view'] else f"Skips {(p['first']-old['last'])/FPS:.2f} s of the clip and changes the view"
        else: joins = 'Goes back to an earlier part of the clip'
        head, first = p['lines'][0], f'l{i}'
        unsure = [l for l in p['lines'] if l['sure'] < speech.SURE and not l.get('said')]
        ask = ' '.join([l['ask'] for l in p['lines'] if l.get('ask')]+(['The program is unsure of some words here. Is this what you say?'] if unsure else []))
        lead, tail = p['sound'][0]-p['first']/FPS, p['last']/FPS-p['sound'][1]
        # A fade is over before the first word and starts after the last one.
        fade = lambda room: 2 if room >= .067 else 1
        cards.append(dict(id=first, file=p['file'], what=f'Says: "{words}"', sound='speech'))
        shots.append(dict({'in': p['first']/FPS, 'out': p['last']/FPS}, moment=first, title=head.get('title') or ' '.join(words.split()[:6]), job=head.get('job') or 'Carries the talk forward in the speaker\'s own words',
                          ifRemoved='', joins=joins, cut='free', sound=1, fades=[fade(lead), fade(tail)], **({'ask': ask} if ask else {}), **p['view']))
    c = dict(id='talk', title=data['title'], oneLine=data['oneLine'], dials=dict({k: 5 for k in story.DIALS}, **data.get('dials', {})), shots=shots, **{k: data[k] for k in EXTRA if data.get(k)})
    return c, dict(moments=cards)


def phrases(l, most):
    """The caption phrases of a line: [(words, is it a key phrase)]. show sets them by hand, with | between and *stars* around a key phrase.
    These only count in the large style behind the head: / starts a new line, + starts one that arrives with the line before,
    _word_ is a plain bold font, ~word~ is small, and < marks a line that leaves when the last line of its phrase arrives."""
    if l.get('show'):
        out = [(re.sub(MARKS, ' ', p).split(), '*' in p) for p in l['show'].split('|') if p.strip()]
        if [t for w, _ in out for t in tokens(' '.join(w))] != tokens(said(l)): raise ValueError(f"line {l.get('id', '?')}: show must hold the same words as the line")
        return out
    out = []
    for w in said(l).split():
        full = not out or len(out[-1]) >= most or len(' '.join(out[-1]+[w])) > 18 or re.search(r'[.,?!;:।]$', out[-1][-1])
        if full and out and len(out[-1]) > 1 and tokens(out[-1][-1]) and tokens(out[-1][-1])[0] in WEAK and not re.search(r'[.,?!;:।]$', out[-1][-1]): out.append([out[-1].pop(), w])
        elif full: out.append([w])
        else: out[-1].append(w)
    return [(w, False) for w in out]


def onsets(l, us):
    """When each word of a line starts, in clip seconds. exact lies near the end of a word, so a word starts where the one before had it.
    onset, when there, is the beginning itself. The first word starts with the sound."""
    inside = [u for u in us if u['start'] > l['start']-.02 and u['end'] < l['end']+.02]
    at = []
    for u in inside:
        for i, w in enumerate(u['words']):
            before = u['start'] if not i else w['onset'] if 'onset' in w else u['words'][i-1].get('exact', w['start'])
            at.append(max(at[-1]+.04 if at else 0, u['start'], min(before, u['end'])))
    words = said(l).split()
    if len(words) == len(at): return at
    # The confirmed wording has another number of words: spread it over the sound by the length of the words.
    size = np.cumsum([0]+[len(w)+1 for w in words])/sum(len(w)+1 for w in words)
    return [float(l['start']+s*(l['end']-l['start'])) for s in size[:-1]]


def caption(style, cuts, board, clips, sounds):
    """Text layers: one short phrase at a time, from the moment it is said."""
    odd = set(style)-set(STYLE)
    if odd: raise ValueError(f"captions: does not understand {', '.join(sorted(odd))}")
    st, out = dict(STYLE, **style), []
    heard = {f: units(f, clips[f], sounds[f]) for f in {p['file'] for p in cuts}}
    for n, (p, b) in enumerate(zip(cuts, board), 1):
        rows = []
        for l in p['lines']:
            if l['sure'] < speech.SURE and not l.get('said'): raise ValueError(f"line {l.get('id', '?')}: the program is not sure what was said. Ask the creator and write the words in said")
            at, i = onsets(l, heard[l['file']]), 0
            for words, key in phrases(l, st['words']):
                rows.append((at[i], words, key))
                i += len(words)
        for i, (at, words, key) in enumerate(rows):
            quiet = min((e for s, e in sounds[p['file']] if e > at), default=at)+.35
            a = max(0, round(at*FPS)-p['first']-1)
            z = min(b['durationFrames'], round(min(quiet, rows[i+1][0] if i+1 < len(rows) else 1e9)*FPS)-p['first']-(i+1 < len(rows)))
            text = re.sub(r'[.,;:।]+$', '', ' '.join(words))
            if z-a < 3: raise ValueError(f'captions: "{text}" is on screen for less than a tenth of a second. Join it to the next phrase with show')
            font = 'hindi' if any('\u0900' <= c <= '\u097f' for c in text) else 'sans'
            wide = overlays.room(dict(text=text, font=font), st['fontSize'])[0]
            if wide > 800: raise ValueError(f'captions: "{text}" is {wide:.0f} wide and must stay within 800 to clear the buttons of the app. Split it with show')
            out.append(dict(id=f'caption-{n}-{i+1}', sceneId=b['id'], startFrame=b['startFrame']+a, durationFrames=z-a, text=text, font=font, fontSize=st['fontSize'], color=st['accent'] if key else st['color'], outline=st['outline'], align='center', x=90, y=st['y'], width=900))
    return out


def behind(style, cuts, board, clips, sounds):
    """Large lines behind the person's head. Each line swishes in when it is said, and the phrase swishes out together."""
    style = {k: v for k, v in style.items() if k != 'place'}
    odd = set(style)-set(BEHIND)
    if odd: raise ValueError(f"captions behind the head: does not understand {', '.join(sorted(odd))}")
    st, out = dict(BEHIND, **style), []
    heard = {f: units(f, clips[f], sounds[f]) for f in {p['file'] for p in cuts}}
    for n, (p, b) in enumerate(zip(cuts, board), 1):
        groups = []
        for l in p['lines']:
            if l['sure'] < speech.SURE and not l.get('said'): raise ValueError(f"line {l.get('id', '?')}: the program is not sure what was said. Ask the creator and write the words in said")
            at, i = onsets(l, heard[l['file']]), 0
            parts = [x for x in l['show'].split('|') if x.strip()] if l.get('show') else [' '.join(w) for w, _ in phrases(l, st['words'])]
            phrases(l, st['words'])      # refuses other words than the ones said
            for part in parts:
                rows = []
                for sign, row in re.findall(r'(^|/|(?<!\S)[+](?!\S))((?:(?!/|(?<!\S)[+](?!\S)).)*)', part):
                    words = re.sub(MARKS, ' ', row).split()
                    if not words: raise ValueError(f"line {l.get('id', '?')}: a / or + needs words on both sides")
                    rows.append((rows[-1][0] if sign == '+' else at[i], re.sub(r'[.,;:।]+$', '', ' '.join(words)), row))
                    i += len(words)
                groups.append(rows)
        for g, rows in enumerate(groups):
            quiet = min((e for s, e in sounds[p['file']] if e > rows[-1][0]), default=rows[-1][0])+.5
            z = min(b['durationFrames'], round(min(quiet, groups[g+1][0][0] if g+1 < len(groups) else 1e9)*FPS)-p['first']-(g+1 < len(groups)))
            low, made = st['y'], []
            for r, (at, text, row) in reversed(list(enumerate(rows, 1))):
                font = 'hindi' if any('\u0900' <= c <= '\u097f' for c in text) else 'sans' if '_' in row else st['font']
                most, end = round(st['fontSize']*(.5 if '~' in row else 1)), z
                if '<' in row and r < len(rows): end = max(0, round(rows[-1][0]*FPS)-p['first']-2)
                size = min(most, int(st['fontSize']*.95*st['width']/overlays.room(dict(text=text, font=font), st['fontSize'])[0]))
                a = max(0, round(at*FPS)-p['first']-2)       # the swish lands as the word is said
                if end-a < IN+OUT+4: raise ValueError(f'captions: "{text}" has {(end-a)/FPS:.2f} s, too short to swish in, be read and swish out. Join it to its neighbour with show')
                top = round(low-1.1*size)
                if top < 130: raise ValueError(f'captions: "{text}" would touch the top of the picture. Use fewer lines or a smaller fontSize')
                made.append(dict(id=f'caption-{n}-{g+1}-{r}', sceneId=b['id'], startFrame=b['startFrame']+a, durationFrames=end-a, text=text, font=font, fontSize=size, color=st['accent'] if '*' in row else st['color'], shadow=False, behind=True,
                                 align='center', x=round((W-st['width'])/2), y=top, width=st['width'], entrance=dict(preset='swish', durationFrames=IN), exit=dict(preset='swish', durationFrames=OUT)))
                low -= round(.92*size)
            out += made[::-1]
    return out


def compare(folder, film):
    """Write down what the finished film says and compare it with the kept lines. Numbers may be spelt differently."""
    data = json.loads((folder/'talk.json').read_text(encoding='utf-8-sig'))
    want = [t for l in data['lines'] if l['keep'] for t in tokens(said(l))]
    got = tokens(speech.hear(film)['text'])
    return [(' '.join(want[a:b]), ' '.join(got[c:d])) for k, a, b, c, d in SequenceMatcher(None, want, got, False).get_opcodes() if k != 'equal']


def plan(folder, media, song_file='song.mp3'):
    data = json.loads((folder/'talk.json').read_text(encoding='utf-8-sig'))
    signals = json.loads((folder/'signals.json').read_text(encoding='utf-8-sig'))
    heard = json.loads((folder/'speech.json').read_text(encoding='utf8'))
    for k in ('title', 'oneLine'):
        if not str(data.get(k, '')).strip(): raise ValueError(f'talk.json: write a {k}')
    known = {c['file']: c for c in signals['clips']}
    for l in data['lines']:
        odd = set(l)-EDIT
        if odd: raise ValueError(f"line {l.get('id', '?')}: does not understand {', '.join(sorted(odd))}")
        if l['file'] not in known: raise ValueError(f"line {l.get('id', '?')}: unknown clip {l['file']}")
        if not l['keep'] and not str(l.get('why', '')).strip(): raise ValueError(f"line {l.get('id', '?')}: say why it is left out")
        if not 1 <= l.get('closer', 1) <= 1.5: raise ValueError(f"line {l.get('id', '?')}: closer must be 1 to 1.5")
    if not any(l['keep'] for l in data['lines']): raise ValueError('No line is kept')
    sounds = {f: islands(loudness(media/f)) for f in {l['file'] for l in data['lines']}}
    if None in sounds.values(): raise ValueError('A clip has no quiet between its words, so cuts cannot be placed')
    cuts = pieces(data, sounds, {f: c['seconds'] for f, c in known.items()})
    c, cards = concept(data, cuts)
    if c.get('questions') and (wrong := story.shape(c, story.frames(c))): raise ValueError('talk.json: '+'\n'.join(wrong))
    if c.get('techniques') is not None:
        import references
        if wrong := references.wrong(c['techniques'], len(c['shots'])): raise ValueError('talk.json: '+'\n'.join(wrong))
    made = story.plan(c, cards, signals, song_file, heard)
    d = made['decisions']
    if isinstance(data.get('captions'), dict) and data['captions'].get('place') == 'depth':
        starts = {f: units(f, heard['clips'][f], sounds[f]) for f in {p['file'] for p in cuts}}
        for l in (l for p in cuts for l in p['lines']):
            if l['sure'] < speech.SURE and not l.get('said'): raise ValueError(f"line {l.get('id', '?')}: the program is not sure what was said. Ask the creator and write the words in said")
            phrases(l, 3)      # refuses other words than the ones said
        text, noises, lines_ = depth.make(data['captions'], cuts, d['board'], media, sounds, d['selects'], lambda l: onsets(l, starts[l['file']]))
        d['type'] += text
        d['motion'] += [l for l in lines_ if l]
        d['mix'] += noises
    elif isinstance(data.get('captions'), dict): d['type'] += (behind if data['captions'].get('place') == 'behind' else caption)(data['captions'], cuts, d['board'], heard['clips'], sounds)
    if data.get('loudness'):
        made['voice'] = [voice.entry(f, [(p['first']/FPS, p['last']/FPS) for p in cuts if p['file'] == f], data['loudness']) for f in sorted({p['file'] for p in cuts})]
        louder = {e['file']: e['name'] for e in made['voice']}
        for l in d['mix']: l['file'] = louder.get(l['file'], l['file'])
    job = folder.parent
    own = taste.of(job)
    bad = taste.problems(data.get('taste'), own, taste.spoken(job), True, 'talk.json')
    if bad: raise ValueError('\n'.join(bad))
    if own: d['treatment'].append(taste.record(data['taste'], own))
    import flavour
    d['influence'] = flavour.influence(job)
    left = [f for f in flavour.mine(job) if f not in {x['reference'] for x in d['influence']}]
    if left: raise ValueError(f"Say what was taken from {', '.join(left)}, or why nothing was, in understanding/influence.json")
    before = sum(b-a for f in sounds.values() for a, b in [(f[0][0], f[-1][1])])
    made['decisions']['treatment'].append(dict(cutList=dict(
        dropped=[dict(file=l['file'], start=l['start'], end=l['end'], words=said(l), why=l['why']) for l in data['lines'] if not l['keep']],
        questions=data.get('maybe', []), before=round(before, 1))))
    return made


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf8')
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('job', type=Path)
    ap.add_argument('--plan', action='store_true', help='turn the edited talk.json into plan.json')
    ap.add_argument('--check', action='store_true', help='compare the words in the newest preview with the list, and measure it')
    ap.add_argument('--song-file', default='song.mp3', help='name of the song inside the job, when talk.json has music')
    ap.add_argument('--again', action='store_true', help='replace an existing talk.json with a new proposal')
    a = ap.parse_args()
    folder, media = a.job/'understanding', a.job/'assets'
    try:
        if a.check:
            film = a.job/json.loads((a.job/'state.json').read_text(encoding='utf8'))['preview']
            odd = compare(folder, film)
            for x, y in odd: print(f'Expected "{x}", heard "{y}"')
            raw = subprocess.run([str(ff), '-v', 'error', '-i', str(film), '-vn', '-ac', '2', '-ar', str(voice.HZ), '-f', 'f32le', '-'], capture_output=True, check=True).stdout
            x = np.frombuffer(raw, '<f4').reshape(-1, 2)
            print(f"{film.name}: {'every kept word is there' if not odd else f'{len(odd)} differences to look at'}. Loudness {voice.loudness(x):.1f} LUFS, highest sample {20*np.log10(max(1e-5, np.abs(x).max())):.1f} dB. Nobody has listened")
        elif a.plan:
            made = plan(folder, media, a.song_file)
            intake.save(a.job/'plan.json', made)
            l = made['decisions']['treatment'][-1]['cutList']
            print(f"{len(made['decisions']['board'])} shots, {l['before']} s of talking became {made['project']['durationFrames']/FPS:.1f} s. Wrote {a.job/'plan.json'}")
            import card
            if card.wanted(a.job):
                for x in card.problems(a.job, made): print('The film card:', x)
        else:
            out = folder/'talk.json'
            if out.exists() and not a.again: raise ValueError('talk.json already exists and may hold decisions. Edit it, or add --again to start over')
            data = propose(folder, media)
            if taste.of(a.job): data['taste'] = dict(kind=['talking'], uses={}, aside={})
            intake.save(out, data)
            for l in data['lines']: print(f"{'KEEP' if l['keep'] else 'drop'} {l['id']:>4} {l['file']} {l['start']:7.2f} to {l['end']:7.2f}  sure {l['sure']:.2f}  {l['text'] or '(no words)'}{'  <- '+l['why'] if l['why'] else ''}")
            for x in data['maybe']+data['notes']: print('Look at this:', x)
            print('Wrote', out)
    except (ValueError, FileNotFoundError) as e: sys.exit(str(e))
