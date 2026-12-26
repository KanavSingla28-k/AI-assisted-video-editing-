"""Where a finished preview drags, and which movements are timed unlike good motion design. Advice, never a gate.

  python scripts/pace.py JOB          after the preview. Writes pace.json into the job and prints what to look at

Two outside ideas, both written anew here. Quiet passages: pictures 0.2 s apart are compared, as in Cinetic Studio's tempo.py
(MIT, github.com/Leonxlnx/cinetic). Timing: the usual lengths of movements in 53 professional films, as measured by
Motionmaxxing (Apache 2.0, github.com/Tejashmakwana/motionmaxxing). Those films are short product launches, so a calm
personal film may rightly be slower. A number says where to look. It cannot say whether a shot is good.
"""
import argparse, json, sys
from pathlib import Path
import numpy as np
import gates, intake

STILL, LONG, WORST = .035, 1.0, 3    # share of the picture that changes, seconds of it before it is worth a look, and how many to name
LESS = .25                       # and it must be this much quieter than the rest of the same film: a person talking always moves little
LENGTHS = dict(move=(3, 12, 36), show=(2, 6, 20))      # frames at 30 fps: a tenth are shorter, the middle, a tenth are longer
SPRINGS = .125                   # at most about one movement in eight passes its mark and comes back
FADES = {'fade'}
SPRINGY = {'pop', 'rise', 'overshoot', 'lean'}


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


def run(job):
    state, t = json.loads((job/'state.json').read_text(encoding='utf8')), json.loads((job/'timeline.json').read_text(encoding='utf8'))
    if not state.get('preview'): raise ValueError('There is no preview yet')
    frames = gates.read(job/state['preview'], (108, 192))
    still, share = quiet(frames, t['project']['fps'], 1.2)
    out = dict(preview=state.get('encoded'), quiet=still, timing=timing(t), middle=round(float(np.median(share)), 3) if len(share) else 0,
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
    for q in r['timing']: print(f"{q['at']:.2f} s, {q['what']}: {q['says']}" if q['at'] is not None else q['says'])
    print(r['note'] if r['quiet'] or r['timing'] else 'Nothing drags, and every movement has a usual length.')
