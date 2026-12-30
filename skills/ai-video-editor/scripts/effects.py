"""Fit the cut effects to the shots they join, and draw them for the storyboard.

The plan names an effect and why. This measures the pictures on both sides and fills in direction, colour and
strength. It refuses an effect the footage does not support, so the fallback, a straight cut, is used instead.
Every effect sits around a straight cut: cut times never move and no spare footage is needed.
"""
import colorsys, hashlib, json, math, subprocess
from pathlib import Path
import numpy as np
from PIL import Image
from runtime_paths import ff
import steady

KINDS = ('flash', 'leak', 'whip', 'zoom', 'fade')
LENGTH = dict(flash=(2, 7), leak=(12, 16), whip=(6, 9), zoom=(8, 10), fade=(15, 15))  # frames before and after the cut, at 30 fps
CALLS = {'before', 'after', 'direction', 'aimOut', 'aimIn', 'side', 'strength'}
MOVES = .06   # picture widths per second below which the camera counts as still
STILL = {'.jpg', '.jpeg', '.png', '.webp'}


def dials(d):
    return next((x['dials'] for x in d['treatment'] if 'dials' in x), {})


def grab(layer, assets, project, at, wide=180):
    """Frames of a layer as the viewer sees them, small. at is a list of consecutive frames inside the shot."""
    import storyboard
    if (assets/layer['file']).suffix.lower() in STILL:
        return [storyboard.picture(layer, assets, project, f, wide) for f in at]
    step = layer.get('playbackRate', 1)
    t = (layer.get('sourceStartFrame', 0)+at[0]*step)/project['fps']
    raw = subprocess.run([str(ff), '-v', 'error', '-ss', f'{t:.4f}', '-i', str(assets/layer['file']), '-vf', f"setpts=PTS/{step},fps={project['fps']}", '-frames:v', str(len(at)), '-c:v', 'ppm', '-f', 'image2pipe', '-'], capture_output=True, check=True).stdout
    out, i = [], 0
    while i < len(raw):
        w, h = map(int, raw[i:i+30].split(b'\n')[1].split())
        head = len(b'P6\n%d %d\n255\n' % (w, h))
        out.append(storyboard.lay(Image.frombytes('RGB', (w, h), raw[i+head:i+head+w*h*3]), layer, project, at[len(out)], wide))
        i += head+w*h*3
    if not out:
        raise ValueError(f"No picture at {t:.2f} s in {layer['file']}")
    return out


def drift(frames):
    """How the picture moves, in frame widths per frame. Most of the picture has to agree."""
    small = [np.asarray(f.convert('L')) for f in frames]
    h, w = small[0].shape
    grid = np.stack(np.meshgrid(np.linspace(20, w-20, 18), np.linspace(20, h-20, 30)), -1).reshape(-1, 2)
    layers, steps = [steady.pyramid(f) for f in small], []
    for a, b in zip(layers, layers[1:]):
        points = steady.corners(a[0], grid)
        move, good = steady.track(a, b, points)
        if good.sum() >= 6:
            steps.append(np.median(move[good], 0)/w)
    return np.mean(steps, 0) if steps else np.zeros(2)


def turning(v):
    """Which way the camera turns when the picture moves by v."""
    return ('left' if v[0] > 0 else 'right') if abs(v[0]) >= abs(v[1]) else ('up' if v[1] > 0 else 'down')


def light(frames):
    return float(np.mean([np.asarray(f.convert('L'), float).mean()/255 for f in frames]))


def hexed(rgb):
    return '#'+''.join(f'{round(255*min(1, max(0, float(v)))):02x}' for v in rgb)


def warmth(frames):
    """Leak colours: warm light, tinted by the brightest part of these shots."""
    px = np.concatenate([np.asarray(f, float).reshape(-1, 3) for f in frames])/255
    lum = px.mean(1)
    px = px[(lum >= np.quantile(lum, .7)) & (px.min(1) < .97)]
    own = px.mean(0) if len(px) else np.ones(3)
    own = own/own.max()
    mixed = .6*np.array([1, .56, .26])+.4*own
    h, s, _ = colorsys.rgb_to_hsv(*(mixed/mixed.max()))
    return hexed(colorsys.hsv_to_rgb(h, max(.42, s), 1)), hexed(colorsys.hsv_to_rgb((h-.045) % 1, min(1, max(.42, s)+.22), .95))


