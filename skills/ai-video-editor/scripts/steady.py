"""Steady a handheld shot and cut it to the film's frame, on a new copy. Originals are only read.

Two faults are handled together. Shake: the camera path is measured from the background and replaced by the
smoothest path that keeps the picture covered. Stutter: phones skip frames and converted copies repeat them, so
every film frame takes the nearest real frame and is moved to where the camera should have been at that moment.

The same step changes speed, because only here are the real frames known. An entry may carry speed, a list of
[source second, rate]. Slow parts never show a real frame twice, and fast parts blend the frames an open shutter would see.
"""
import hashlib, json, subprocess, wave
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
import numpy as np
from PIL import Image
from scipy.interpolate import PchipInterpolator
from scipy.ndimage import gaussian_filter, map_coordinates
from scipy.optimize import lsq_linear
import intake
from runtime_paths import ff

VERSION = 1
RAMP = 2      # raise when speed changes are made differently, so old ramp files are not reused
SMALL = (960, 540)
CALM = .3      # movements faster than this many per second are treated as shake
REPEAT = .15   # mean grey difference below this is the same frame shown again
ZOOMS = (1.04, 1.08, 1.12, 1.16, 1.2)
SPARE = 2      # extra frames at the end, for rounding


def name(entry):
    """The file name carries the settings, so different settings never share a file."""
    text = json.dumps(dict(entry, version=VERSION, **({'ramp': RAMP} if entry.get('speed') else {})), sort_keys=True)
    return f"{entry['sceneId']}-{hashlib.sha256(text.encode()).hexdigest()[:10]}.mp4"


def clock(speed, start, end):
    """Source seconds against film seconds for a shot with changing speed. Rates ease into each other."""
    s = np.arange(start, end+.0005, .0005)
    at, rate = zip(*sorted(speed))
    i = np.clip(np.searchsorted(at, s, 'right')-1, 0, max(0, len(at)-2))
    at, rate = np.array(at, float), np.log(np.array(rate, float))
    if len(at) == 1:
        r = np.full(len(s), rate[0])
    else:
        k = np.clip((s-at[i])/(at[i+1]-at[i]), 0, 1)
        r = rate[i]+(rate[i+1]-rate[i])*k*k*(3-2*k)
    slow = np.exp(-r)
    return s, np.concatenate([[0], np.cumsum((slow[1:]+slow[:-1])/2*np.diff(s))]), np.exp(r)


def source_at(entry, t):
    """The source second, counted from the shot's start, shown at film second t."""
    if not entry.get('speed'):
        return np.asarray(t, float)
    fastest = max(1, *(r for _, r in entry['speed']))
    s, film, _ = clock(entry['speed'], entry['start'], entry['start']+(np.max(t)+.2)*fastest)
    return np.interp(t, film, s)-entry['start']


def spread(use):
    """The closest choice of frames in which every film frame shows a new real frame."""
    d = use-np.arange(len(use))
    return np.arange(len(use))+(np.maximum.accumulate(d)+np.minimum.accumulate(d[::-1])[::-1])//2


def decode(p, start, seconds, size, pixels):
    ch = 3 if pixels == 'rgb24' else 1
    cmd = [str(ff), '-v', 'error', '-ss', f'{start:.4f}', '-t', f'{seconds:.4f}', '-i', str(p), '-an', '-vf', f'scale={size[0]}:{size[1]}:flags=area', '-pix_fmt', pixels, '-f', 'rawvideo', '-']
    run = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    n, ended = size[0]*size[1]*ch, False
    try:
        while len(b := run.stdout.read(n)) == n:
            a = np.frombuffer(b, np.uint8)
            yield a.reshape(size[1], size[0], 3) if ch == 3 else a.reshape(size[1], size[0])
        ended = True
    finally:
        if not ended:
            run.kill()  # the caller has all the frames it needs
        run.stdout.close()
        run.wait()
    if run.returncode:
        raise ValueError(f'Cannot read {p.name}')


def pyramid(f):
    out = [gaussian_filter(f.astype(np.float32), 1.2)]
    for _ in range(3):
        out.append(gaussian_filter(out[-1], 1)[::2, ::2])
    return out


