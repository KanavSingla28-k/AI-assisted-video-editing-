"""Quality gates 1 and 2 for a rendered film.

Gate 1 measures the whole file. Gate 2 draws every frame around every join, measures what it can, and lists what a
person or Claude still has to look at. A serious defect blocks approval. Nothing here judges taste or listens.
"""
import json, math, subprocess
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
from scipy.signal import resample_poly
import effects, voice
from runtime_paths import ff

WIDE = 180


def read(path, size):
    """Every frame, small, as RGB."""
    n = size[0]*size[1]*3
    run = subprocess.Popen([str(ff), '-v', 'error', '-i', str(path), '-an', '-vf', f'scale={size[0]}:{size[1]}:flags=area', '-pix_fmt', 'rgb24', '-f', 'rawvideo', '-'], stdout=subprocess.PIPE)
    out = []
    while len(b := run.stdout.read(n)) == n:
        out.append(np.frombuffer(b, np.uint8).reshape(size[1], size[0], 3))
    if run.wait():
        raise ValueError(f'Cannot decode {path.name}')
    return np.stack(out)


def defect(frame, fps, severity, what, cause, fix, stage):
    return dict(frame=int(frame), time=round(frame/fps, 2), severity=severity, what=what, cause=cause, fix=fix, stage=stage)


def runs(mask):
    edge = np.flatnonzero(np.diff(np.concatenate([[0], mask.astype(int), [0]])))
    return list(zip(edge[::2], edge[1::2]))


