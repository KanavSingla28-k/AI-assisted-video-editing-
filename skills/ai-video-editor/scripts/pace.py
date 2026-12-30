"""Where a film drags or breaks its own best moment, and which movements are timed unlike good motion design. Advice, never a gate.

  python scripts/pace.py JOB          after the preview. Writes pace.json into the job and prints what to look at
  edit.py prints broken() by itself with every storyboard and preview: silent holes, fades over a kept sound, and music left under it.
  It also prints waiting(): where no question is open, or one is never answered

Two outside ideas, both written anew here. Quiet passages: pictures 0.2 s apart are compared, as in Cinetic Studio's tempo.py
(MIT, github.com/Leonxlnx/cinetic). Timing: the usual lengths of movements in 53 professional films, as measured by
Motionmaxxing (Apache 2.0, github.com/Tejashmakwana/motionmaxxing). Those films are short product launches, so a calm
personal film may rightly be slower. A number says where to look. It cannot say whether a shot is good.
"""
import argparse, json, subprocess, sys
from pathlib import Path
import numpy as np
import gates, intake
from runtime_paths import ff

STILL, LONG, WORST = .035, 1.0, 3    # share of the picture that changes, seconds of it before it is worth a look, and how many to name
LESS = .25                       # and it must be this much quieter than the rest of the same film: a person talking always moves little
LENGTHS = dict(move=(3, 12, 36), show=(2, 6, 20))      # frames at 30 fps: a tenth are shorter, the middle, a tenth are longer
SPRINGS = .125                   # at most about one movement in eight passes its mark and comes back
FADES = {'fade'}
SPRINGY = {'pop', 'rise', 'overshoot', 'lean'}
HZ, HOLE = 8000, .35              # sampling for loudness only, and seconds of silence inside a film that people notice as a hole
CLIPS = ('.mp4', '.mov', '.m4v', '.webm', '.mkv')


def quiet(frames, fps, ends):
    """Passages in which hardly anything on the screen changes. The last hold of a film is meant to be still."""
    gap = max(1, round(.2*fps))
    a, b = frames[:-gap].astype(np.int16), frames[gap:].astype(np.int16)
    share = (np.abs(a-b).max(3) > 16).mean((1, 2))
    share = share[:max(0, len(share)-round(ends*fps))]
    if not len(share): return [], share
    found = [dict(start=round(x/fps, 2), end=round((y+gap)/fps, 2), changes=round(float(share[x:y].mean()), 4)) for x, y in gates.runs(share < min(STILL, LESS*share.mean())) if (y-x+gap)/fps >= LONG]
    return sorted(sorted(found, key=lambda q: q['start']-q['end'])[:WORST], key=lambda q: q['start']), share


def timing(t):
    """Movements of text and graphics that are far quicker or slower than usual, and too many springs."""
    fps, out, total, springs = t['project']['fps'], [], 0, 0
    for tr in t['tracks']:
        if tr['kind'] in ('audio', 'visual'): continue
        for l in tr['layers']:
            name = l.get('text') or l.get('shape') or l.get('file') or l['id']
            for side in ('entrance', 'exit'):
                e = l.get(side) or {}
                kind, n = e.get('preset'), e.get('durationFrames', 0)*30/fps
                if not n or kind in (None, 'none', 'draw'): continue
                total += 1; springs += kind in SPRINGY and side == 'entrance'
                low, usual, high = LENGTHS['show' if kind in FADES else 'move']
                if not low <= n <= high: out.append(dict(layer=l['id'], what=str(name)[:40], at=round((l['startFrame']+(0 if side == 'entrance' else l['durationFrames']-e['durationFrames']))/fps, 2),
                                                         says=f"its {side} ({kind}) takes {n/30:.2f} s. Most take {low/30:.2f} to {high/30:.2f} s, usually {usual/30:.2f}"))
            for keys in (l.get('keyframes') or {}).values(): springs += any(k.get('easing') in SPRINGY for k in keys); total += len(keys) > 1
    if total >= 8 and springs/total > SPRINGS: out.append(dict(layer=None, what='springs', at=None, says=f'{springs} of {total} movements pass their mark and come back. In good films it is about one in eight, so that it stays special'))
    return out


def heard(job, l, fps):
    """One layer as it will sound: its own stretch of the file, with volume and fades."""
    raw = subprocess.run([str(ff), '-v', 'error', '-ss', str(l.get('sourceStartFrame', 0)/fps), '-t', str(l['durationFrames']/fps), '-i', str(job/'assets'/l['file']), '-vn', '-ac', '1', '-ar', str(HZ), '-f', 'f32le', '-'], capture_output=True, check=True).stdout
    x = np.frombuffer(raw, np.float32).copy()
    at, n, keys = np.arange(len(x))*fps/HZ, l['durationFrames'], (l.get('keyframes') or {}).get('volume')
    x *= np.interp(at, [k['frame'] for k in keys], [k['value'] for k in keys]) if keys else l.get('volume', 1)
    if (l.get('entrance') or {}).get('durationFrames'): x *= np.clip(at/l['entrance']['durationFrames'], 0, 1)
    if (l.get('exit') or {}).get('durationFrames'): x *= np.clip((n-at)/l['exit']['durationFrames'], 0, 1)
    return x


