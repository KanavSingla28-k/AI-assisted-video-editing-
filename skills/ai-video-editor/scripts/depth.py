"""Depth captions: one big word behind the speaker's head, small words in front that land as they are said, a sound for each move.

talk.py calls this for captions: {"place": "depth"}. The layout is measured, not guessed: the person is found in one frame of
each shot, the big word is placed so that the head covers its lower half, and the small words stand clear above it. Colours come
from the picture too: a dark or a light ink, whichever the wall needs, and an accent from the speaker's own clothes.
"""
import colorsys, re
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import moves, overlays, typefaces

FPS, W, H = 30, 1080, 1920
TOP, SIDE = 210, 80            # above this the app shows its own buttons
STYLE = dict(around=128, start='left', big=460, small=82, width=930, color=None, accent=None, bigColor=None, drift=.03, sounds=True, y=None, letters=None, font=None, apart='colour')     # letters: how each letter lands, one of moves.STYLES. font: one typeface for every word. apart: how the leaned-on word differs, colour or italic
GAP = 36                       # clear space between the small words and what is below them
OUT, STAY = 4, 2.6             # frames a phrase needs to leave, and seconds a big word stays at most


def parts(l, start):
    """What show asks for, as [(is it the big word, or 'around', [[(word, moment, set apart)] for each row])]. start holds the moment of each word."""
    name, i, out = f"line {l.get('id', '?')}", 0, []
    for part in [p.strip() for p in l['show'].split('|') if p.strip()]:
        if re.search(r'[~<]|(?<!\S)[+](?!\S)', part): raise ValueError(f'{name}: ~, + and < belong to the calligraphy style, not to depth')
        big = part.startswith('*') and part.endswith('*') and len(part) > 2
        if '*' in part.strip('*') or ('*' in part and not big): raise ValueError(f'{name}: the big word stands alone between |, as in "this gave me | *knowledge* | for life"')
        ring = part.startswith('@') and part.endswith('@') and len(part) > 2
        if '@' in part.strip('@') or ('@' in part and not ring): raise ValueError(f'{name}: words that travel around the head stand alone between |, as in "@Jai Hind@"')
        rows = []
        for row in part.split('/'):
            apart, words = False, []
            for w in re.sub(r'[*@]', '', row).split():
                apart |= w.startswith('_')
                bare = w.replace('_', '')
                if bare: words.append((bare, start[i], apart))
                i += bool(bare)
                if w.endswith('_') or re.search(r'_\W*$', w): apart = False
            if not words: raise ValueError(f'{name}: a / needs words on both sides')
            rows.append(words)
        n = sum(map(len, rows))
        if big and (len(rows) > 1 or n > 2): raise ValueError(f'{name}: the big word is one word, or two short ones')
        if ring and (len(rows) > 1 or n > 3 or script(part)): raise ValueError(f'{name}: up to three short words can travel around the head, in one row, and not in Hindi, whose letters join')
        if not big and n > 5: raise ValueError(f"{name}: \"{' '.join(w for r in rows for w, *_ in r)}\" holds {n} words. Keep at most five, better three")
        out.append(('around' if ring else big, rows))
    return out


def clean(word): return re.sub(r'[.,;:।]+$', '', word)


def script(text): return any('\u0900' <= c <= '\u097f' for c in text)


def font(name, size):
    import storyboard
    return ImageFont.truetype(storyboard.face(name), size, index=1 if name == 'hindi' else 0)


def lines(name, size):
    """Where a text box of the renderer has the feet and the tops of its capitals, measured from its upper edge."""
    f = font(name, size)
    up, down = f.getmetrics()
    foot = (1.1*size-up-down)/2+up
    box = f.getbbox('क' if name == 'hindi' else 'H', anchor='ls')
    return foot, foot+box[1]