def flashes(frames, fps):
    """Most flashes a quarter of the picture shows inside one second, and where. Up and back down is one flash."""
    n, h, w = frames.shape[:3]
    light = np.where(frames <= 10, frames/3294.6, ((frames/255+.055)/1.055)**2.4).astype(np.float32)@np.array([.2126, .7152, .0722], np.float32)
    # Areas, not pixels: small bright things moving past are not flashes.
    rows, cols = np.linspace(0, h, 11).astype(int), np.linspace(0, w, 7).astype(int)
    lum = np.stack([light[:, a:b, c:d].mean((1, 2)) for a, b in zip(rows, rows[1:]) for c, d in zip(cols, cols[1:])], 1)
    # The published limit: a change of at least 0.1 of full light with the darker side below 0.8.
    way, top, low, turns = np.zeros(lum.shape[1]), lum[0].copy(), lum[0].copy(), np.zeros(lum.shape, int)
    for f, now in enumerate(lum):
        top, low = np.maximum(top, now), np.minimum(low, now)
        up, down = (now-low >= .1) & (low < .8), (top-now >= .1) & (now < .8)
        turns[f] = (up & (way != 1)) | (down & (way != -1))
        way = np.where(up, 1, np.where(down, -1, way))
        top, low = np.where(up | down, now, top), np.where(up | down, now, low)
    total = np.concatenate([np.zeros((1, lum.shape[1]), int), np.cumsum(turns, 0)])
    inside = total[np.minimum(np.arange(n)+fps, n)]-total[:n]
    seen = np.sort(inside//2, 1)[:, -max(1, round(lum.shape[1]/4))]
    return int(seen.max()), int(seen.argmax())


def joins(t):
    """Every cut, overlap and effect as (name, first frame, cut frame, last frame, kind)."""
    out = []
    for s in t['scenes'][1:]:
        c, e, o = s['startFrame'], s.get('cutEffect'), s.get('transitionIn')
        if e:
            out.append((s['id'], c-e['before'], c, c+e['after'], e['type']))
        elif o:
            out.append((s['id'], c, c+o['overlapFrames']//2, c+o['overlapFrames'], o['type']))
        else:
            out.append((s['id'], c, c, c, 'cut'))
    return out


def covered(path, t, count):
    """Frames in which solid still pictures laid over the clip fill the whole screen. The clip below cannot be seen, so standing still is the plan."""
    p, out = t['project'], np.zeros(count, bool)
    if 'width' not in p: return out
    grid, solid = {}, {}
    for l in (l for k in t['tracks'] if k['kind'] == 'image' for l in k['layers']):
        f = Path(path).parent/'assets'/str(l.get('file', ''))
        if f.suffix.lower() not in ('.jpg', '.jpeg', '.png', '.webp') or l.get('opacity', 1) != 1 or l.get('keyframes') or l.get('rotation') or any(x not in l for x in ('x', 'y', 'width', 'height')): continue
        if f not in solid:
            solid[f] = False
            if f.is_file():
                with Image.open(f) as im: solid[f] = im.convert('RGBA').getchannel('A').getextrema()[0] == 255
        if not solid[f]: continue
        x, y = round(l['x']/p['width']*90), round(l['y']/p['height']*160)
        for n in range(max(0, l['startFrame']), min(count, l['startFrame']+l['durationFrames'])):
            grid.setdefault(n, np.zeros((160, 90), bool))[max(0, y):max(0, round((l['y']+l['height'])/p['height']*160)), max(0, x):max(0, round((l['x']+l['width'])/p['width']*90))] = True
    for n, g in grid.items(): out[n] = g.all()
    return out


def technical(path, t, frames):
    fps, bad = t['project']['fps'], []
    grey = frames.mean(3)
    # Only frames the plan itself makes this dark may be black or look still. Anywhere else black is a fault.
    meant = effects.shade(t) <= .15 if len(frames) == t['project']['durationFrames'] else np.zeros(len(frames), bool)
    if len(frames) != t['project']['durationFrames']:
        bad.append(defect(0, fps, 'serious', f"{len(frames)} frames instead of {t['project']['durationFrames']}", 'render stopped early', 'render again', 'render'))
    for a, b in runs((grey.reshape(len(grey), -1).max(1) < 12) & ~meant):
        bad.append(defect(a, fps, 'serious' if b-a > 1 else 'minor', f'{b-a} black frames', 'missing picture or an unplanned gap', 'check the shot and its file', 'timeline'))
    still = {l['sceneId'] for tr in t['tracks'] if tr['kind'] == 'visual' for l in tr['layers'] if l['file'].lower().endswith(('.jpg', '.jpeg', '.png', '.webp'))}
    held = np.concatenate([[False], np.abs(np.diff(grey.astype(np.float32), axis=0)).mean((1, 2)) < .02])
    held &= ~meant & ~covered(path, t, len(frames))
    for s in t['scenes']:
        if s['id'] in still:
            continue
        a, n = s['startFrame'], s['durationFrames']
        for x, y in runs(held[a+1:a+n]):
            long = y-x >= fps/3
            bad.append(defect(a+1+x, fps, 'serious' if long else 'minor', f'the picture stands still for {y-x} frames', 'repeated source frames', 'use steady for this shot, or choose another moment', 'media-analysis'))
    count, at = flashes(frames, fps)
    if count > 3:
        bad.append(defect(at, fps, 'serious', f'{count} full-screen flashes within one second', 'flash cuts or bright and dark shots too close together', 'use straight cuts or longer shots', 'transitions'))
    facts = dict(frames=len(frames), flashesInWorstSecond=count)
    if any(tr['kind'] == 'audio' for tr in t['tracks']):
        # Stereo is measured as stereo. Mixing to mono first can show clipping that is not there.
        raw = subprocess.run([str(ff), '-v', 'error', '-i', str(path), '-vn', '-ar', '48000', '-ac', '2', '-f', 'f32le', '-'], capture_output=True, check=True).stdout
        pcm = np.frombuffer(raw, np.float32).reshape(-1, 2)
        off = len(pcm)/48000-t['project']['durationFrames']/fps
        top = truepeak(pcm)
        level = voice.loudness(pcm)
        facts.update(peak=round(float(np.abs(pcm).max()), 3), truePeak=top, soundLengthError=round(off, 3), **({'loudness': round(level, 1)} if np.isfinite(level) else {}))
        if abs(off) > .1:
            bad.append(defect(0, fps, 'serious', f'sound is {off:+.2f} s against the picture', 'sound layers do not match the film', 'check the mix lengths', 'sound-design'))
        over = np.abs(pcm).max(1) >= .999
        long = [a for a, b in runs(over) if b-a >= 3]
        if top > 0: bad.append(tooloud(top, fps))
        elif long:
            bad.append(defect(long[0]/48000*fps, fps, 'serious', f'sound clips in {len(long)} places', 'levels add up to more than full', 'lower the loudest layer', 'sound-design'))
    return facts, bad


def truepeak(pcm):
    """The highest point the sound reaches between its samples too, in dB. A player draws that curve, so above 0 it distorts there."""
    return round(20*math.log10(max(1e-9, float(np.abs(resample_poly(pcm, 4, 1, axis=0)).max()))), 1) if len(pcm) else -180.


def tooloud(top, fps):
    return defect(0, fps, 'serious', f'the mix is too loud: its true peak is {top:+.1f} dB and must not pass 0', 'levels add up to more than full', f'multiply the volume of every sound by {10**(-(top+1)/20):.2f}, or lower the loudest layer', 'sound-design')


def loud(qa):
    """Why a full-size film may not be handed over. Nothing when its sound is fine or was measured before this rule."""
    top = qa.get('gates', {}).get('gate1', {}).get('facts', {}).get('truePeak')
    return f'The film was not exported: its true peak is {top:+.1f} dB, above 0. Lower the mix' if top is not None and top > 0 else None


def shown_whole(t, count):
    """Frames in which the background shows on purpose: a shot is seen through a mask, or a whole photo or clip lies on the film's own background. A crop to fill the frame always has a larger scale than 1, and is never turned."""
    out = np.zeros(count, bool)
    for l in (l for k in t['tracks'] if k['kind'] == 'visual' for l in k['layers']):
        if l.get('mask'):
            out[l['startFrame']:l['startFrame']+l['durationFrames']] = True
            continue
        if not t['project'].get('background'): continue
        keys = l.get('keyframes') or {}
        scale = [k['value'] for k in keys.get('scale', [])]
        photo = str(l.get('file', '')).lower().endswith(('.jpg', '.jpeg', '.png', '.webp'))
        if l.get('objectFit') == 'contain' and (photo and min(scale or [1]) <= 1 or keys.get('rotate') or scale and min(scale) <= 1):
            out[l['startFrame']:l['startFrame']+l['durationFrames']] = True
    return out


def jumps(step, b):
    """Whether the picture changes far more at frame b than around it. A phone clip that repeats every second picture is compared with its moving pictures only."""
    around = [step[f-1] for f in range(max(1, b-3), min(b+4, len(step)+1)) if f != b]
    moving = [x for x in around if x >= .2]
    return bool(step[b-1] > 3+3*np.median(moving or around))


def visual(t, frames, sheet):
    """Measure each join and draw every frame of it."""
    fps, bad, look = t['project']['fps'], [], []
    back = t['project'].get('background', '#14140f')
    back = np.array([int(back[i:i+2], 16) for i in (1, 3, 5)]) if len(back) == 7 and back[0] == '#' else np.array([20, 20, 15])
    grey, light = frames.mean(3), effects.shade(t)
    step = np.abs(np.diff(grey, axis=0)).mean((1, 2))
    # An exposed edge is a whole border line in the background colour that the picture beside it does not share.
    line = lambda a: np.abs(a.astype(int)-back).max(-1)
    border = np.stack([line(frames[:, 0]).max(1), line(frames[:, -1]).max(1), line(frames[:, :, 0]).max(1), line(frames[:, :, -1]).max(1)], 1)
    whole = line(frames).reshape(len(frames), -1).max(1)
    for a, b in runs((border <= 6).any(1) & (whole > 30) & (light >= 1) & ~shown_whole(t, len(frames))):   # a half faded picture passes through this dark colour
        bad.append(defect(a, fps, 'serious', f'the background shows at an edge for {b-a} frames', 'the picture does not cover the frame', 'enlarge or move the crop', 'colour-layout'))
    rows = []
    for name, a, c, b, kind in joins(t):
        lo, hi = max(0, a-3), min(len(frames), b+3)
        rows.append((name, kind, c, range(lo, hi)))
        if kind != 'cut':
            for f in range(max(1, a), min(b, len(step)+1)):
                if step[f-1] < .02 and light[f] > .15:
                    bad.append(defect(f, fps, 'minor', 'one frame repeats inside the effect', 'repeated source frame', 'steady the shot', 'media-analysis'))
            if b < len(frames) and kind != 'dissolve' and jumps(step, b):
                bad.append(defect(b, fps, 'serious', f'the picture jumps as the {kind} ends', 'the last effect frame does not meet the plain shot', 'report as an engine fault', 'render'))
        look.append(dict(sceneId=name, kind=kind, frames=[lo, hi-1], check=dict(
            cut='same action not repeated, faces not cropped', dissolve='no face split by ghosting', wipe='edge does not split a face', brush='the strokes read as paint, no face is left half covered, nothing pops when the last gaps close',
            flash='no flat white frame, faces return quickly', leak='colour belongs to both shots, faces readable',
            fade='goes to black and back smoothly, and a pause belongs here',
            whip='direction feels right, no mirrored edge you can recognise', object='the passing thing hides the edge the whole way, no half-and-half picture', zoom='the subject stays under the aim in both shots, no mirrored edge you can recognise')[kind]))
    for tr in t['tracks']:
        if tr['kind'] == 'text':
            for l in tr['layers']:
                m = l['startFrame']+l['durationFrames']//2
                rows.append((l['id'], 'text', m, range(m, m+1)))
                look.append(dict(layerId=l['id'], kind='text', frames=[m, m], check='readable at phone size, clear of faces, inside the frame'))
    h, w = frames.shape[1:3]
    cols = 10
    lines = sum(math.ceil(len(r[3])/cols) for r in rows)
    if rows:
        page = Image.new('RGB', (cols*(w+4), lines*(h+4)+20*len(rows)), '#181818')
        pen, y = ImageDraw.Draw(page), 0
        for name, kind, c, span in rows:
            pen.text((4, y+4), f'{name}  {kind}  cut at frame {c} ({c/fps:.2f} s)', fill='white')
            y += 20
            for i, f in enumerate(span):
                x, yy = i % cols*(w+4), y+i//cols*(h+4)
                page.paste(Image.fromarray(frames[f]), (x, yy))
                pen.text((x+4, yy+4), str(f), fill='#ff5533' if f == c else 'white', stroke_width=2, stroke_fill='black')
            y += math.ceil(len(span)/cols)*(h+4)
        page.save(sheet, quality=88)
    return bad, look


def check(path, t):
    p = t['project']
    frames = read(path, (WIDE, round(WIDE*p['height']/p['width']/2)*2))
    facts, bad = technical(path, t, frames)
    sheet = path.with_name(path.stem+'-joins.jpg')
    seen, look = visual(t, frames, sheet) if len(frames) == p['durationFrames'] else ([], [])
    block = [d for d in bad+seen if d['severity'] == 'serious']
    return dict(gate1=dict(facts=facts, defects=bad), gate2=dict(sheet=sheet.name if look else None, defects=seen, lookAt=look), blocked=bool(block),
                notChecked=['Sound was measured by a program. No person has listened', 'Normal-speed viewing', 'Whether the choices suit the story'])


def viewed(qa, review, encoded):
    """True problems left after Claude looked at every join. creative-review.json holds what was seen."""
    want = {x.get('sceneId') or x.get('layerId') for x in qa['gates']['gate2']['lookAt']}
    if not want:
        return []
    if not review:
        return ['Look at every join in the joins sheet and write creative-review.json first']
    if review.get('preview') != encoded:
        return ['creative-review.json describes a different preview']
    seen = {v.get('id') for v in review.get('viewed', []) if str(v.get('saw', '')).strip()}
    left = [f'Not looked at yet: {n}' for n in sorted(want-seen)]
    return left+[f"Open defect at {d.get('time')} s: {d.get('what')}" for d in review.get('defects', []) if d.get('severity') == 'serious' and not d.get('fixed')]
