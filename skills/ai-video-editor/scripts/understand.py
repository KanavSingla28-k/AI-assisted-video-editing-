"""Measure footage so that moments can be chosen by looking in the right places.

Writes signals.json plus timestamped sheets. It measures and suggests. It does not judge meaning.
Camera movement is fitted from a grid of picture blocks. Blocks that disagree with it are subject movement.
"""
import argparse, json, subprocess, sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
from scipy import fft, ndimage as nd
from scipy.signal import find_peaks
from runtime_paths import ff
import intake

VERSION = 3
RATE = 15
BLOCK = 60
ALIKE = .75


def read(p, size):
    """Small upright colour frames at RATE. Graphics card decoding when it works, otherwise the processor."""
    w, h = size
    for hw, down in ((['-hwaccel', 'cuda', '-hwaccel_output_format', 'cuda'], 'hwdownload,format=nv12,'), ([], '')):
        r = subprocess.run([str(ff), '-v', 'error', *hw, '-i', str(p), '-an', '-vf', f'fps={RATE},{down}scale={w}:{h}:flags=area,format=rgb24',
                            '-f', 'rawvideo', '-'], capture_output=True)
        if r.returncode == 0 and r.stdout:
            return np.frombuffer(r.stdout, np.uint8).reshape(-1, h, w, 3)
    raise ValueError(f'Cannot decode {p.name}: {r.stderr[-200:]}')


def fit(size, short):
    w, h = size
    k = short/min(w, h)
    return round(w*k/2)*2, round(h*k/2)*2


