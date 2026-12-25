"""Follow a thing through a shot, and use its path: text that sticks to it, a camera that keeps it in view,
a cut that matches two shapes, and a cut hidden behind something that passes the camera.

The plan says what to follow with a box. The controller measures the path here, before the storyboard is drawn, and
turns it into ordinary keyframes, so nothing downstream needs to know that anything was tracked.
"""
import json, subprocess
import numpy as np
from scipy.ndimage import gaussian_filter1d
import intake, steady, storyboard
from runtime_paths import ff

STILL = {'.jpg', '.jpeg', '.png', '.webp'}
LONG = 960     # longest side of the small picture that is measured
CLOSEST = 2.2  # a closer view than this is too soft


def shape(path):
    v = json.loads(intake.ffprobe(path, '-select_streams', 'v:0', '-show_entries', 'stream=width,height:stream_side_data=rotation', '-of', 'json'))['streams'][0]
    turned = any(abs(int(d.get('rotation', 0))) % 180 == 90 for d in v.get('side_data_list', []))
    return (v['height'], v['width']) if turned else (v['width'], v['height'])


def frames(path, start, n, fps, size):
    """n small grey pictures, one for each film frame."""
    cmd = [str(ff), '-v', 'error', '-ss', f'{start/fps:.4f}', '-i', str(path), '-an', '-vf', f'fps={fps},scale={size[0]}:{size[1]}:flags=area', '-frames:v', str(n), '-pix_fmt', 'gray', '-f', 'rawvideo', '-']
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    out = np.frombuffer(raw, np.uint8).reshape(-1, size[1], size[0])
    if len(out) < n-2: raise ValueError(f'{path.name} ends before the shot does')
    return np.concatenate([out, np.repeat(out[-1:], n-len(out), 0)]) if len(out) < n else out


def alike(a, b, p, q, half=6):
    """Whether the small patch around each spot still looks the same after moving. Guards against following whatever took its place."""
    from scipy.ndimage import map_coordinates
    y, x = np.mgrid[-half:half+1:2, -half:half+1:2].reshape(2, -1)
    one, two = (map_coordinates(f, [v[:, 1:]+y, v[:, :1]+x], order=1, mode='nearest') for f, v in ((a, p), (b, q)))
    one, two = one-one.mean(1, keepdims=True), two-two.mean(1, keepdims=True)
    return (one*two).sum(1) > .7*np.sqrt((one**2).sum(1)*(two**2).sum(1))


def step(a, b, pts, half):
    """Where the spots go in the next picture, and which of them can be trusted."""
    if len(pts) < 4: return pts, []
    move, good = steady.track(a, b, pts, half)
    back, good2 = steady.track(b, a, pts+move, half)
    ok = np.flatnonzero(good & good2 & (np.abs(move+back).max(1) < 1.5) & alike(a[0], b[0], pts, pts+move))
    if len(ok) < 4: return move, []
    d = move[ok]
    # The largest group of spots that move together. A plain average would sit between the thing and its background.
    close = np.abs(d[:, None]-d[None]).max(2) < np.maximum(2, .1*np.abs(d).max(1))[:, None]
    return move, ok[close[close.sum(1).argmax()]]