def resolve(d, assets, project):
    """Joins with every measured value filled in. Overlap joins pass through untouched."""
    clips = {l['sceneId']: l for l in d['selects']}
    order = [s['id'] for s in d['board']]
    length = {s['id']: s['durationFrames'] for s in d['board']}
    dial = {k: 5 for k in ('energy', 'warmth', 'texture', 'motionIntensity')} | dials(d)
    out = []
    for n, j in enumerate(d['joins']):
        kind = j.get('type')
        if kind not in KINDS:
            out.append(j)
            continue
        i = order.index(j['sceneId'])
        name = f"{kind} into {j['sceneId']}"
        if i == 0:
            raise ValueError(f'{name}: the first shot has no cut before it')
        if not str(j.get('reason', '')).strip():
            raise ValueError(f'{name}: say why this cut needs an effect')
        unknown = set(j)-CALLS-{'sceneId', 'type', 'reason', 'fallback', 'keep'}
        if unknown:
            raise ValueError(f"{name}: unknown setting {', '.join(sorted(unknown))}")
        if kind in ('whip', 'zoom') and dial['motionIntensity'] <= 2 or kind == 'flash' and dial['energy'] <= 2:
            raise ValueError(f'{name}: the style dials ask for a calm film. Use a straight cut or change the dial')
        a, b = clips[order[i-1]], clips[j['sceneId']]
        na, nb = length[order[i-1]], length[j['sceneId']]
        scale = project['fps']/30
        e = dict(type=kind, before=j.get('before', round(LENGTH[kind][0]*scale)), after=j.get('after', round(LENGTH[kind][1]*scale)))
        if e['before'] > na or e['after'] > nb:
            raise ValueError(f'{name}: a shot is too short for this effect')
        if j.get('keep'):
            # A revision left this effect alone, so it stays as it was seen and is not measured again.
            if j['keep'].get('type') != kind or (j['keep']['before'], j['keep']['after']) != (e['before'], e['after']):
                raise ValueError(f'{name}: keep belongs to another effect')
            out.append(dict(sceneId=j['sceneId'], reason=j['reason'], effect=j['keep']))
            continue
        if kind == 'fade':       # nothing to measure
            out.append(dict(sceneId=j['sceneId'], reason=j['reason'], effect=e))
            continue
        look = round(.5*project['fps'])
        last = grab(a, assets, project, list(range(max(0, na-look), na)))
        first = grab(b, assets, project, list(range(0, min(look, nb))))
        bright = max(light(last[-2:]), light(first[:2]))
        if kind == 'flash':
            # Bright shots need little. Dark shots are lifted by a limited amount, so the flash never blinds.
            gain = round(min(.5, max(0, .88/max(bright, .01)-1)), 3)
            target = min(.9, bright+.35+.035*dial['energy'])
            shown = min(1, bright*(1+gain))
            e.update(level=round(min(.85, max(.15, (target-shown)/max(.05, 1-shown))), 3), gain=gain, color='#fff8ec')
        elif kind == 'leak':
            near = last[-3:]+first[:3]
            color, color2 = warmth(near)
            columns = np.mean([np.asarray(f.convert('L'), float).mean(0) for f in near], 0)
            half = len(columns)//2
            strength = j.get('strength', 1.05-.45*bright+.02*(dial['warmth']+dial['texture']-10))
            e.update(strength=round(min(1, max(.3, strength)), 3), side=j.get('side') or ('left' if columns[:half].mean() >= columns[half:].mean() else 'right'), seed=n+1, color=color, color2=color2)
        elif kind == 'whip':
            v, w = drift(last)*project['fps'], drift(first)*project['fps']
            moving = [x for x in (v, w) if np.abs(x).max() >= MOVES]
            if not moving:
                raise ValueError(f'{name}: the camera is still in both shots, so there is no movement to follow. Use a straight cut')
            ways = {turning(x) for x in moving}
            if len(ways) > 1:
                raise ValueError(f'{name}: the camera turns {turning(v)} and then {turning(w)}. Use a straight cut')
            way = ways.pop()
            if j.get('direction', way) != way:
                raise ValueError(f"{name}: the plan says {j['direction']} but the camera turns {way}")
            e.update(direction=way, distance=round(.7+.09*dial['motionIntensity'], 3), snap=3, blur=.85)
        else:
            for k in ('aimOut', 'aimIn'):
                p = j.get(k)
                if not (isinstance(p, list) and len(p) == 2 and all(.08 <= x <= .92 for x in p)):
                    raise ValueError(f'{name}: {k} must be the subject\'s place in the finished frame, as [across, down] from 0.08 to 0.92')
            e.update(aimOut=j['aimOut'], aimIn=j['aimIn'], scale=round(1.6+.16*dial['motionIntensity'], 3), snap=3, blur=1)
        out.append(dict(sceneId=j['sceneId'], reason=j['reason'], effect=e))
    return out