def movement(frames):
    """Per frame pair: camera shift and zoom, plus the blocks that move on their own."""
    n, h, w = frames.shape
    ys = np.linspace(0, h-BLOCK, max(3, round(h/45))).astype(int)
    xs = np.linspace(0, w-BLOCK, max(3, round(w/45))).astype(int)
    grid = [(y, x) for y in ys for x in xs]
    cy = np.array([y+BLOCK/2-h/2 for y, _ in grid])
    cx = np.array([x+BLOCK/2-w/2 for _, x in grid])
    win = np.outer(np.hanning(BLOCK), np.hanning(BLOCK)).astype(np.float32)
    cut = lambda f: np.stack([f[y:y+BLOCK, x:x+BLOCK] for y, x in grid]).astype(np.float32)
    prev = cut(frames[0])
    rows = []
    for f in frames[1:]:
        cur = cut(f)
        a, b = [(z-z.mean((1, 2), keepdims=True))*win for z in (prev, cur)]
        texture = np.minimum(a.std((1, 2)), b.std((1, 2)))
        c = fft.rfft2(b)*np.conj(fft.rfft2(a))
        r = np.fft.fftshift(fft.irfft2(c/(np.abs(c)+1e-3*np.abs(c).max((1, 2), keepdims=True)+1e-9), s=(BLOCK, BLOCK)), axes=(1, 2))
        r = nd.gaussian_filter(r, (0, .7, .7))
        i = r.reshape(len(grid), -1).argmax(1)
        py, px = np.unravel_index(i, (BLOCK, BLOCK))
        dy, dx = (py-BLOCK//2).astype(float), (px-BLOCK//2).astype(float)
        k = np.flatnonzero((py > 0) & (py < BLOCK-1) & (px > 0) & (px < BLOCK-1))
        y, x, c0 = py[k], px[k], r[k, py[k], px[k]]  # parabola through the peak gives a fraction of a pixel
        up, down, left, right = r[k, y-1, x], r[k, y+1, x], r[k, y, x-1], r[k, y, x+1]
        dy[k] += .5*(up-down)/(up-2*c0+down-1e-9)
        dx[k] += .5*(left-right)/(left-2*c0+right-1e-9)
        good = texture > 2.5
        W = good.astype(float)
        z = tx = ty = 0.
        if good.sum() >= 4:
            tx, ty = np.median(dx[good]), np.median(dy[good])
            for _ in range(8):  # shift and zoom, trusting blocks that agree
                err = np.hypot(dx-tx-z*cx, dy-ty-z*cy)
                W = good/(1+(err/.6)**2)
                s = W.sum()+1e-9
                mx, my, ux, uy = [(W*v).sum()/s for v in (cx, cy, dx, dy)]
                z = (W*((cx-mx)*(dx-ux)+(cy-my)*(dy-uy))).sum()/((W*((cx-mx)**2+(cy-my)**2)).sum()+1e-9)
                tx, ty = ux-z*mx, uy-z*my
        fx, fy = tx+z*cx, ty+z*cy
        size = np.hypot(fx, fy)
        err = np.where(good, np.hypot(dx-fx, dy-fy), 0)
        # Near objects slide further along the camera's own flow. That is depth, not action,
        # so when the camera moves only disagreement across or against the flow counts.
        across = np.abs(dx*fy-dy*fx)/(size+1e-9)
        along = (dx*fx+dy*fy)/(size+1e-9)
        odd = np.where(size > .5, np.maximum(across, -along), err)
        own = good & (odd > 1.2+.25*size) & (err < BLOCK*.4)
        lone = nd.convolve(own.reshape(len(ys), len(xs)).astype(int), np.ones((3, 3), int), mode='constant').ravel() < 2
        own &= ~lone  # one stray block is noise
        agree = float((good & (err < 1.2+.25*size)).sum()/max(1, good.sum()))
        where = [float((cx[own].mean()+w/2)/w), float((cy[own].mean()+h/2)/h)] if own.any() else None
        rows.append((tx/w*100, ty/h*100, z*100, float(own.mean()), where, agree))
        prev = cur
    return rows


def leftover(frames, rows):
    """How strongly one area differs after the previous picture is moved by the camera fit. Around 2 is ordinary."""
    h, w = frames.shape[1:]
    yy, xx = np.mgrid[:h, :w].astype(np.float32)
    soft = [nd.gaussian_filter(f.astype(np.float32), 1) for f in frames]
    out = []
    for a, b, (tx, ty, z, *_) in zip(soft, soft[1:], rows):
        tx, ty, z = tx/100*w, ty/100*h, z/100
        m = nd.map_coordinates(a, [yy-ty-z*(yy-h/2), xx-tx-z*(xx-w/2)], order=1, mode='nearest')
        gy, gx = np.gradient(b)
        e = nd.uniform_filter(np.abs(b-b.mean()-m+m.mean())/(6+np.hypot(gx, gy)*2), 15)[8:-8:8, 8:-8:8]
        out.append(np.percentile(e, 95)/(np.median(e)+1e-6))
    return np.minimum(out, 12)


def spans(mask, least):
    lab, n = nd.label(mask)
    return [(int(s[0].start), int(s[0].stop)) for s in nd.find_objects(lab) if s[0].stop-s[0].start >= least]


def voice(p):
    """Possible speech: sound standing out of the background across the voice band, lasting longer than a knock.

    A hint only. Laughter, music and traffic can look the same.
    """
    raw = subprocess.run([str(ff), '-v', 'error', '-i', str(p), '-vn', '-ac', '1', '-ar', '16000', '-f', 's16le', '-'], capture_output=True).stdout
    x = np.frombuffer(raw, np.int16).astype(np.float32)/32768
    if len(x) < 16000:
        return None
    hop, size = 160, 512
    F = np.abs(np.fft.rfft(np.lib.stride_tricks.sliding_window_view(np.pad(x, (0, size)), size)[::hop]*np.hanning(size), axis=1))**2
    level = 10*np.log10(F.sum(1)/size+1e-9)
    db = 10*np.log10(nd.gaussian_filter(F, (1.5, 0))+1e-9)
    f = np.fft.rfftfreq(size, 1/16000)
    band = (f > 500) & (f < 3600)
    over = db[:, band]-np.percentile(db[20:], 30, axis=0)[band]
    share = (over > 6).mean(1)
    # Words come in bursts. A lone knock is much shorter, wind and traffic hardly change.
    core = nd.binary_opening(share > .3, np.ones(9))
    joined = nd.binary_closing(np.pad(core, 60), np.ones(55))[60:-60]
    talk = [(a, b) for a, b in spans(joined, 25) if core[a:b].sum() >= 14]
    return dict(level=level, talk=talk)


def analyse(job):
    p, out = Path(job[0]), Path(job[1])
    facts = intake.describe(p)
    size = facts['size']
    small = fit(size, 180)
    colour = read(p, small)
    frames = np.stack([np.asarray(Image.fromarray(f).convert('L')) for f in colour])
    if len(frames) < 8:  # too short to measure, still worth looking at
        frames, colour = [np.concatenate([a, np.repeat(a[-1:], 8, 0)])[:8] for a in (frames, colour)]
    n = len(frames)
    mv = movement(frames)
    pan, tilt, zoom, own, agree = [np.array([r[i] for r in mv]) for i in (0, 1, 2, 3, 5)]
    where = [r[4] for r in mv]
    sm = lambda a, s=4: nd.gaussian_filter1d(a, s, mode='nearest')
    steady = np.hypot(sm(pan), sm(tilt))*RATE  # percent of the frame per second
    shake = np.sqrt(sm((pan-sm(pan))**2+(tilt-sm(tilt))**2, 6))*RATE
    wide = [nd.laplace(nd.gaussian_filter(f.astype(np.float32), .7)).std() for f in frames]
    sharp = np.array(wide)/(np.percentile(wide, 90)+1e-6)
    light = frames.reshape(n, -1).mean(1)
    clipped = (frames.reshape(n, -1) > 250).mean(1)
    subject = sm(own, 2)
    jump = np.array([np.abs(np.sort(a.ravel()[::7].astype(int))-np.sort(b.ravel()[::7].astype(int))).mean() for a, b in zip(frames, frames[1:])])

    T = lambda i: round(float(i/RATE), 2)
    camera = []
    moving = steady > 4
    x, y = sm(pan, 5), sm(tilt, 5)
    # Content moving left means the camera turned right.
    way = np.where(np.abs(x) > np.abs(y), np.where(x < 0, 1, 2), np.where(y < 0, 3, 4))*moving
    for k, name in enumerate(['right', 'left', 'down', 'up'], 1):
        for a, b in spans(way == k, 5):
            camera.append(dict(start=T(a), end=T(b), move='turns '+name, speed=round(float(steady[a:b].mean()), 1)))
    for a, b in spans(sm(zoom, 5)*RATE > 2.5, 8):
        camera.append(dict(start=T(a), end=T(b), move='moves forward', speed=round(float(zoom[a:b].mean()*RATE), 1)))
    for a, b in spans(sm(zoom, 5)*RATE < -2.5, 8):
        camera.append(dict(start=T(a), end=T(b), move='moves back', speed=round(float(-zoom[a:b].mean()*RATE), 1)))
    for a, b in spans(~moving & (np.abs(sm(zoom, 5))*RATE <= 2.5), 10):
        camera.append(dict(start=T(a), end=T(b), move='holds still', speed=round(float(steady[a:b].mean()), 1)))
    camera.sort(key=lambda c: c['start'])

    # Threshold set on 22 hand-labelled phone clips.
    trusted = sm(leftover(frames, mv), 2)+15*subject
    floor = np.median(trusted)
    pk, _ = find_peaks(np.pad(trusted, 1), height=4, distance=10, prominence=.5)
    pk = pk-1
    actions = []
    for i in sorted(pk, key=lambda i: -trusted[i])[:6]:
        half = floor+(trusted[i]-floor)*.35
        a = b = i
        while a > 0 and trusted[a-1] > half: a -= 1
        while b < len(trusted)-1 and trusted[b+1] > half: b += 1
        spot = next((where[k] for k in (i, i-1, min(i+1, len(where)-1)) if where[k]), None)
        actions.append(dict(prepare=T(max(0, a-3)), peak=T(i), finish=T(min(n-1, b+3)), strength=round(float(trusted[i]), 1),
                            where=[round(v, 2) for v in spot] if spot else None))
    actions.sort(key=lambda a: a['peak'])
    cuts = [T(i+1) for i in np.flatnonzero(jump > 22)]

    v, sounds = voice(p) if facts['audio'] else None, None
    if v:
        loud, _ = find_peaks(nd.uniform_filter1d(v['level'], 10), prominence=12, distance=50)
        sounds = dict(possibleVoice=[[round(a/100, 2), round(b/100, 2)] for a, b in v['talk']],
                      suddenSounds=[round(i/100, 2) for i in loud][:8], medianLevelDb=round(float(np.median(v['level'])), 1))

    # Sheet: regular samples, plus the measured action peaks marked in yellow.
    step = min(1, max(.5, facts['seconds']/11))  # never more than a second unseen
    times = sorted({round(float(t), 2) for t in np.arange(.1, facts['seconds']-.05, step)} | {a['peak'] for a in actions})
    tw, th = small
    pics = colour
    cols = min(4 if tw > th else 8, len(times))
    sheet = Image.new('RGB', (cols*(tw+4), -(-len(times)//cols)*(th+16)), '#111')
    d = ImageDraw.Draw(sheet)
    peaks = {a['peak'] for a in actions}
    for i, t in enumerate(times):
        x, y = i % cols*(tw+4), i//cols*(th+16)
        sheet.paste(Image.fromarray(pics[min(len(pics)-1, round(t*RATE))]), (x, y))
        d.text((x+3, y+th+2), f'{p.stem[-6:]}  {t:.2f}s'+('  ACTION' if t in peaks else ''), fill='#ffd23f' if t in peaks else 'white')
    sheet.save(out/(p.stem+'.jpg'), quality=88)
    thumbs = [np.asarray(Image.fromarray(pics[k]).resize((32, 32), Image.BILINEAR).convert('L'), np.float32) for k in range(0, len(pics), RATE)]
    result = dict(file=p.name, seconds=facts['seconds'], size=size, sheet=p.stem+'.jpg', camera=camera, actions=actions, sceneCuts=cuts,
                  quality=dict(shake=round(float(np.median(shake)), 1), worstShake=round(float(np.percentile(shake, 95)), 1),
                               light=round(float(light.mean()/255), 2), clipped=round(float(clipped.mean()), 3),
                               softest=T(int(np.argmin(sm(sharp, 3)))), softestVsBest=round(float(sm(sharp, 3).min()), 2), fitAgreement=round(float(np.median(agree)), 2)),
                  sound=sounds,
                  curve=dict(everySeconds=.2, camera=[round(float(a), 1) for a in steady[::3]], subject=[round(float(a), 1) for a in trusted[::3]], sharp=[round(float(a), 2) for a in sharp[::3]]))
    return result, thumbs


def alike(items):
    """Pairs of clips that show nearly the same view at some point, allowing a small shift."""
    pairs = []

    def shape(a):
        a = (a-nd.gaussian_filter(a, 4))*np.outer(np.hanning(32), np.hanning(32))
        return np.fft.fft2(a/(np.linalg.norm(a)+1e-6))
    F = [np.stack([shape(a) for a in t]) for _, t in items]
    for i in range(len(items)):
        for j in range(i):
            c = np.fft.ifft2(F[j][:, None]*np.conj(F[i][None])).real
            near = c[:, :, [-5, -4, -3, -2, -1, 0, 1, 2, 3, 4, 5]][:, :, :, [-5, -4, -3, -2, -1, 0, 1, 2, 3, 4, 5]].max((2, 3))
            x, y = np.unravel_index(near.argmax(), near.shape)
            if near[x, y] > ALIKE:
                pairs.append(dict(clips=[items[j][0]['file'], items[i][0]['file']], atSeconds=[int(x), int(y)], likeness=round(float(near[x, y]), 2)))
    return sorted(pairs, key=lambda p: -p['likeness'])


def run(media, out, workers=4):
    media, out = Path(media), Path(out)
    out.mkdir(parents=True, exist_ok=True)
    clips = [p for p in sorted(media.iterdir() if media.is_dir() else [media]) if p.suffix.lower() in intake.VIDEO]
    key = dict(version=VERSION, media={p.name: intake.digest(p) for p in clips})
    done = out/'signals.json'
    if done.exists():
        saved = json.loads(done.read_text(encoding='utf8'))
        if saved['key'] == key and all((out/c['sheet']).exists() for c in saved['clips']):
            return saved
    if len(clips) > 1:
        with ProcessPoolExecutor(min(workers, len(clips))) as pool:
            items = list(pool.map(analyse, [(str(p), str(out)) for p in clips]))
    else:
        items = [analyse((str(p), str(out))) for p in clips]
    data = dict(key=key, clips=[r for r, _ in items], alike=alike(items), totalSeconds=round(sum(r['seconds'] for r, _ in items), 1),
                note='Measured hints. Meaning, emotion and voice content are unknown until someone looks and listens.')
    intake.save(done, data)
    return data


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('media', type=Path)
    ap.add_argument('--out', type=Path, required=True)
    a = ap.parse_args()
    d = run(a.media, a.out)
    for c in d['clips']:
        cam = ', '.join(f"{m['move']} {m['start']}-{m['end']}" for m in c['camera'])
        print(c['file'], c['seconds'], '| camera:', cam, '| actions:', [x['peak'] for x in c['actions']], '| voice?', (c['sound'] or {}).get('possibleVoice'))
    print('alike:', [(p['clips'], p['likeness']) for p in d['alike']])