def corners(f, grid, most=120):
    """The spots with the clearest detail. Plain sky or wall gives nothing to follow."""
    gy, gx = np.gradient(f)
    xx, yy, xy = (gaussian_filter(v, 5) for v in (gx*gx, gy*gy, gx*gy))
    weak = (xx+yy)/2-np.sqrt(((xx-yy)/2)**2+xy**2)
    v = weak[grid[:, 1].astype(int), grid[:, 0].astype(int)]
    return grid[np.argsort(-v)[:most]]


def track(a, b, points, half=10):
    """Follow points from one frame to the next, coarse to fine."""
    oy, ox = np.mgrid[-half:half+1, -half:half+1].reshape(2, -1)
    move = np.zeros_like(points)
    for level, rounds in ((3, 7), (2, 5), (1, 3), (0, 3)):
        A, B = a[level], b[level]
        gy, gx = np.gradient(A)
        p = points/2**level
        at = [p[:, 1, None]+oy, p[:, 0, None]+ox]
        take = lambda im, dx=0, dy=0: map_coordinates(im, [at[0]+dy, at[1]+dx], order=1, mode='nearest')
        T, X, Y = take(A), take(gx), take(gy)
        xx, yy, xy = (X*X).mean(1), (Y*Y).mean(1), (X*Y).mean(1)
        det = xx*yy-xy*xy+1e-3
        d = move/2**level
        for _ in range(rounds):
            e = T-take(B, d[:, :1], d[:, 1:])
            ex, ey = (e*X).mean(1), (e*Y).mean(1)
            d = d+np.clip(np.stack([(yy*ex-xy*ey)/det, (xx*ey-xy*ex)/det], 1), -4, 4)
        move = d*2**level
    weak = (xx+yy)/2-np.sqrt(((xx-yy)/2)**2+xy**2)
    good = (weak > .15) & (np.abs(e).mean(1) < 12) & (np.abs(move).max(1) < 200)
    return move, good


def similar(p, q):
    """Best shift, turn and scale from p to q, about the picture centre. Points are complex numbers."""
    mp, mq = p.mean(), q.mean()
    z = (np.conj(p-mp)*(q-mq)).sum()/max(1e-9, (np.abs(p-mp)**2).sum())
    return z, mq-z*mp


def camera(a, b, points, rng):
    """The movement most of the picture agrees on, so that people walking about do not steer it."""
    move, good = track(a, b, points)
    c = np.array(SMALL)/2
    p = (points[good]-c)@[1, 1j]
    q = (points[good]+move[good]-c)@[1, 1j]
    if len(p) < 3:
        return None
    best = None
    if len(p) < 12:
        # Too little detail for turn and scale. Use the shift most spots share.
        d = q-p
        near = np.abs(d[:, None]-d[None]) < 1.5
        best = near[near.sum(1).argmax()]
        t = d[best].mean()
        return (t.real, t.imag, 0, 0, best.mean()) if best.sum() >= max(3, .5*len(p)) else None
    for _ in range(150):
        i, j = rng.choice(len(p), 2, replace=False)
        if abs(p[i]-p[j]) < 120:
            continue
        z = (q[i]-q[j])/(p[i]-p[j])
        if abs(z-1) > .15:
            continue
        ok = np.abs(z*p+q[i]-z*p[i]-q) < 1.2
        if best is None or ok.sum() > best.sum():
            best = ok
    if best is None or best.sum() < max(7, .2*len(p)):
        return None
    for _ in range(3):
        z, t = similar(p[best], q[best])
        err = np.abs(z*p+t-q)
        best = err < 1
        if best.sum() < 6:
            return None
    return t.real, t.imag, np.angle(z), np.log(abs(z)), best.mean()


def path(frames, follow=True):
    """Camera path over the real frames, in small-picture pixels. Repeats are dropped."""
    kept, steps, last, before, lost = [], [], None, None, 0
    rng = np.random.default_rng(1)
    gx, gy = np.meshgrid(np.linspace(24, SMALL[0]-24, 34), np.linspace(24, SMALL[1]-24, 19))
    points = np.stack([gx.ravel(), gy.ravel()], 1)
    for i, f in enumerate(frames):
        if last is not None and np.abs(f[::2, ::2].astype(np.int16)-last[::2, ::2]).mean() < REPEAT:
            continue
        now = pyramid(f) if follow else f
        if before is not None and follow:
            s = camera(before, now, corners(before[0], points), rng)
            lost += s is None
            steps.append(s or (steps[-1][:4]+(0,) if steps else (0, 0, 0, 0, 0)))
        kept.append(i)
        last, before = f, now
    walk = np.vstack([np.zeros(4), np.cumsum([s[:4] for s in steps], axis=0)]) if steps else np.zeros((len(kept), 4))
    return np.array(kept), walk, dict(repeats=i+1-len(kept), lost=lost, agree=round(float(np.mean([s[4] for s in steps])), 2) if steps else 1)


