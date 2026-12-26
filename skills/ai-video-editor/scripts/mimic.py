"""Copy how something moves in a reference: how far, how long and with what acceleration. Only the movement, never the picture.

  python scripts/mimic.py measure "<reference>" --box X Y W H --at 3.2 --from 2.6 --to 3.4 --out move.json
        --box is the moving thing as parts of the frame (0 to 1) at the second --at, best where it has come to rest
  python scripts/mimic.py compare move.json "<our preview>" --box X Y W H --at 5.0 --from 4.4 --to 5.2
        the same measurement of our own film, and how far it is from the reference

The idea of record, measure, rebuild and compare comes from reanimate (MIT, github.com/NiazMorshed2007/reanimate), which does
this for web pages. Here the reference is a video and the result is keyframes for this editor. A thing that is blurred, changes
its shape or fades in from nothing cannot be followed for all of its way. Up to four unseen frames at the start are worked out from the rest, and the program says so.
"""
import argparse, json, sys
from pathlib import Path
import numpy as np
import follow, intake, storyboard

FPS = 30
CURVES = ('linear', 'easeIn', 'easeOut', 'easeInOut', 'soft', 'snapIn', 'snapOut', 'overshoot', 'glide', 'gentleIn', 'lean')
CLOSE, FAR = .03, .08         # average distance from the curve, as a part of the way
SIZES = (follow.LONG, 480, 320)     # longest side of the picture that is measured
HIDDEN = 4                    # so many frames at the start may be unseen. More would be guessing
LATE = .08                    # seconds. Closer than this two movements feel the same


def track(path, box, at, start, end):
    """Middle (parts of the frame) and size of the thing in every film frame from start to end, and how many of the first frames it could
    not be followed in. Something that appears from nothing cannot be seen in its first moments."""
    if not (start <= at <= end and end-start <= 6): raise ValueError('--at must lie between --from and --to, and those at most 6 seconds apart')
    if any(not 0 <= v <= 1 for v in box) or box[2] <= 0 or box[3] <= 0: raise ValueError('--box is given in parts of the frame, from 0 to 1')
    w, h = follow.shape(path)
    n = max(4, round((end-start)*FPS)+1)
    best = None
    for whole in (True, False):         # first all of the way, then as much of it as can be seen
        for long in SIZES:              # something quick moves fewer points in a smaller picture, and is found again there
            k = long/max(w, h)
            size = (round(w*k/2)*2, round(h*k/2)*2)
            b = [box[0]*size[0], box[1]*size[1], box[2]*size[0], box[3]*size[1]]
            rest = min(n-1, round((at-start)*FPS))
            try: p = follow.walk(follow.frames(path, round(start*FPS), n, FPS, size), b, rest, Path(path).name, None if whole else (rest, rest))
            except ValueError as e:
                lost = e
                continue
            # Where it was lost, the last place is repeated to the end, number for number.
            still = (np.diff(p, axis=0) == 0).all(1)
            front, back = (0, 0) if whole else (int(np.argmin(still)) if not still.all() else n, int(np.argmin(still[::-1])) if not still.all() else n)
            if best is None or front+back < best[1]+best[2]: best = (p/[size[0], size[1], 1], front, back)
            if front+back == 0: break
        if whole and best: break
    if best is None: raise lost
    p, front, back = best
    if front > HIDDEN or back > HIDDEN+3: raise lost
    p = p[front:len(p)-back]
    return dict(x=p[:, 0], y=p[:, 1], scale=p[:, 2]), front


def shapes(name, t):
    return np.array([storyboard.easing(name, float(q)) for q in t])


def curve(v, least, hidden=0):
    """One movement in a series: where it starts and ends, how long it takes, and the curve that lies closest. None when it rests.
    hidden is how many frames before v could not be seen. The beginning is then worked out from the curve."""
    v = np.asarray(v, float)
    span = v.max()-v.min()
    if span < least: return None
    way = v[-1]-v[0]
    if abs(way) < .3*span: return dict(kind='there and back', from_=round(float(v[0]), 4), to=round(float(v[-1]), 4), widest=round(float(v[np.abs(v-v[0]).argmax()]), 4))
    d = (v-v[0])/way
    first = max(0, int(np.flatnonzero(np.abs(d) > .015)[0])-1)
    rest = np.flatnonzero(np.abs(d-1) > .015)
    last = min(len(v)-1, int(rest[-1])+1) if len(rest) else len(v)-1
    fits = []
    for name in CURVES:
        # A long soft landing is over long before it looks over, so longer lengths are tried too, and an earlier start.
        for a in range(-hidden, 1) if hidden and first == 0 else range(max(0, first-3), first+2):
            for n in range(max(2, last-a), int((last-a)*1.7)+2):
                f = shapes(name, np.clip((np.arange(first, last+1)-a)/n, 0, 1))
                gone = f[0] if a < 0 else 0
                if gone > .7: continue
                g = (f-gone)/(1-gone)
                fits.append((float(np.sqrt(((g-d[first:last+1])**2).mean()))+.0004*max(0, n-(last-a)), CURVES.index(name), name, a, n, float(gone)))
    if not fits: return dict(kind='unseen', from_=round(float(v[0]), 4), to=round(float(v[-1]), 4))
    best = min(fits)
    second = min((f for f in fits if f[2] != best[2]), default=best)
    return dict(kind='move', from_=round(float(v[-1]-way/(1-best[5])), 4), to=round(float(v[-1]), 4), start=best[3]+hidden, frames=best[4], easing=best[2], error=round(best[0], 3), second=second[2],
                sure='good' if best[0] < CLOSE else 'rough' if best[0] < FAR else 'poor: several movements, a bounce, or it was lost', past=round(float(max(0, d.max()-1)), 3))