# The storyboard draws effects with the same arithmetic as engine/effects.jsx. Change both together.

WAYS = ('circle', 'curtain', 'edge')     # how the next shot opens through the last one


def opened(d, assets, folder, project):
    """Joins of the type open become a layer: the last picture stays a moment longer, and the next shot opens through it.
    Cut times never move. Where the clip has nothing left, its last frame is held. Returns the decisions and any new files."""
    if not any(j.get('type') == 'open' for j in d['joins']): return d, {}
    W, H, fps = project['width'], project['height'], project['fps']
    clips, order, tops, made = {l['sceneId']: l for l in d['selects']}, [s['id'] for s in d['board']], [], {}
    for j in d['joins']:
        if j.get('type') != 'open': continue
        i, name = order.index(j['sceneId']), f"open into {j['sceneId']}"
        if i == 0: raise ValueError(f'{name}: the first shot has no cut before it')
        if not str(j.get('reason', '')).strip(): raise ValueError(f'{name}: say why this cut needs an effect')
        if odd := set(j)-{'sceneId', 'type', 'reason', 'fallback', 'way', 'at', 'seconds'}: raise ValueError(f"{name}: unknown setting {', '.join(sorted(odd))}")
        way, at, long = j.get('way', 'circle'), j.get('at', [.5, .5]), j.get('seconds', max(.3, min(.7, .5*clips[j['sceneId']]['durationFrames']/fps)))
        if way not in WAYS: raise ValueError(f"{name}: way is one of {', '.join(WAYS)}")
        if not (isinstance(at, list) and len(at) == 2 and all(0 <= x <= 1 for x in at)): raise ValueError(f'{name}: at is a place in the finished frame, as [across, down] from 0 to 1')
        if not isinstance(long, (int, float)) or not .3 <= long <= 1.5: raise ValueError(f'{name}: an opening lasts 0.3 to 1.5 seconds')
        a, b, n = clips[order[i-1]], clips[j['sceneId']], round(long*fps)
        run = a.get('sourceStartFrame', 0)+a['durationFrames']*a.get('playbackRate', 1)
        if a['file'] == b['file'] and assets[a['file']]['kind'] != 'still' and abs(b.get('sourceStartFrame', 0)-run) < fps/2: raise ValueError(f'{name}: the same clip runs on here, so both pictures are alike and nothing would be seen to open')
        if n > b['durationFrames']*.6: raise ValueError(f'{name}: the shot after it is too short to open slowly. Use a straight cut')
        k = a.get('keyframes', {})
        if a.get('backdrop') or a.get('mask') or any(p in k for p in ('tiltX', 'tiltY', 'blur')): raise ValueError(f'{name}: a leaning, blurred, masked or floating picture cannot be held over the cut')
        last = lambda p, v: k[p][-1]['value'] if k.get(p) else a.get(p, v)
        layer = dict(id='open-'+j['sceneId'], sceneId=j['sceneId'], startFrame=b['startFrame'], durationFrames=n, x=last('x', 0), y=last('y', 0), width=W, height=H, objectFit=a.get('objectFit', 'cover'))
        for p in ('scale', 'rotate'):
            if k.get(p): layer.setdefault('keyframes', {})[p] = [dict(frame=0, value=k[p][-1]['value'])]
        if a.get('filter'): layer['filter'] = a['filter']
        m, rate = assets[a['file']], a.get('playbackRate', 1)
        if m['kind'] == 'still': layer['file'] = a['file']
        else:
            v = next(s for s in m['streams'] if s['codec_type'] == 'video')
            after = a.get('sourceStartFrame', 0)+a['durationFrames']*rate
            if rate == 1 and after+n <= float(v.get('duration', m['format'].get('duration')))*fps-2: layer.update(file=a['file'], sourceStartFrame=round(after))
            else:
                at_ = (after-1)/fps
                f = 'last-'+hashlib.sha256(f"{m['sha256']} {at_:.4f}".encode()).hexdigest()[:12]+'.png'
                if not (folder/f).is_file():
                    r = subprocess.run([str(ff), '-v', 'error', '-y', '-ss', f'{max(0, at_-.5/fps):.4f}', '-i', str(folder/a['file']), '-frames:v', '1', str(folder/f)], capture_output=True, text=True)
                    if r.returncode or not (folder/f).is_file(): raise ValueError(f"{name}: the last frame of {a['file']} could not be read")
                made[f] = dict(kind='still', role='held frame', file=str(folder/f), sha256=hashlib.sha256((folder/f).read_bytes()).hexdigest(), streams=[], format={})
                layer['file'] = f
        px, py = at[0]*W, at[1]*H
        grow = [dict(frame=0, value=.001), dict(frame=n-1, value=1, easing='gentleIn')]
        if way == 'circle': layer['mask'] = dict(kind='circle', x=px, y=py, r=math.ceil(max(math.dist((px, py), c) for c in ((0, 0), (W, 0), (0, H), (W, H))))+4, invert=True, keyframes=dict(scale=grow))
        elif way == 'curtain': layer['mask'] = dict(kind='box', x=px, y=H/2, width=2*max(px, W-px)+8, height=4000*H, invert=True, keyframes=dict(scale=grow))
        else: layer['mask'] = dict(kind='box', x=-W, y=H/2, width=2*W, height=2*H, feather=30, invert=True, keyframes=dict(x=[dict(frame=0, value=-60), dict(frame=n-1, value=W+80, easing='easeInOut')]))
        tops.append(layer)
    return dict(d, layout=tops+d['layout'], joins=[j for j in d['joins'] if j.get('type') != 'open']), made