def loud(x, step=.05):
    n = int(HZ*step)
    return 20*np.log10(np.sqrt((x[:len(x)//n*n].reshape(-1, n)**2).mean(1))+1e-6)


def broken(job, t):
    """Places where the film breaks its own best moment: a silent hole, a fade over a sound that was kept, and music left under that sound."""
    fps, out = t['project']['fps'], []
    layers = [l for k in t['tracks'] if k['kind'] == 'audio' for l in k['layers']]
    if not layers: return out
    mix, sounds = np.zeros(int((t['project']['durationFrames']/fps+1)*HZ)), {}
    for l in layers:
        x = sounds[l['id']] = heard(job, l, fps)
        a = round(l['startFrame']*HZ/fps); x = x[:max(0, len(mix)-a)]
        mix[a:a+len(x)] += x
    silent = loud(mix) < -50
    live = np.flatnonzero(~silent)
    if len(live):
        for a, b in gates.runs(silent[:live[-1]+1]):
            if a >= live[0] and (b-a)*.05 >= HOLE: out.append(dict(at=round(a*.05, 2), what='hole', says=f'{(b-a)*.05:.1f} s of complete silence. Is this pause meant, or is something missing?'))
    length = max(l['durationFrames'] for l in layers)
    song = [l for l in layers if l['durationFrames'] == length and not l['file'].lower().endswith(CLIPS) and length >= t['project']['durationFrames']/2]
    kept = [l for l in layers if song and l['file'].lower().endswith(CLIPS)]     # with a song under the film, sound from a clip was kept for a reason
    for s in t['scenes']:
        e = s.get('cutEffect') or {}
        a, b = s['startFrame']-e.get('before', 0), s['startFrame']+e.get('after', 0)
        if e.get('type') == 'fade' and any(l['startFrame'] < b and l['startFrame']+l['durationFrames'] > a for l in kept):
            out.append(dict(at=round(a/fps, 2), what='fade', says='the picture fades to black while the kept sound plays. It breaks the moment in two'))
    for l in kept:
        y = loud(sounds[l['id']])
        y = y[2:-2] if len(y) > 12 else y
        if len(y) and np.percentile(y, 20) > max(-36, np.percentile(y, 90)-18):
            out.append(dict(at=round(l['startFrame']/fps, 2), what='left over', says='this kept sound is never quiet between its loud parts, so music or noise from the clip may be under it. Listen here'))
    return sorted(out, key=lambda q: q['at'])


def tell(job, t):
    """For edit.py: never stops a film, also not when a sound cannot be read."""
    try: found = broken(job, t)
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as e: return [f'The broken moments could not be looked for: {e}']
    return [f"Look at this before showing it: {q['at']:.2f} s, {q['says']}" for q in found]+['Ask yourself: '+x for x in waiting(job, t)]


def waiting(job, t):
    """Where nobody waits for anything, from the question map. A cut cannot mend that, a question can."""
    import story
    p = job/'plan.json'
    try: return story.about(job, json.loads(p.read_text(encoding='utf-8-sig')) if p.exists() else {}, t) or []
    except (OSError, ValueError, KeyError) as e: return [f'The questions of the film could not be read: {e}']


def run(job):
    state, t = json.loads((job/'state.json').read_text(encoding='utf8')), json.loads((job/'timeline.json').read_text(encoding='utf8'))
    if not state.get('preview'): raise ValueError('There is no preview yet')
    frames = gates.read(job/state['preview'], (108, 192))
    still, share = quiet(frames, t['project']['fps'], 1.2)
    out = dict(preview=state.get('encoded'), quiet=still, timing=timing(t), broken=broken(job, t), waiting=waiting(job, t), middle=round(float(np.median(share)), 3) if len(share) else 0,
               note='Advice only. Watch each place muted and decide. A pause may be meant.')
    intake.save(job/'pace.json', out)
    return out


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'): sys.stdout.reconfigure(encoding='utf8')
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('job', type=Path)
    try: r = run(a.parse_args().job.resolve())
    except (ValueError, OSError) as e: sys.exit(str(e))
    for q in r['quiet']: print(f"{q['start']:.2f} to {q['end']:.2f} s: hardly anything changes ({q['changes']:.0%} of the picture)")
    for q in r['broken']: print(f"{q['at']:.2f} s: {q['says']}")
    for q in r['waiting']: print(q)
    for q in r['timing']: print(f"{q['at']:.2f} s, {q['what']}: {q['says']}" if q['at'] is not None else q['says'])
    print(r['note'] if r['quiet'] or r['timing'] or r['broken'] or r['waiting'] else 'Nothing drags or breaks, and every movement has a usual length.')