def smoothest(content, wish, low, high, fps):
    """Window positions that move calmly over the scene, stay near the wished framing and never leave the picture."""
    n = len(content)
    if n < 4:
        return np.clip(wish, low, high)
    pull = (2*np.pi*CALM/fps)**2
    bend = np.diff(np.eye(n), 2, axis=0)
    A = np.vstack([bend, pull*np.eye(n)])
    # u is the window centre inside each frame. u minus content is its place in the scene, and that must bend little.
    b = np.concatenate([bend@content, pull*wish])
    return lsq_linear(A, b, (low, high), method='bvls' if n < 60 else 'trf', tol=1e-9).x


def real_frames(entry, kept, rate, fps):
    """The source second and the real frame for every film frame. No frames when a slow part would repeat pictures."""
    src = source_at(entry, np.arange(entry['frames']+SPARE)/fps)
    use = np.abs(kept[None]/rate-src[:, None]).argmin(1)
    if entry.get('speed'):
        slow = np.gradient(src)*fps < 1.05
        use = np.where(slow, spread(use), use)
        late = np.abs(kept[np.clip(use, 0, len(kept)-1)]/rate-src)
        if use.max() >= len(kept) or use.min() < 0 or late.max() > .04 or (np.diff(use) < 1).any(): return src, None
    return src, use


def too_slow(entry, kept, rate, fps):
    """Why a speed change cannot be made from these real frames, and what would work."""
    real = (len(kept)-1)/((kept[-1]-kept[0])/rate)
    said = f"{entry['file']} holds about {real:.0f} real frames a second here, so this speed change would repeat pictures."
    end = float(source_at(entry, entry['frames']/fps))+entry['start']
    for least in np.arange(.25, 1.001, .05):
        speed = [[at, max(r, round(float(least), 2))] for at, r in entry['speed']]
        n = round(float(clock(speed, entry['start'], end)[1][-1])*fps)
        if speed != entry['speed'] and real_frames(dict(entry, speed=speed, frames=n), kept, rate, fps)[1] is not None:
            return f'{said} It works with no speed below {least:.2f}'
    gaps = np.diff(kept)/rate
    i = int(gaps.argmax())
    if gaps[i] > max(.06, 2.5*float(np.median(gaps))):
        a, b = entry['start']+kept[i]/rate, entry['start']+kept[i+1]/rate
        return f'{said} The phone recorded nothing between {a:.2f} and {b:.2f} s of the clip. Start or end the shot clear of that, or play faster than 1.05 across it'
    return f'{said} No slower speed works here. Use normal speed for the whole shot, or another part of the clip'


def refused(src, entry, fps=30):
    """Why this shot's speed change cannot be made, or None. Quick, because the camera is not followed."""
    if not entry.get('speed'): return None
    top, bottom = map(int, json.loads(intake.ffprobe(src, '-select_streams', 'v:0', '-show_entries', 'stream=r_frame_rate', '-of', 'json'))['streams'][0]['r_frame_rate'].split('/'))
    kept = path(decode(src, entry['start'], float(source_at(entry, (entry['frames']+SPARE)/fps))+.1, SMALL, 'gray'), False)[0]
    if len(kept) < 2: return f"{entry['file']}: no moving picture here to change the speed of"
    return None if real_frames(entry, kept, top/bottom, fps)[1] is not None else too_slow(entry, kept, top/bottom, fps)