def place(e, t, out):
    p = np.clip((t+e['before'])/e['before'] if out else 1-t/e['after'], 0, 1)
    k = p**e['snap']
    if e['type'] == 'whip':
        dx, dy = dict(right=(-1, 0), left=(1, 0), down=(0, -1), up=(0, 1))[e['direction']]
        d = (1 if out else -1)*e['distance']*k
        return np.array([.5, .5]), np.array([.5+dx*d, .5+dy*d]), 1
    a, b = np.array(e['aimOut'], float), np.array(e['aimIn'], float)
    return (a, a+(b-a)*k, e['scale']**k) if out else (b, b, e['scale']**(-.2*k))


def chance(n):
    v = np.sin(n*12.9898)*43758.5453
    return v-np.floor(v)


def lit(e, k):
    """How much of the picture is left k frames from the cut of a fade. The frames beside the cut are black."""
    return float(np.clip((-k-1)/e['before'] if k < 0 else k/e['after'], 0, 1))


def edges(project, frame):
    """The same for the fade that opens the film and the one that ends it."""
    a, b, n = project.get('fadeIn'), project.get('fadeOut'), project['durationFrames']
    return min(1, frame/a if a else 1, (n-1-frame)/b if b else 1)


def shade(t):
    """How light every film frame is meant to be, 0 for black, so a planned fade is not taken for a missing picture."""
    import storyboard
    n = t['project']['durationFrames']
    out = np.array([edges(t['project'], f) for f in range(n)], float)
    for s in t['scenes']:
        e = s.get('cutEffect')
        if e and e['type'] == 'fade':
            for k in range(-e['before'], e['after']): out[s['startFrame']+k] *= lit(e, k)
    layers = [l for tr in t['tracks'] if tr['kind'] == 'visual' for l in tr['layers']]
    if not any(l.get('keyframes', {}).get('brightness') for l in layers): return out
    own = np.full(n, -1.)
    for l in layers:
        a, keys = l['startFrame'], l.get('keyframes', {}).get('brightness')
        for f in range(l['durationFrames']): own[a+f] = max(own[a+f], min(1, storyboard.value(keys, f, 1)))
    return out*np.where(own < 0, 1, own)