def walk(pictures, box, first, name, need=None):
    """Middle and size of the boxed thing in every picture. box is x, y, width, height in small-picture pixels at picture first.
    need is the first and last picture that matter. Losing sight outside it is no problem."""
    pyr = {}
    def pyramid(i):
        if i not in pyr:
            if len(pyr) > 3: pyr.clear()
            pyr[i] = steady.pyramid(pictures[i])
        return pyr[i]
    def seed(i, b):
        # Many spots inside the box, the clearest ones kept. The rim is left out because it is mostly background.
        gx, gy = np.meshgrid(np.linspace(b[0]+.08*b[2], b[0]+.92*b[2], 14), np.linspace(b[1]+.08*b[3], b[1]+.92*b[3], 14))
        g = np.stack([gx.ravel(), gy.ravel()], 1)
        h, w = pictures[i].shape
        g = g[(g[:, 0] > 4) & (g[:, 0] < w-5) & (g[:, 1] > 4) & (g[:, 1] < h-5)]
        return steady.corners(pyramid(i)[0], g, 60) if len(g) else g
    out = np.zeros((len(pictures), 3))
    middle = np.array([box[0]+box[2]/2, box[1]+box[3]/2])
    out[first] = (*middle, 1)
    for way in (1, -1):
        c, s, pts = middle.copy(), 1., seed(first, box)
        i = first
        while 0 <= i+way < len(pictures):
            j = i+way
            a, b = pyramid(i), pyramid(j)
            here = [c[0]-box[2]*s/2, c[1]-box[3]*s/2, box[2]*s, box[3]*s]
            for half in (8, 8, 13):     # a second look with new spots, then with a wider view, before giving up
                move, ok = step(a, b, pts, half)
                if len(ok) >= 4: break
                pts = seed(i, here)
            if len(ok) < 4:
                h, w = pictures[0].shape
                back = i-3*way if min(first, i) <= i-3*way <= max(first, i) else first
                v = (out[i]-out[back])/max(1, abs(i-back))
                soon = c+4*v[:2]
                if not (0 < soon[0] < w and 0 < soon[1] < h):
                    # It is leaving the picture. Keep the last speed so what follows it leaves too.
                    for k in range(j, len(pictures) if way > 0 else -1, way): out[k] = out[k-way]+v*[1, 1, 0]
                    break
                if need and (j < need[0] or j > need[1]):
                    for k in range(j, len(pictures) if way > 0 else -1, way): out[k] = out[i]
                    break
                raise ValueError(f'{name}: lost sight of it {abs(j-first)} frames from the marked moment. Mark a clearer, larger part, a different moment, or do without')
            p, q = pts[ok], pts[ok]+move[ok]
            z, t = steady.similar((p-c)@[1, 1j], (q-c)@[1, 1j])
            grow = float(np.clip(abs(z), .94, 1.06)) if len(ok) >= 10 else 1.
            c, s = c+[t.real, t.imag], s*grow
            out[j] = (*c, s)
            pts = q
            if len(pts) < 14:
                fresh = seed(j, [c[0]-box[2]*s/2, c[1]-box[3]*s/2, box[2]*s, box[3]*s])
                if len(fresh): pts = np.concatenate([pts, fresh])
            i = j
    return out


def fit(layer, size, project):
    """How many film pixels one picture pixel covers before the layer's own movement."""
    return (min if layer.get('objectFit') == 'contain' else max)(project['width']/size[0], project['height']/size[1])


def seen(layer, project, frame, points):
    """Where points of the layer's own box, counted from its middle, land in the film."""
    return storyboard.land(layer, project, frame, np.asarray(points, float))


def under(layer, project, frame, point):
    """The reverse: which spot of the layer's box lies under a film position."""
    p = np.zeros(2)
    for _ in range(30):
        q = seen(layer, project, frame, [p, p+[1, 0], p+[0, 1]])
        j = np.stack([q[1]-q[0], q[2]-q[0]], 1)
        step = np.linalg.solve(j, np.asarray(point, float)-q[0])
        p = p+step
        if np.abs(step).max() < .01: break
    return p


def measure(layer, assets, project, frame, box, name, whole=False, extra=0, need=None):
    """The boxed thing's middle in the layer's box for each film frame, and its size. box is in fractions of the finished
    frame at that moment, or of the whole clip picture with whole."""
    if not (isinstance(box, list) and len(box) == 4 and all(isinstance(v, (int, float)) for v in box) and box[2] > .015 and box[3] > .01 and 0 <= box[0] and 0 <= box[1] and box[0]+box[2] <= 1.001 and box[1]+box[3] <= 1.001):
        raise ValueError(f'{name}: box must be [left, top, width, height] as parts of the picture from 0 to 1')
    size = shape(assets/layer['file'])
    k = LONG/max(size)
    small = tuple(int(v*k/2)*2 for v in size)
    f = fit(layer, size, project)*size[0]/small[0]     # film pixels in one small pixel
    corner = np.array([[box[0], box[1]], [box[0]+box[2], box[1]+box[3]]])
    if whole: a, b = corner*small
    else: a, b = (under(layer, project, frame, c*[project['width'], project['height']])/f+np.array(small)/2 for c in corner)
    n = layer['durationFrames']+extra
    if layer.get('playbackRate', 1) != 1: raise ValueError(f'{name}: cannot follow inside a shot with a playback rate')
    if (assets/layer['file']).suffix.lower() in STILL:      # nothing moves inside a still, only the camera over it
        return np.repeat((((a+b)/2-np.array(small)/2)*f)[None], n, 0), np.ones(n)
    path = walk(frames(assets/layer['file'], layer.get('sourceStartFrame', 0), n, project['fps'], small), [*np.minimum(a, b), *np.abs(b-a)], frame, name, need)
    # A hand-held tremble in the numbers would make text shiver, so it is smoothed by about two frames.
    path = np.stack([gaussian_filter1d(path[:, i], 1.2, mode='nearest') for i in range(3)], 1)
    return (path[:, :2]-np.array(small)/2)*f, path[:, 2]