def frames_for(entry, size, kept, walk, rate, fps):
    """For every film frame: which real frame to use, and the window to cut from it."""
    n = entry['frames']+SPARE
    src, use = real_frames(entry, kept, rate, fps)
    if use is None: raise ValueError(too_slow(entry, kept, rate, fps))
    up = size[0]/SMALL[0]
    X, Y, turn, grow = (walk[use]*[up, up, 1, 1]).T
    calm = lambda v: v-lsq_smooth(v, fps)
    turn, grow = np.clip(calm(turn), -.05, .05), np.clip(calm(grow), -.05, .05)
    W, H = entry['size']
    pts = sorted(entry['focus'])
    at = lambda k: np.full(n, pts[0][k]) if len(pts) == 1 else PchipInterpolator([p[0] for p in pts], [p[k] for p in pts])(np.clip(entry['start']+src, pts[0][0], pts[-1][0]))
    wish = [at(1)*size[0], at(2)*size[1]]
    fit = max(W/size[0], H/size[1])
    if entry.get('hold'):
        # Speed only: leave the camera exactly as it was filmed.
        k = fit*max(entry['closer'], 1)
        ux, uy = (np.clip(w, s/2/k, z-s/2/k) for w, s, z in zip(wish, (W, H), size))
        return use, (1, k, ux, uy, np.zeros(n), np.zeros(n), [0, 0])
    tried = []
    for zoom in ZOOMS:
        k = fit*max(entry['closer'], 1)*zoom
        c, s = np.abs(np.cos(turn))*np.exp(grow), np.abs(np.sin(turn))*np.exp(grow)
        hx, hy = (W/2*c+H/2*s)/k+1, (H/2*c+W/2*s)/k+1
        if (2*hx >= size[0]).any() or (2*hy >= size[1]).any():
            continue
        ux = smoothest(X, wish[0], hx, size[0]-hx, fps)
        uy = smoothest(Y, wish[1], hy, size[1]-hy, fps)
        rough = [float(np.sqrt((np.diff(u-v, 2)**2).mean())*k) for u, v in ((ux, X), (uy, Y))]
        tried.append((zoom, k, ux, uy, turn, grow, rough))
    if not tried:
        raise ValueError('The picture is too small for this crop')
    # The least enlargement that is about as calm as the most.
    enough = max(.4, 1.2*min(max(x[-1]) for x in tried))
    return use, next(x for x in tried if max(x[-1]) <= enough)


def lsq_smooth(v, fps):
    n = len(v)
    bend = np.diff(np.eye(n), 2, axis=0)
    pull = (2*np.pi*CALM/fps)**4
    return np.linalg.solve(bend.T@bend+pull*np.eye(n), pull*v)


def shutter(entry, kept, use, rate, fps):
    """Which real frames make up each film frame, and the film moment each one belongs to.

    A few whole frames laid over each other look like double edges, so a fast part takes many moments. Each uses the
    nearest real frame, moved along the measured camera path to where it would have been.
    """
    n = len(use)
    if not entry.get('speed'):
        return [[(use[j], j)] for j in range(n)]
    fine = np.arange(-1, n+1, .05)
    src = source_at(entry, np.maximum(fine, 0)/fps)
    moment = np.interp(kept/rate, src, fine)
    out = []
    for j in range(n):
        seen = np.flatnonzero(np.abs(moment-j) <= .25)
        if len(seen) < 2:
            out.append([(use[j], j)])
        elif entry.get('hold'):
            out.append([(i, float(np.clip(moment[i], 0, n-1))) for i in seen])
        else:
            at = np.clip(j+np.linspace(-.25, .25, 12), 0, n-1)
            out.append([(int(np.abs(moment-m).argmin()), float(m)) for m in at])
    return out


# Averaging in roughly linear light keeps bright streaks bright. Tables, because this runs on millions of pixels.
TO_LIGHT = (np.arange(256, dtype=np.float32)/255)**2.2
FROM_LIGHT = (255*(np.arange(65536)/65535)**(1/2.2)).round().astype(np.uint8)


def blend(pictures):
    if len(pictures) == 1:
        return pictures[0].tobytes()
    total = sum(TO_LIGHT[np.asarray(p)] for p in pictures)
    return FROM_LIGHT[(total*(65535/len(pictures))).astype(np.uint16)].tobytes()