def measure(path, box, at, start, end):
    p, hidden = track(path, box, at, start, end)
    out = dict(source=Path(path).name, sha256=intake.digest(Path(path)), box=list(box), at=at, start=start, end=end, fps=FPS, unseen=hidden)
    for k, least in dict(x=.006, y=.006, scale=.02).items(): out[k] = curve(p[k], least, hidden)
    return out


def steps(m):
    """The movement as steps for stories.json: seconds from its start, distance from rest in film pixels (or size against rest), easing."""
    out = {}
    for k, size in dict(x=1080, y=1920, scale=1).items():
        c = m[k]
        if not c or c['kind'] != 'move' or c['sure'].startswith('poor'): continue      # a poor reading gives no numbers to build with
        away = c['from_']/c['to'] if k == 'scale' else (c['from_']-c['to'])*size
        out[k] = [[round(c['start']/FPS, 3), round(away, 3 if k == 'scale' else 0)], [round((c['start']+c['frames'])/FPS, 3), 1 if k == 'scale' else 0, c['easing']]]
    return out


def compare(want, got):
    """What still differs, in plain words. Empty when they feel the same."""
    out = []
    for k in ('x', 'y', 'scale'):
        a, b = want[k], got[k]
        if bool(a) != bool(b):
            out.append(f"{k}: {'the reference moves and ours rests' if a else 'ours moves and the reference rests'}")
            continue
        if not a: continue
        if a['kind'] != 'move' or b['kind'] != 'move':
            if a['kind'] != b['kind']: out.append(f"{k}: the reference goes {a['kind']}, ours {b['kind']}")
            continue
        if abs(a['frames']-b['frames'])/FPS > LATE: out.append(f"{k}: takes {b['frames']/FPS:.2f} s, the reference {a['frames']/FPS:.2f} s")
        t = np.linspace(0, 1, 21)
        if np.abs(shapes(a['easing'], t)-shapes(b['easing'], t)).max() > .2: out.append(f"{k}: accelerates like {b['easing']}, the reference like {a['easing']}")
        one, two = (a['from_']/a['to']-1, b['from_']/b['to']-1) if k == 'scale' else (a['to']-a['from_'], b['to']-b['from_'])
        if abs(one-two) > .2*abs(one): out.append(f"{k}: goes {two:+.2f}, the reference {one:+.2f}")
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = p.add_subparsers(dest='do', required=True)
    for name in ('measure', 'compare'):
        q = s.add_parser(name)
        if name == 'compare': q.add_argument('card', type=Path)
        q.add_argument('film', type=Path)
        q.add_argument('--box', nargs=4, type=float, required=True, metavar=('X', 'Y', 'W', 'H'))
        q.add_argument('--at', type=float, required=True)
        q.add_argument('--from', dest='start', type=float, required=True)
        q.add_argument('--to', type=float, required=True)
        if name == 'measure': q.add_argument('--out', type=Path)
    a = p.parse_args()
    m = measure(a.film, a.box, a.at, a.start, a.to)
    for k in ('x', 'y', 'scale'):
        c = m[k]
        if not c: print(f'{k}: rests')
        elif c['kind'] == 'unseen': print(f'{k}: most of the movement could not be seen')
        elif c['kind'] != 'move': print(f"{k}: there and back, {c['from_']} to {c['widest']}")
        else: print(f"{k}: {c['from_']} to {c['to']} in {c['frames']/FPS:.2f} s from {a.start+c['start']/FPS:.2f} s, {c['easing']} ({c['sure']}, next best {c['second']})"+(f", passes its mark by {c['past']:.0%}" if c['past'] > .02 else ''))
    if m['unseen']: print(f"The first {m['unseen']} frames could not be followed. Where it began is worked out from the rest, so check it by eye.")
    if a.do == 'measure':
        m['steps'] = steps(m)
        print('steps', json.dumps(m['steps']))
        if a.out: intake.save(a.out, m)
    else: print('\n'.join(compare(json.loads(a.card.read_text(encoding='utf8')), m)) or 'It moves like the reference.')


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'): sys.stdout.reconfigure(encoding='utf8')
    try: main()
    except (ValueError, OSError) as e: sys.exit(str(e))
