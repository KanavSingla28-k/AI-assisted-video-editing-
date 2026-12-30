"""Check moment cards against the real footage and draw the chosen ones on one sheet.

Claude writes the cards after viewing. This only proves they are complete and possible, not that the choice is good.
"""
import argparse, json, subprocess, sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from runtime_paths import ff, fonts
import intake

ROLES = {'hook', 'build', 'payoff', 'breath', 'ending'}
LEVELS = {'high', 'medium', 'low'}
WORDS = ['what', 'people', 'feeling', 'quality', 'camera', 'subject', 'sound', 'ifWrong']


def stills(job):
    """The photos of a job, described like clips, so that a card and a shot can use them. A photo has no time of its own and lasts as long as it is shown."""
    media, out = job/'media.json', []
    for m in json.loads(media.read_text(encoding='utf-8-sig')) if media.exists() else []:
        f = job/'assets'/Path(m['file']).name
        if m.get('kind') != 'still' or m.get('role') == 'reference' or not f.is_file(): continue
        with Image.open(f) as im: w, h = im.size[::-1] if im.getexif().get(274, 1) >= 5 else im.size
        out.append(dict(file=f.name, seconds=60., size=[w, h], sound=None, still=True))
    return out


def check(data, signals):
    """Return a list of problems, and add the spare time around each moment."""
    bad = []
    clips = {c['file']: c for c in signals['clips']}
    cards = {}
    for m in data.get('moments', []):
        name = m.get('id', '?')
        if name in cards:
            bad.append(f'{name}: id used twice')
        cards[name] = m
        c = clips.get(m.get('file'))
        if not c:
            bad.append(f"{name}: unknown clip {m.get('file')}")
            continue
        try:
            times = [float(m[k]) for k in ('start', 'prepare', 'peak', 'finish', 'end')]
        except (KeyError, TypeError, ValueError):
            bad.append(f'{name}: needs start, prepare, peak, finish and end in seconds')
            continue
        if times != sorted(times) or times[0] == times[-1]:
            bad.append(f'{name}: times must run start, prepare, peak, finish, end')
        if times[0] < 0 or times[-1] > c['seconds']+.02:
            bad.append(f"{name}: outside the clip, which lasts {c['seconds']} s")
        limit = m.get('neverAfter', c['seconds'])
        if times[-1] > limit:
            bad.append(f'{name}: runs past its own neverAfter limit')
        m['spareBefore'], m['spareAfter'] = round(times[0], 2), round(min(limit, c['seconds'])-times[-1], 2)
        bad += [f'{name}: missing {k}' for k in WORDS if not str(m.get(k, '')).strip()]
        if not m.get('roles') or not set(m['roles']) <= ROLES:
            bad.append(f'{name}: roles must come from {sorted(ROLES)}')
        if m.get('confidence') not in LEVELS:
            bad.append(f'{name}: confidence must be high, medium or low')
    for p in data.get('picks', []):
        if p.get('id') not in cards:
            bad.append(f"pick {p.get('id')}: no such moment")
        if p.get('runnerUp') not in cards or p.get('runnerUp') == p.get('id'):
            bad.append(f"pick {p.get('id')}: needs a different moment as runner-up")
        if not p.get('reason') or not p.get('job'):
            bad.append(f"pick {p.get('id')}: needs a job and a reason")
    if len({p.get('id') for p in data.get('picks', [])}) != len(data.get('picks', [])):
        bad.append('a moment is picked twice')
    seen = {m.get('file') for m in cards.values()} | {u.get('file') for u in data.get('unused', []) if u.get('reason')}
    bad += [f'{f}: no moment and no reason for leaving it out' for f in clips if f not in seen]
    return bad


def sheet(data, media, out):
    cards = {m['id']: m for m in data['moments']}
    font = lambda n, s: ImageFont.truetype(str(fonts/n), s)
    big, small = font('arialbd.ttf', 25), font('arialbd.ttf', 17)
    W, H, pad = 400, 225, 14
    page = Image.new('RGB', (4*W+5*pad, len(data['picks'])*(H+62)+pad), '#14161a')
    d = ImageDraw.Draw(page)
    for r, p in enumerate(data['picks']):
        m = cards[p['id']]
        y = pad+r*(H+62)
        d.text((pad, y), f"{r+1}. {p['title']}", font=big, fill='white')
        d.text((page.width-pad, y+6), f"{Path(m['file']).stem}   {m['start']} to {m['end']} s", font=small, fill='#9fb3c8', anchor='ra')
        for i, t in enumerate([m['start'], (m['start']+m['peak'])/2, m['peak'], m['end']-.1]):
            raw = subprocess.run([str(ff), '-v', 'error', *([] if Path(m['file']).suffix.lower() in ('.jpg', '.jpeg', '.png', '.webp') else ['-ss', f'{t:.3f}']), '-i', str(media/m['file']), '-frames:v', '1', '-vf',
                                  f'scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:-1:-1', '-pix_fmt', 'rgb24', '-f', 'rawvideo', '-'], capture_output=True, check=True).stdout
            page.paste(Image.frombytes('RGB', (W, H), raw), (pad+i*(W+pad), y+36))
    page.save(out, quality=90)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('folder', type=Path, help='holds signals.json and moments.json')
    ap.add_argument('--media', type=Path, help='also draw top-moments.jpg from these clips')
    a = ap.parse_args()
    load = lambda n: json.loads((a.folder/n).read_text(encoding='utf-8-sig'))
    data = load('moments.json')
    signals = load('signals.json')
    problems = check(data, dict(signals, clips=signals['clips']+stills(a.folder.parent)))
    if problems:
        sys.exit('\n'.join(problems))
    intake.save(a.folder/'moments.json', data)
    if a.media:
        sheet(data, a.media, a.folder/'top-moments.jpg')
    print(len(data['moments']), 'moments,', len(data['picks']), 'picks,', len(data.get('unused', [])), 'clips left out. All cards complete.')