def make(src, out, entry, size, rate, fps=30):
    """Write one steadied, cropped shot without sound. Returns what was measured."""
    seconds = float(source_at(entry, (entry['frames']+SPARE)/fps))+.1
    kept, walk, notes = path(decode(src, entry['start'], seconds, SMALL, 'gray'), not entry.get('hold'))
    if len(kept) < 2 and entry['frames'] > 2:
        raise ValueError(f'No moving picture to steady in {src.name}')
    use, (zoom, k, ux, uy, turn, grow, rough) = frames_for(entry, size, kept, walk, rate, fps)
    W, H = entry['size']
    part = out.with_suffix('.part.mp4')
    cmd = [str(ff), '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(fps), '-i', '-', '-vf', 'scale=out_color_matrix=bt709:out_range=tv', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '14',
           '-threads', '3', '-g', '15', '-pix_fmt', 'yuv420p', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-colorspace', 'bt709', '-movflags', '+faststart', str(part)]
    enc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    parts, need, sums, j = shutter(entry, kept, use, rate, fps), {}, {}, 0
    for film, seen in enumerate(parts):
        for i, moment in seen:
            need.setdefault(int(kept[i]), []).append((film, moment))
    # How far each real frame sits from where the camera was at the wanted moment.
    fine = np.arange(-1, len(use)+1, .05)
    moments = np.interp(kept/rate, source_at(entry, np.maximum(fine, 0)/fps), fine)
    where = {int(kept[i]): walk[i, :2]*size[0]/SMALL[0] for i in range(len(kept))}
    half = (W/2/k+1, H/2/k+1)
    frames, last, crew = np.arange(len(use)), max(need), ThreadPoolExecutor(3)
    for i, f in enumerate(decode(src, entry['start'], seconds, size, 'rgb24')):
        if i not in need:
            continue
        im = Image.fromarray(f)
        for film, moment in need[i]:
            x, y, r, g = (np.interp(moment, frames, v) for v in (ux, uy, turn, grow))
            if len(parts[film]) > 1 and not entry.get('hold'):
                dx, dy = (where[i][c]-np.interp(moment, moments, walk[:, c])*size[0]/SMALL[0] for c in (0, 1))
                x, y = np.clip(x+dx, half[0], size[0]-half[0]), np.clip(y+dy, half[1], size[1]-half[1])
            c, s = np.cos(r)*np.exp(g)/k, np.sin(r)*np.exp(g)/k
            sums.setdefault(film, []).append(crew.submit(im.transform, (W, H), Image.AFFINE, (c, -s, x-c*W/2+s*H/2, s, c, y-s*W/2-c*H/2), Image.BICUBIC))
        # Keep a few film frames waiting so the crew can work side by side without filling memory.
        while j in sums and len(sums[j]) == len(parts[j]) and (len(sums) > 6 or i >= last):
            enc.stdin.write(blend([p.result() for p in sums.pop(j)]))
            j += 1
        if j == len(use):
            break
    crew.shutdown()
    enc.stdin.close()
    if enc.wait() or j != len(use):
        part.unlink(missing_ok=True)
        raise ValueError(f'Steadying failed for {src.name}')
    part.replace(out)
    before = [float(np.sqrt((np.diff(v, 2)**2).mean())*k*size[0]/SMALL[0]) for v in walk[use][:, :2].T]
    return dict(notes, zoom=zoom, shakeBefore=[round(v, 1) for v in before], shakeAfter=[round(v, 1) for v in rough])


def sound_name(entry):
    return name(entry).replace('.mp4', '.wav')


def sound(src, out, entry, fps=30):
    """Sound that follows a speed change. bend plays the clip's own sound at the changing speed, so pitch moves with it.
    air is a made rush of air that swells with the speed. both mixes them."""
    hz, n = 48000, round(entry['frames']/fps*48000)
    t = np.arange(n)/hz
    s = source_at(entry, t)
    r = np.gradient(s)*hz
    mixed = np.zeros((n, 2))
    if entry['sound'] in ('bend', 'both'):
        raw = subprocess.run([str(ff), '-v', 'error', '-ss', f"{entry['start']:.4f}", '-t', f'{s[-1]+.2:.4f}', '-i', str(src), '-vn', '-ac', '2', '-ar', str(hz), '-f', 's16le', '-'], capture_output=True).stdout
        own = np.frombuffer(raw, np.int16).reshape(-1, 2)/32768
        if len(own) < s[-1]*hz-hz/10:
            raise ValueError(f'{src.name} has no sound to bend. Use air or silent')
        # Playing faster lifts sounds above what can be heard, so remove those first, more as the speed grows.
        octave = np.clip(np.log2(r), 0, 3)
        spec, freq = np.fft.rfft(own, axis=0), np.fft.rfftfreq(len(own), 1/hz)
        for o in range(4):
            part = np.fft.irfft(spec*(1/(1+(freq/(20000/2**o))**12))[:, None], len(own), axis=0)
            share = np.clip(1-np.abs(octave-o), 0, 1)
            mixed += np.stack([np.interp(s*hz, np.arange(len(own)), part[:, c]) for c in (0, 1)], 1)*share[:, None]
        mixed *= np.clip(r, .01, None)[:, None]**-.5
    if entry['sound'] in ('air', 'both'):
        rng = np.random.default_rng(7)
        push = np.clip(np.log2(r), 0, 3)
        push = push/max(push.max(), .001)
        freq = np.fft.rfftfreq(n, 1/hz)
        for i, centre in enumerate((220, 480, 1000, 2100)):
            band = np.exp(-(np.log2(np.maximum(freq, 1)/centre)/.7)**2)
            noise = np.stack([np.fft.irfft(np.fft.rfft(rng.standard_normal(n))*band, n) for _ in (0, 1)], 1)
            mixed += noise/noise.std()*(.09*push**(1+.6*i))[:, None]
    edge = np.minimum(1, np.minimum(t, t[::-1])/.03)
    mixed *= edge[:, None]
    mixed *= min(1, .8/max(.001, np.abs(mixed).max()))
    with wave.open(str(out), 'wb') as w:
        w.setparams((2, 2, hz, 0, 'NONE', 'NONE'))
        w.writeframes((mixed*32767).astype('<i2').tobytes())
    return dict(sound=entry['sound'])


def ramps(plan):
    """A speed change must say what is heard. The clip's normal-speed sound under it would drift out of step."""
    for e in plan.get('steady', []):
        if not e.get('speed'):
            continue
        if any(not .2 <= r <= 8 for _, r in e['speed']) or len({a for a, _ in e['speed']}) < len(e['speed']):
            raise ValueError(f"{e['sceneId']}: speeds must be from 0.2 to 8 at different moments")
        if e.get('sound') not in ('bend', 'air', 'both', 'silent'):
            raise ValueError(f"{e['sceneId']}: a speed change needs a sound choice: bend, air, both or silent")
        if any(l['sceneId'] == e['sceneId'] and l['file'] == e['file'] for l in plan['decisions']['mix']):
            raise ValueError(f"{e['sceneId']}: the clip's normal sound would drift away from the changing picture. Use {sound_name(e)}")


def job_one(a):
    return make(*a)


def run(assets, folder, record, entries):
    """Make every steadied shot a plan asks for, or reuse it. Returns asset entries like those of the scan."""
    done = json.loads(record.read_text(encoding='utf8')) if record.exists() else {}
    todo = []
    for e in entries:
        n, m = name(e), assets.get(e['file'])
        if not m or m['kind'] != 'video':
            raise ValueError(f"Cannot steady {e['file']}")
        old = done.get(n)
        if old and old['source'] == m['sha256'] and (folder/n).is_file() and intake.digest(folder/n) == old['sha256']:
            continue
        v = json.loads(intake.ffprobe(folder/e['file'], '-select_streams', 'v:0', '-show_entries', 'stream=width,height,r_frame_rate', '-of', 'json'))['streams'][0]
        top, bottom = map(int, v['r_frame_rate'].split('/'))
        todo.append((n, m, (folder/e['file'], folder/n, e, (v['width'], v['height']), top/bottom)))
    if todo:
        with ProcessPoolExecutor(min(4, len(todo))) as pool:
            for (n, m, a), notes in zip(todo, pool.map(job_one, [t[2] for t in todo])):
                info = json.loads(intake.ffprobe(folder/n, '-show_streams', '-show_format', '-of', 'json'))
                done[n] = dict(kind='video', role='steadied', file=str(folder/n), sha256=intake.digest(folder/n), source=m['sha256'], streams=info['streams'], format=info['format'], notes=notes)
                intake.save(record, done)   # each finished shot is kept if the next one is interrupted
    out = {name(e): done[name(e)] for e in entries}
    for e in entries:
        if e.get('sound', 'silent') == 'silent':
            continue
        n, m = sound_name(e), assets[e['file']]
        old = done.get(n)
        if not (old and old['source'] == m['sha256'] and (folder/n).is_file() and intake.digest(folder/n) == old['sha256']):
            notes = sound(folder/e['file'], folder/n, e)
            info = json.loads(intake.ffprobe(folder/n, '-show_streams', '-show_format', '-of', 'json'))
            done[n] = dict(kind='audio', role='steadied', file=str(folder/n), sha256=intake.digest(folder/n), source=m['sha256'], streams=info['streams'], format=info['format'], notes=notes)
            intake.save(record, done)
        out[n] = done[n]
    return out