def draw(im, e, k):
    """One film frame of an effect, k frames from the cut."""
    px = np.asarray(im, np.float32)/255
    if e['type'] == 'fade': return Image.fromarray((px*lit(e, k)*255).round().astype(np.uint8))
    h, w = px.shape[:2]
    y, x = np.mgrid[:h, :w]
    if e['type'] in ('whip', 'zoom'):
        end = min(0, k+e['blur']) if k < 0 else min(e['after'], k+e['blur'])
        (aim, a, za), (_, b, zb) = place(e, k, k < 0), place(e, end, k < 0)
        total = np.zeros_like(px)
        for i in range(24):
            q = (i+.5)/24
            p, z = a+(b-a)*q, za+(zb-za)*q
            u = (aim[0]+((x+.5)/w-p[0])/z)*w-.5
            v = (aim[1]+((y+.5)/h-p[1])/z)*h-.5
            fold = lambda c, n: np.abs((c+.5+n) % (2*n)-n).clip(.5, n-.5)-.5
            total += px[fold(v, h).round().astype(int), fold(u, w).round().astype(int)]**2.2
        px = (total/24)**(1/2.2)
    elif e['type'] == 'flash':
        s = ((k+e['before']+1)/(e['before']+1))**2 if k < 0 else max(0, 1-k/e['after'])**2
        colour = np.array([int(e['color'][i:i+2], 16) for i in (1, 3, 5)])/255
        px = np.minimum(1, px*(1+e['gain']*s))
        px = px+(colour-px)*e['level']*s
    else:
        amount = np.cos(np.pi/2*min(1, abs(k/(e['before']+1) if k < 0 else k/e['after'])))**2*e['strength']
        wash = .62*np.array([int(e['color'][q:q+2], 16) for q in (1, 3, 5)])/255
        run, glow = (k+e['before'])/(e['before']+e['after']), np.zeros_like(px)+wash
        for i in range(3):
            along, across = -.35+1.5*run+(chance(e['seed']+i)-.5)*.35, .15+.7*chance(e['seed']+10+i)
            cx, cy = dict(left=(along, across), right=(1-along, across), top=(across, along), bottom=(across, 1-along))[e['side']]
            r = np.hypot(x-cx*w, y-cy*h)/((.95+.45*chance(e['seed']+20+i))*max(w, h)/2)
            alpha = np.interp(r, [0, .22, .45, .7, 1], [1, .847, .502, .188, 0])[..., None]
            c = e['color2' if i == 1 else 'color']
            glow = 1-(1-glow)*(1-alpha*np.array([int(c[q:q+2], 16) for q in (1, 3, 5)])/255)
        px = 1-(1-px)*(1-glow*amount)
    return Image.fromarray((px*255).clip(0, 255).round().astype(np.uint8))


def uncovered(e, k, size):
    """Where the next shot already shows, k frames after a cut hidden by something passing. Same edge as Passing in engine/index.jsx."""
    x = (np.arange(size[0])+.5)/size[0]
    v = np.clip((x-e['path'][min(k, len(e['path'])-1)]+.015)/.03, 0, 1)
    if e['side'] == 'right': v = 1-v
    return Image.fromarray(np.repeat((v*255).round().astype(np.uint8)[None], size[1], 0))


def words(e, fps):
    """The effect in plain language, for the storyboard."""
    t = f"{(e['before']+e['after'])/fps:.2f} s"
    return dict(flash=lambda: f"Flash cut, {t}, {e['level']:.0%} at its brightest",
                leak=lambda: f"Light leak from the {e['side']}, {t}, coloured from these shots",
                whip=lambda: f"Whip pan {e['direction']}, {t}, the way the camera already turns",
                zoom=lambda: f"Zoom-through, {t}, from subject to subject",
                fade=lambda: f"Fade through black, {t}",
                object=lambda: f"Hidden cut, {e['after']/fps:.2f} s, behind something passing to the {e['side']}")[e['type']]()