def keys(values, step=2, digits=1):
    at = sorted({*range(0, len(values), step), len(values)-1})
    return [dict(frame=i, value=round(float(values[i]), digits)) for i in at]


def stick(l, picture, assets, project):
    """An overlay that moves with something in the picture. Its x and y are where it sits at the marked moment."""
    f, name = l.pop('follow'), l['id']
    if l.get('acrossCuts'): raise ValueError(f'{name}: something in one shot cannot be followed into the next. End it at the cut')
    if {'x', 'y'} & set(l.get('keyframes', {})): raise ValueError(f'{name}: it cannot follow something and move by itself')
    at = round(f['at']*project['fps'])
    if not 0 <= at < picture['durationFrames']: raise ValueError(f'{name}: the marked moment is outside the shot')
    a, n = l['startFrame']-picture['startFrame'], l['durationFrames']
    spots, size = measure(picture, assets, project, at, f['box'], name, need=(a, a+n-1))
    film = np.array([seen(picture, project, i, [spots[i]])[0] for i in range(a, a+n)])
    home = seen(picture, project, at, [spots[at]])[0]
    l['keyframes'] = dict(l.get('keyframes', {}), x=keys(l['x']+film[:, 0]-home[0]), y=keys(l['y']+film[:, 1]-home[1]))
    if f.get('grow'):
        if 'scale' in l['keyframes']: raise ValueError(f'{name}: it cannot both grow with something and have its own scale')
        l['keyframes']['scale'] = keys(np.clip(size[a:a+n]/size[at], .3, 3), digits=3)


def keep(l, assets, project):
    """A closer view that moves by itself to keep something at one place in the frame, without ever showing an edge."""
    f, name = l.pop('keep'), l['id']
    if l.get('keyframes'): raise ValueError(f'{name}: use keep, or a move or closer view, not both')
    size, W, H = shape(assets/l['file']), project['width'], project['height']
    closer = f.get('closer', 1.3)
    if not 1 <= closer <= CLOSEST: raise ValueError(f'{name}: closer must be 1 to {CLOSEST}')
    l['objectFit'] = 'contain'
    scale = max(W/size[0], H/size[1])/fit(l, size, project)*closer
    at = round(f['at']*project['fps'])
    if not 0 <= at < l['durationFrames']: raise ValueError(f'{name}: the marked moment is outside the shot')
    spots, _ = measure(l, assets, project, at, f['box'], name, whole=True)
    place, out = f.get('place', [.5, .45]), {}
    for i, (p, long) in enumerate(((W, size[0]), (H, size[1]))):
        spare = max(0, long*fit(l, size, project)*scale/2-p/2-1)
        # Smoothed first and held inside the picture after, so it eases like a person turning a camera.
        want = gaussian_filter1d((place[i]-.5)*p-spots[:, i]*scale, max(1, f.get('smooth', .35)*project['fps']), mode='nearest')
        out['xy'[i]] = keys(np.clip(want, -spare, spare))
    l['keyframes'] = dict(out, scale=[dict(frame=0, value=round(float(scale), 4))])


