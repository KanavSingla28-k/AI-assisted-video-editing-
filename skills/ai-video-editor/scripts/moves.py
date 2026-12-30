"""How letters land one by one, words follow a line, and a brush paints in any direction.

The same numbers as in engine/index.jsx, so the storyboard shows what the renderer will draw.
"""
import math
import typefaces

STYLES = {'pop', 'drop', 'rise', 'turn', 'stand', 'type'}
WAYS = {'right': (1, 0), 'left': (-1, 0), 'down': (0, 1), 'up': (0, -1), 'down-right': (1, 1), 'down-left': (-1, 1), 'up-right': (1, -1), 'up-left': (-1, -1), 'round': None}


def chance(n):
    v = math.sin(n*12.9898)*43758.5453
    return v-math.floor(v)


def over(t):
    """Past the mark and back, as the easing called overshoot."""
    u = 1-t
    return 1-u*u*(2.4*u-1.4)


# Letters and words that land

def units(text, by):
    """The pieces that land, as [(row, place of the word in the row, letters before it, piece)]."""
    out = []
    for r, row in enumerate(text.split('\n')):
        for w, word in enumerate(row.split(' ')):
            out += [(r, w, i, ch) for i, ch in enumerate(word)] if by == 'letters' else [(r, w, 0, word)] if word else []
    return out


def landing(text, spec, fps, name='text', font=None):
    """A reveal as the renderer wants it. spec is in seconds: {by, style, every, at: one time for each word, length}."""
    odd = set(spec)-{'by', 'style', 'every', 'at', 'length'}
    if odd: raise ValueError(f'{name}: a reveal does not understand {", ".join(sorted(odd))}')
    by, style = spec.get('by', 'letters'), spec.get('style')
    if by not in ('letters', 'words') or style not in STYLES: raise ValueError(f'{name}: a reveal needs by (letters or words) and style ({", ".join(sorted(STYLES))})')
    if by == 'letters' and typefaces.joined(font, text): raise ValueError(f'{name}: the letters of this font belong together. Let whole words land')
    every, at = spec.get('every', .05 if by == 'letters' else .2), spec.get('at')
    long = [len(w) if by == 'letters' else 1 for row in text.split('\n') for w in row.split(' ') if w]
    if at is not None and (len(at) != len(long) or any(b < a for a, b in zip(at, at[1:]))): raise ValueError(f'{name}: at needs one time for each of the {len(long)} words, in order')
    out, n = [], 0
    for i, letters in enumerate(long):
        # A word is complete before the next one is said.
        step = min(every, (at[i+1]-at[i])/letters) if at and i+1 < len(at) else every
        out += [round((at[i]+j*step if at else (n+j)*every)*fps) for j in range(letters)]
        n += letters
    return dict(by=by, style=style, starts=out, length=max(1, round(spec.get('length', .01 if style == 'type' else .3)*fps)))


def done(layer):
    """Frames until everything in a text has landed."""
    r = layer.get('reveal')
    return r['starts'][-1]+r['length'] if r else 0


def lands(layer):
    """The frame at which each word begins to appear."""
    r, words = layer['reveal'], layer['text'].split()
    if r['by'] == 'words': return r['starts']
    out, n = [], 0
    for w in words:
        out.append(r['starts'][n]); n += len(w)
    return out


def pose(style, p):
    """One piece on its way: opacity, moved across and down (in letter heights), scale, how upright it stands, degrees turned."""
    if p <= 0: return 0, 0, 0, 1, 1, 0
    if p >= 1 or style == 'type': return 1, 0, 0, 1, 1, 0
    seen, e = min(1, 3*p), 1-(1-p)**3
    return {'pop': (seen, 0, 0, .3+.7*over(p), 1, 0), 'drop': (seen, 0, -.9*(1-over(p)), 1, 1, -14*(1-e)), 'rise': (p, 0, .5*(1-e), 1, 1, 0),
            'turn': (seen, 0, 0, 1, 1, -75*(1-over(p))), 'stand': (seen, 0, 0, 1, max(.02, math.sin(math.pi/2*over(p))), 0)}[style]


# A line that can be walked