def see(clip, layer, frame, project, run):
    """One frame of a shot as the film shows it, and where the person is in it."""
    import cutouts, storyboard
    rgb = storyboard.picture(dict(layer, file=clip.name), clip.parent, project, frame, W//2)
    return np.asarray(rgb), cutouts.alpha(run, np.asarray(rgb)) > .5


def head(mask):
    """The top of the head and its middle, in film pixels. Only the columns around the body count, so a raised hand does not."""
    k = W/mask.shape[1]
    if mask.mean() < .02: raise ValueError('no person was found in this shot, so no word can go behind them')
    middle = np.median(np.nonzero(mask)[1])
    near = np.abs(np.arange(mask.shape[1])-middle) < .2*mask.shape[1]
    rows = np.flatnonzero(mask[:, near].mean(1) > .12)
    top = int(rows[0])
    skull = np.nonzero(mask[top:top+int(120/k)]*near)[1]
    return top*k, float(np.median(skull))*k


def light(rgb):
    c = np.asarray(rgb, float)/255
    c = np.where(c <= .04045, c/12.92, ((c+.055)/1.055)**2.4)
    return float(c @ [.2126, .7152, .0722])


def contrast(a, b):
    a, b = sorted((light(a), light(b)))
    return (b+.05)/(a+.05)


def colours(rgb, mask):
    """An ink that reads on this wall and an accent from the clothes. Both are pushed until they are clear enough."""
    top, _ = head(mask)
    k = W/mask.shape[1]
    wall = rgb[int(TOP/k):max(int(TOP/k)+20, int(top/k)+20)][~mask[int(TOP/k):max(int(TOP/k)+20, int(top/k)+20)]]
    wall = np.median(wall, 0) if len(wall) else np.array([128., 128, 128])
    low = rgb[int(mask.shape[0]*.6):][mask[int(mask.shape[0]*.6):]]
    hsv = [colorsys.rgb_to_hsv(*(c/255)) for c in low[::max(1, len(low)//400)]] or [(0, 0, 0)]
    vivid = [h for h, s, v in hsv if s > .28 and v > .2]
    hue = float(np.angle(np.exp(2j*np.pi*np.array(vivid)).mean())/(2*np.pi))%1 if len(vivid) > len(hsv)*.2 else .11
    dark = light(wall) > .18        # a pale wall takes dark ink

    def shade(h, s, v, need):
        for _ in range(40):
            c = [round(255*x) for x in colorsys.hsv_to_rgb(h, s, v)]
            if contrast(c, wall) >= need: break
            v = max(0, v-.03) if dark else min(1, v+.03)
            if not dark and v == 1: s = max(0, s-.05)
        return '#'+''.join(f'{x:02x}' for x in c)
    return (shade((hue+.5)%1, .62, .26, 7), shade(hue, .95, .62, 3)) if dark else ('#f6f0e4', shade(hue, .55, .95, 4.5))


def ink(text, name, size, x, foot, shape):
    """The letters of a word as a mask of the film frame, foot being the line they stand on."""
    k = shape[1]/W
    im = Image.new('L', shape[::-1])
    ImageDraw.Draw(im).text((x*k, foot*k), text, fill=255, font=font(name, max(1, round(size*k))), anchor='ls')
    return np.asarray(im) > 128


def big(text, mask, st, above):
    """Size and place of the word behind the head: as large as fits, its feet hidden, never more hidden than can be read."""
    name = 'hindi' if script(text) else st['font'] or 'heavy'
    text = text if name == 'hindi' else text.upper()
    top, middle = head(mask)
    size = min(st['big'], int(st['big']*st['width']/font(name, st['big']).getlength(text)))
    while size >= 150:
        f = font(name, size)
        foot, cap = lines(name, size)
        tall, wide = foot-cap, f.getlength(text)
        x = min(max((middle+W/2)/2-wide/2, SIDE/2), W-SIDE/2-wide)
        # How much of the height the head covers. In a short word every letter counts: a P without its leg reads as a D.
        for part in ((.33, .27, .2) if len(text) < 8 else (.43, .35, .27, .2)):
            under = top+part*tall
            letters = ink(text, name, size, x, under, mask.shape)
            hidden = (letters & mask).sum()/max(1, letters.sum())
            if .04 <= hidden <= .3 and under-tall-GAP-above >= TOP: return dict(text=text, font=name, size=size, x=round(x), y=round(under-foot), wide=wide, top=under-tall, hidden=round(float(hidden), 2))
        size = int(size*.94)
    raise ValueError(f'"{text}" does not fit behind the head: there is not enough wall above it, or the head hides too much. Leave the shot wider, choose a longer word, or put the captions in one row')


def outline(masks, gap, wide=0):
    """The line around the head at this distance, as points of the film frame from the left shoulder over the top to the right one.
    It is laid around the head in all the given moments together and smoothed, so that hair and small movements do not bend it."""
    from scipy.ndimage import gaussian_filter1d
    mask = np.any(masks, 0)
    k = W/mask.shape[1]
    top, middle = head(mask)
    # The widest part of the head, looked for only in its upper part, where the shoulders have not begun.
    near = [np.flatnonzero(mask[y]) for y in range(int(top/k), int((top+330)/k))]
    left, right = min(r[0] for r in near if len(r))*k, max(r[-1] for r in near if len(r))*k
    middle, y0 = (left+right)/2, top+max(260, (right-left)*.55)
    turn = np.radians(np.arange(-90, 90.5, 1.5))
    reach = np.arange(0, 900, 2)
    far = []
    for a in turn:
        x, y = ((middle+reach*np.sin(a))/k).astype(int), ((y0-reach*np.cos(a))/k).astype(int)
        ok = (x >= 0) & (x < mask.shape[1]) & (y >= 0) & (y < mask.shape[0])
        hit = np.flatnonzero(mask[y[ok], x[ok]])
        far.append(reach[hit[-1]] if len(hit) else 0)
    far = gaussian_filter1d(np.maximum(np.array(far, float), gaussian_filter1d(np.array(far, float), 9, mode='nearest')), 7, mode='nearest')+gap
    arc = np.stack([middle+far*np.sin(turn), y0-far*np.cos(turn)], 1)
    down = np.arange(H+500, y0, -20)
    line = np.concatenate([np.stack([np.full(len(down), arc[0, 0]), down], 1), arc, np.stack([np.full(len(down), arc[-1, 0]), down[::-1]], 1)])
    # Everything the letters pass on their way down counts, because a shoulder slopes. Where there is none they leave through the bottom of the picture.
    # The mask of each moment counts alone: a shoulder that rises for an instant hides nothing in the other moments.
    def end(x, side):
        lows = []
        for m in masks:
            for c in np.linspace(x, x+side*wide, 8):
                hit = np.flatnonzero(m[int(y0/k):, int(min(max(c/k, 0), m.shape[1]-1))])
                lows.append(y0+hit[0]*k if len(hit) else H)
        return max(lows)
    ends = [end(arc[0, 0], -1), end(arc[-1, 0], 1)]
    return line, ends


class Track:
    """A line that can be walked by distance."""
    def __init__(self, line):
        self.p = line
        self.s = np.r_[0, np.cumsum(np.hypot(*np.diff(line, axis=0).T))]

    def at(self, d):
        x, y = (np.interp(d, self.s, self.p[:, i]) for i in (0, 1))
        (ax, ay), (bx, by) = ([np.interp(d+o, self.s, self.p[:, i]) for i in (0, 1)] for o in (-24, 24))
        return x, y, np.degrees(np.arctan2(by-ay, bx-ax))

    def where(self, y, last=False):
        """Distance at which the line passes this height, on its way up or, with last, on its way down."""
        i = np.flatnonzero(self.p[:, 1] <= y)
        return float(self.s[i[-1] if last else i[0]])


def around(text, masks, st, length, peak, colour):
    """A thin line drawn around the head, and the letters of a phrase walking along it from one shoulder to the other.
    Both lie behind the person, so they come up from behind one shoulder and go down behind the other. peak is the frame at which the phrase is at the top."""
    size = st['around']
    name = st['font'] or 'italic'
    f = font(name, size)
    foot = lines(name, size)[0]
    path, ends = outline(masks, 46, size)
    if path[:, 1].min()-size < TOP-60 or path[:, 0].min()-size*.75 < 0 or path[:, 0].max()+size*.75 > W: raise ValueError(f'"{text}" has no room to travel around the head. Leave the shot wider or use a smaller around')
    track, long = Track(path), f.getlength(text)
    first, last = track.where(ends[0])-long/2-30, track.where(ends[1], True)+long/2+30
    top = float(track.s[np.argmin(path[:, 1])])
    if st['start'] == 'right': first, last = last, first

    def middle(t):
        """Quick at the shoulders and slow over the head, where it is read."""
        v = (t-peak)/peak if t < peak else min(1, (t-peak)/max(1, length-3-peak))     # out of sight before the last frames
        return top+(.3*abs(v)+.7*abs(v)**3)*((first-top) if v < 0 else (last-top))
    letters, frames = [], range(length)
    for i, ch in enumerate(text):
        if ch == ' ': continue
        wide = f.getlength(ch)
        off = f.getlength(text[:i+1])-wide/2-long/2
        keys = dict(x=[], y=[], rotate=[])
        for t in frames:
            x, y, turn = track.at(middle(t)+off)
            r = np.radians(turn)
            up = foot-.55*size          # the letter turns around the middle of its box, which lies this far above its foot
            for key, v in zip(keys, (x+up*np.sin(r)-wide/2, y-up*np.cos(r)-.55*size, turn)): keys[key].append(dict(frame=t, value=round(float(v), 2)))
        letters.append(dict(text=ch, font=name, fontSize=size, color=colour, shadow=False, behind=True, x=keys['x'][0]['value'], y=keys['y'][0]['value'], keyframes=keys))
    line, low = outline(masks, 24)
    keep = line[(line[:, 1] < max(low)+60)][::4 if len(line) > 300 else 2]
    if st['start'] == 'right': keep = keep[::-1]
    corner = keep.min(0)
    strokes = [[[round(float(x), 1), round(float(y), 1)] for x, y in keep-corner]]
    wide, tall = keep.max(0)-corner
    return letters, dict(shape='pen', behind=True, x=round(float(corner[0]), 1), y=round(float(corner[1]), 1), width=round(float(wide), 1), height=round(float(tall), 1), color=colour, thickness=5, strokes=strokes)


def block(rows, st):
    """Height of the small words and the feet of each row, measured from the top."""
    y, feet = 0, []
    for r in rows:
        tall = max(round(st['small']*(1.45 if apart and st['apart'] == 'italic' else 1)) for _, _, apart in r)
        y += tall*(.86 if not feet else .98)
        feet.append(y)
    return y+st['small']*.22, feet


def small(rows, feet, bottom, tall, st, ink_, accent, dark):
    """A text layer for every small word, placed so that the whole phrase is centred from the start."""
    out = []
    for r, foot in zip(rows, feet):
        words = []
        for text, at, apart in r:
            slant = apart and st['apart'] == 'italic'
            name = 'hindi' if script(text) else 'italic' if slant else st['font'] or 'sans'
            size = round(st['small']*(1.45 if slant else 1))
            words.append((clean(text) if (text, at, apart) == rows[-1][-1] else text, at, apart, name, size, font(name, size).getlength(text)))
        gap = .26*st['small']
        wide = sum(w[5] for w in words)+gap*(len(words)-1)
        if wide > W-2*SIDE-60: raise ValueError(f"captions: \"{' '.join(w[0] for w in words)}\" is {wide:.0f} wide and must stay within {W-2*SIDE-60}. Split it with | or /")
        x = (W-wide)/2
        for text, at, apart, name, size, long in words:
            out.append(dict(at=at, text=text, font=name, fontSize=size, color=accent if apart else ink_, shadow=not dark, x=round(x), y=round(bottom-tall+foot-lines(name, size)[0]), apart=apart))
            x += long+gap
    return out


def simple(l, most=4):
    """The words of a plain line in short phrases, broken where the sentence breaks."""
    out = [[]]
    for w in (l.get('said') or l['text']).split():
        if len(out[-1]) >= most or out[-1] and len(' '.join([*out[-1], w])) > 18 or out[-1] and re.search(r'[.,?!;:।]$', out[-1][-1]): out.append([])
        out[-1].append(w)
    return ' | '.join(' '.join(x) for x in out)


def byletter(l, st, every):
    """Letters land one after another instead of the word arriving whole. A short word lands quicker, so that it can still be read. Hindi letters join, so they stay together."""
    if not st['letters'] or typefaces.joined(l['font'], l['text']): return
    n, room = len(l['text'].replace(' ', '')), (l['durationFrames']-(l.get('exit') or {}).get('durationFrames', 0))/FPS
    every = min(every, room*.35/n)
    l['reveal'] = moves.landing(l['text'], dict(by='letters', style=st['letters'], every=every, length=min(.25, room*.35)), FPS)
    l.pop('entrance')


def make(style, cuts, board, media, sounds, selects, moments, project=None, look=None):
    """Text layers, sounds and drawn lines for the plan. moments gives the start of every word of a line. Shots with a big word drift a little closer."""
    style = {k: v for k, v in style.items() if k != 'place'}
    odd = set(style)-set(STYLE)
    if odd: raise ValueError(f"depth captions: does not understand {', '.join(sorted(odd))}")
    st, texts, mix, drawn, pair = dict(STYLE, **style), [], [], [], None
    if st['letters'] and st['letters'] not in moves.STYLES: raise ValueError(f"depth captions: letters is one of {', '.join(sorted(moves.STYLES))}")
    if st['font'] and st['font'] not in typefaces.NAMES-{'hindi', 'script'}: raise ValueError('depth captions: font is one of '+', '.join(sorted(typefaces.NAMES-{'hindi', 'script'})))
    if st['apart'] not in ('colour', 'italic'): raise ValueError('depth captions: apart is colour or italic')
    if st['start'] not in ('left', 'right'): raise ValueError('depth captions: start is left or right, as seen in the picture')
    if not 0 <= st['drift'] <= .08: raise ValueError('depth captions: drift must be 0 to 0.08')
    project = project or dict(width=W, height=H, fps=FPS)
    if not look:
        import cutouts
        run = cutouts.session()
        look = lambda n, frame: see(media/cuts[n]['file'], selects[n], frame, project, run)
    planned = []
    for n, p in enumerate(cuts):
        rows, clear = [], []
        for l in p['lines']:
            if l.get('plain'):         # left alone: a simple caption, nothing that moves or sounds
                if re.search(r'[*@_]', l.get('show') or ''): raise ValueError(f"line {l.get('id', '?')}: a plain line has no big word, no word set apart and nothing around the head")
                rows += [('plain', r) for _, r in parts(dict(l, show=l.get('show') or simple(l)), moments(l))]
                continue
            if not l.get('show'): raise ValueError(f"line {l.get('id', '?')}: write show, with | between phrases and *stars* around the one word that goes behind the head")
            before = l['show'].split('||')[:-1]           # || clears the screen for the phrase after it
            clear += [len(rows)+sum(bool(x.strip()) for x in '|'.join(before[:k+1]).split('|')) for k in range(len(before))]
            rows += parts(l, moments(l))
        planned.append((rows, clear))
    if not any(big_ in (True, 'around') for rows, _ in planned for big_, _ in rows): raise ValueError('depth captions: mark the word that carries the film with *stars*, so it can go behind the head')
    edges, ids = [b['startFrame'] for b in board]+[board[-1]['startFrame']+board[-1]['durationFrames']], [b['id'] for b in board]
    last = -99
    for n, (p, b, (rows, clear)) in enumerate(zip(cuts, board, planned)):
        name, length = f'shot {n+1}', b['durationFrames']
        frame = lambda at: min(length-1, max(0, round(at*FPS)-p['first']))
        starts = [frame(r[0][0][1]) for _, r in rows]
        heavy = [i for i, (is_big, _) in enumerate(rows) if is_big is True]
        fronts = [block(r, st) for is_big, r in rows if is_big in (False, 'plain')]
        above = max((t for t, _ in fronts), default=0)
        views = {i: look(n, min(length-1, starts[i]+8)) for i in heavy} or {None: look(n, length//2)}
        if pair is None: pair = colours(*next(iter(views.values())))
        ink_, accent = st['color'] or pair[0], st['accent'] or pair[1]
        dark = light([int(ink_[i:i+2], 16) for i in (1, 3, 5)]) < .3
        try:
            words = {i: big(' '.join(clean(w) for w, *_ in rows[i][1][0]), views[i][1], st, above) for i in heavy}
            bottom = st['y'] or min([w['top'] for w in words.values()] or [head(views[None][1])[0]])-GAP
        except ValueError as e: raise ValueError(f'{name}: {e}') from None
        if bottom-above < TOP-1: raise ValueError(f'{name}: the small words do not fit above the head. Leave the shot wider, use one row, or set y, the lowest edge of the small words')
        for i, (is_big, r) in enumerate(rows):
            a, said = starts[i], ' '.join(w for row in r for w, *_ in row)
            quiet = min((e for s, e in sounds[p['file']] if e > r[-1][-1][1]), default=r[-1][-1][1])
            same = next((starts[j] for j in range(i+1, len(rows)) if rows[j][0] == is_big or {rows[j][0], is_big} == {False, 'plain'}), length)      # the next one of its kind
            same = min([same]+[starts[j]+(OUT if rows[j][0] is True and is_big is not True else 0) for j in clear if i < j < len(rows)])
            if is_big == 'around':
                if len(rows) > 1: raise ValueError(f'{name}: words that travel around the head need the shot for themselves')
                if length < 36: raise ValueError(f'{name}: {length/FPS:.1f} s is too short to travel around the head. Use holdBefore or holdAfter to keep more of the real pause')
                peak = min(round(length*.65), max(round(length*.35), (a+frame(quiet))//2))
                try: letters, ring = around(clean(said), [look(n, round(q))[1] for q in np.linspace(0, length-1, 6)], st, length, peak, accent)
                except ValueError as e: raise ValueError(f'{name}: {e}') from None
                texts += [dict(id=f'round-{n+1}-{j}', sceneId=b['id'], startFrame=b['startFrame'], durationFrames=length, **l) for j, l in enumerate(letters, 1)]
                drawn.append(dict(id=f'line-{n+1}', sceneId=b['id'], startFrame=b['startFrame'], durationFrames=length, **ring, entrance=dict(preset='draw', durationFrames=max(8, peak-4))))
                if st['sounds']: mix += [overlays.noise(dict(file='swoosh', volume=.16), edges[n]+q, edges, ids, n+1, f'round-{n+1}-{w}') for q, w in ((2, 'up'), (max(3, min(length-13, peak+(length-peak)//3)), 'down'))]
                continue
            if is_big is True:
                z = min(length, same, a+round(STAY*FPS))
                if z-a < 15: raise ValueError(f'{name}: "{said}" would stay behind the head for {(z-a)/FPS:.2f} s. Mark only one of two neighbouring words')
                w = words[i]
                texts.append(dict(id=f'big-{n+1}-{i+1}', sceneId=b['id'], startFrame=b['startFrame']+a, durationFrames=z-a, text=w['text'], font=w['font'], fontSize=w['size'], color=st['bigColor'] or ink_, shadow=False, behind=True, x=w['x'], y=w['y'],
                                  entrance=dict(preset='rise', durationFrames=8), exit=dict(preset='flick', durationFrames=OUT), keyframes=dict(scale=[dict(frame=0, value=1), dict(frame=z-a-1, value=1+st['drift']/2)])))
                byletter(texts[-1], st, .05)
                if st['sounds']:
                    mix.append(overlays.noise(dict(file='swoosh', volume=.2), max(edges[n], edges[n]+a-3), edges, ids, n+1, f'big-{n+1}-{i+1}-air'))
                    mix.append(overlays.noise(dict(file='impact', volume=.22), edges[n]+a+2, edges, ids, n+1, f'big-{n+1}-{i+1}-hit'))
                last = edges[n]+a
                continue
            z = min(length, same, max(frame(quiet)+round(.5*FPS), frame(r[-1][-1][1])+12))
            tall, feet = block(r, st)
            made = small(r, feet, bottom, tall, st, ink_, accent, dark)
            if is_big == 'plain':
                z = max(z, min(length, same, a+18))
                for j, w in enumerate(made, 1):
                    w.pop('at'); w.pop('apart')
                    texts.append(dict(id=f'caption-{n+1}-{i+1}-{j}', sceneId=b['id'], startFrame=b['startFrame']+a, durationFrames=z-a, **w))
                continue
            for j, w in enumerate(made, 1):
                f = max(0, frame(w.pop('at'))-1)
                if z-f < 5: raise ValueError(f'{name}: "{w["text"]}" is on screen for {(z-f)/FPS:.2f} s. Join its phrase to the next one')
                apart, out = w.pop('apart'), OUT if z-f >= 12 else 0
                texts.append(dict(id=f'word-{n+1}-{i+1}-{j}', sceneId=b['id'], startFrame=b['startFrame']+f, durationFrames=z-f, **w, entrance=dict(preset='flick', durationFrames=min(4, z-f-out)), **({'exit': dict(preset='flick', durationFrames=out)} if out else {})))
                if st['sounds'] and (j == 1 or apart) and edges[n]+f-last >= 9:
                    mix.append(overlays.noise(dict(file='swoosh' if apart else 'click', volume=.13 if apart else .16), edges[n]+f, edges, ids, n+1, f'word-{n+1}-{i+1}-{j}-sound'))
                    last = edges[n]+f
        # Before a plain line that runs straight on the picture stays still, or it would hop back.
        after = cuts[n+1] if n+1 < len(cuts) else None
        runs = after and after['lines'][0].get('plain') and after['file'] == p['file'] and after['first'] == p['last'] and after.get('view') == p.get('view')
        if heavy and st['drift'] and not runs:
            k = selects[n].setdefault('keyframes', {})
            now = k.get('scale') or [dict(frame=0, value=1)]
            if len({x['value'] for x in now}) == 1: k['scale'] = [dict(frame=0, value=now[0]['value']), dict(frame=length-1, value=round(now[0]['value']*(1+st['drift']), 4))]
    return texts, mix, drawn