def match(a, b, m, project, name):
    """A cut on two similar shapes. Both shots come a little closer until the shapes lie on top of each other at the cut.
    out and in give each shape as [across, down, height], in parts of the finished frame."""
    for l in (a, b):
        if set(l.get('keyframes', {})) & {'x', 'y', 'scale', 'tiltX', 'tiltY'} or l.get('objectFit') == 'contain':
            raise ValueError(f'{name}: a shape match needs two upright shots without their own camera move')
    p, q = m.get('out'), m.get('in')
    if not all(isinstance(v, list) and len(v) == 3 and all(0 < x < 1 for x in v) for v in (p, q)): raise ValueError(f'{name}: out and in must be [across, down, height] from 0 to 1')
    best = None
    for k in np.arange(1, 1.8, .005):
        j = k*p[2]/q[2]            # how much closer the second shot must be
        if not 1 <= j <= 1.8: continue
        meet = []
        for i in (0, 1):
            one, two = [(.5+(v[i]-.5)*z-s, .5+(v[i]-.5)*z+s) for v, z in ((p, k), (q, j)) for s in [max(0, (z-1)/2-.001)]]
            low, high = max(one[0], two[0]), min(one[1], two[1])
            if low > high: break
            meet.append(min(high, max(low, (p[i]+q[i])/2)))
        if len(meet) == 2 and (best is None or max(k, j) < max(best[:2])): best = (k, j, meet)
    if not best: raise ValueError(f'{name}: the shapes are too different in size or place to lie on top of each other. Use a straight cut')
    k, j, meet = best
    size = (project['width'], project['height'])
    n = [min(m.get('before', 12), a['durationFrames']-1), min(m.get('after', 14), b['durationFrames']-1)]
    for l, v, z, first in ((a, p, k, False), (b, q, j, True)):
        shift = [round((meet[i]-.5-(v[i]-.5)*z)*size[i], 1) for i in (0, 1)]
        end = l['durationFrames']-1
        def path(home, there):
            if first: return [dict(frame=0, value=there), dict(frame=n[1], value=home, easing='easeOut')]
            return ([dict(frame=0, value=home)] if end-n[0] > 0 else [])+[dict(frame=end-n[0], value=home), dict(frame=end, value=there, easing='easeIn')]
        l['keyframes'] = dict(l.get('keyframes', {}), scale=path(1, round(float(z), 4)), x=path(0, shift[0]), y=path(0, shift[1]))


def hide(a, assets, project, m, name):
    """A cut hidden behind something that passes close to the camera. The next shot appears where it has been.
    The cut falls when its middle reaches the first edge, so the first clip must run on after its shot ends."""
    fps, W, H = project['fps'], project['width'], project['height']
    longest = 45
    size = shape(assets/a['file'])
    spare = int(float(json.loads(intake.ffprobe(assets/a['file'], '-show_entries', 'format=duration', '-of', 'json'))['format']['duration'])*fps)-a.get('sourceStartFrame', 0)-a['durationFrames']-1
    if spare < 6: raise ValueError(f'{name}: the first clip must run on for at least 0.2 s after its shot, while the thing passes')
    n, extra = a['durationFrames'], min(longest, spare)
    at = round(m['at']*fps)
    if not 0 <= at < n+extra: raise ValueError(f'{name}: at must be a moment when the passing thing is visible')
    still = dict(a)
    spots, _ = measure(still, assets, project, at, m['box'], name, extra=extra, need=(n-1, n+extra))
    x = np.array([seen(a, project, min(i, n-1), [spots[i]])[0][0] for i in range(n+extra)])/W
    x = x[n:]
    step = np.median(np.diff(x))
    side = 'right' if step > 0 else 'left'       # the way it travels
    done = np.flatnonzero(x >= 1 if side == 'right' else x <= 0)
    if abs(step) < .012: raise ValueError(f'{name}: it moves too slowly to hide a cut')
    if not len(done): raise ValueError(f'{name}: it has not crossed the picture before the clip ends or 1.5 s pass')
    if (x[0] if side == 'right' else 1-x[0]) > .3: raise ValueError(f'{name}: at the end of the first shot it is already {x[0]:.0%} of the way across. End that shot earlier')
    x = x[:max(3, done[0]+1)]
    return dict(type='object', before=1, after=len(x), side=side, path=[round(float(v), 4) for v in np.clip(x, 0, 1)])


def resolve(plan_layers, assets, project):
    """Turn every request to follow something into keyframes, before the plan is checked and drawn."""
    d, by = plan_layers, {l['sceneId']: l for l in plan_layers['selects']}
    for l in d['selects']:
        if 'keep' in l: keep(l, assets, project)
    order, joins = [s['id'] for s in d['board']], []
    for j in d['joins']:
        i = order.index(j['sceneId']) if j.get('sceneId') in order else 0
        if j.get('type') not in ('match', 'object'):
            joins.append(j)
            continue
        if not i or not str(j.get('reason', '')).strip(): raise ValueError(f"{j.get('sceneId')}: this join needs a shot before it and a reason")
        a, b = by[order[i-1]], by[order[i]]
        if j['type'] == 'match': match(a, b, j, project, j['sceneId'])
        else: joins.append(dict(sceneId=j['sceneId'], reason=j['reason'], effect=j['keep'] if j.get('keep') else hide(a, assets, project, j, j['sceneId'])))
    d['joins'] = joins
    for k in ('type', 'motion', 'layout'):
        for l in d[k]:
            if 'follow' in l: stick(l, by[l['sceneId']], assets, project)
    return d