def cut(points, a, b):
    """The part of a line between two distances from its start."""
    out, at = [], 0
    for p, q in zip(points, points[1:]):
        n = math.hypot(q[0]-p[0], q[1]-p[1])
        if n and at+n > a and at < b:
            lo, hi = max(0, (a-at)/n), min(1, (b-at)/n)
            if not out: out.append((p[0]+(q[0]-p[0])*lo, p[1]+(q[1]-p[1])*lo))
            out.append((p[0]+(q[0]-p[0])*hi, p[1]+(q[1]-p[1])*hi))
        at += n
    return out


def length(points): return sum(math.hypot(q[0]-p[0], q[1]-p[1]) for p, q in zip(points, points[1:]))


def bend(points):
    """The radius of the sharpest turn of a line."""
    out = 1e9
    for i in range(3, len(points)-3):
        a, b, c = points[i-3], points[i], points[i+3]
        turn = abs((math.atan2(c[1]-b[1], c[0]-b[0])-math.atan2(b[1]-a[1], b[0]-a[0])+math.pi) % (2*math.pi)-math.pi)
        if turn > .02: out = min(out, (math.hypot(b[0]-a[0], b[1]-a[1])+math.hypot(c[0]-b[0], c[1]-b[1]))/2/turn)
    return out


def beside(points, off):
    """The same line, moved sideways."""
    out = []
    for i, p in enumerate(points):
        a, b = points[max(0, i-1)], points[min(len(points)-1, i+1)]
        n = math.hypot(b[0]-a[0], b[1]-a[1]) or 1
        out.append((p[0]-(b[1]-a[1])/n*off, p[1]+(b[0]-a[0])/n*off))
    return out


# The brush

def hairs(strokes, thickness, seed, drawn):
    """The marks of a wide brush: (points, tone from 0 to 1, width). Each hair starts, runs dry and ends in its own place."""
    left, count = drawn*sum(map(length, strokes))*1.06, min(64, max(28, round(thickness/9)))
    for s, points in enumerate(strokes):
        whole = length(points)
        if left <= 0: break
        for h in range(count):
            n, side = seed*97+s*count+h+1, (h+.5)/count-.5
            rim = abs(side) > .38 and chance(n+200) > .3        # the outer hairs lose the paint first
            dry = .3+.7*chance(n+400) if rim else 1
            a, b = (.25 if rim else .03)*whole*chance(n), min(whole*(1-.03*chance(n+300))*dry, left-.05*whole*chance(n+100))
            if b > a: yield cut(beside(points, side*thickness), a, b), chance(n+500), thickness/count*1.9
        left -= whole*1.06


def sweep(points): return [[round(x, 1), round(y, 1)] for x, y in points]


def cover(way, seed, w=1080, h=1920):
    """Strokes that fill a picture, travelling one way. Another seed gives another hand: other bends, number of sweeps and angle."""
    if way not in WAYS: raise ValueError(f'A brush goes {", ".join(WAYS)}')
    r = lambda k: chance(seed*31+k)
    if way == 'round':
        far, turns = math.hypot(w, h)/2, 3
        thick = far/turns*1.5
        pts = [(w/2+far*1.02*t*math.cos(2*math.pi*(turns*t+r(1)))*(1 if r(2) < .5 else -1), h/2+far*1.02*t*math.sin(2*math.pi*(turns*t+r(1)))) for t in (i/90 for i in range(91))]
        return dict(strokes=[sweep([(w/2-thick*.4, h/2+20), (w/2, h/2-10), (w/2+thick*.4, h/2+20)]), sweep(pts)], thickness=round(thick), seed=seed)
    dx, dy = WAYS[way]
    turn = math.atan2(dy, dx)+math.radians(12*(r(1)-.5))
    dx, dy = math.cos(turn), math.sin(turn)
    along, across, n = (abs(dx)*w+abs(dy)*h)/2+90, (abs(dy)*w+abs(dx)*h)/2, 4+int(3*r(2))
    # Diagonal and sideways sweeps cross the picture in bands, each a little bent.
    n = max(n, math.ceil(2*across/520))
    pitch, out = 2*across/n, []
    for i in range(n):
        off, bow, sign = -across+(i+.5)*pitch, pitch*.35*(r(10+i)-.5), 1 if i % 2 == 0 else -1
        pts = []
        for k in range(17):
            t = k/8-1
            u, v = sign*t*along, off+bow*(1-t*t)
            pts.append((w/2+dx*u-dy*v, h/2+dy*u+dx*v))
        out.append(sweep(pts))
    return dict(strokes=out, thickness=round(pitch*1.45), seed=seed)
