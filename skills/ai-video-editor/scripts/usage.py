"""What a film cost in work: storyboards, renders, checks, waiting and an estimate of what Claude had to read.

  python scripts/usage.py              every film job of the creator's, newest last
  python scripts/usage.py JOB          one job

Exact Claude usage is not visible to scripts. The estimate counts the pictures and notes a job produced once each
(a picture is about width x height / 750 tokens, text about 4 letters a token). Talking, thinking and rereading come on top,
so the real number is higher. Use it to compare films, not as a bill. It changes nothing.
"""
import base64, io, json, re, sys
from pathlib import Path
from PIL import Image

from runtime_paths import home
# Storyboards, previews and repair rounds. A film that goes past these deserves a question to the creator.
LIMITS = dict(storyboards=5, previews=3)


def tokens(im):
    k = min(1, 1568/max(im.size))
    return im.width*k*im.height*k/750


def count(job):
    events = [json.loads(l) for l in (job/'events.jsonl').read_text(encoding='utf8').splitlines()] if (job/'events.jsonl').exists() else []
    busy = {}
    for a, b in zip(events, events[1:]):
        # Time counts only while the program was running, not while it waited for a person.
        if 'time' in a and 'time' in b and a['status'] == 'running' and b['time']-a['time'] < 1800: busy[a['stage']] = busy.get(a['stage'], 0)+b['time']-a['time']
    seen = 0
    pages = sorted(job.glob('storyboard-*.html'))
    for p in pages:
        for code in re.findall(r'data:image/jpeg;base64,([A-Za-z0-9+/=]+)', p.read_text(encoding='utf8')): seen += tokens(Image.open(io.BytesIO(base64.b64decode(code))))
    for p in [*job.glob('*.jpg'), *(job/'understanding').rglob('*.jpg')]:
        with Image.open(p) as im: seen += tokens(im)
    text = sum(p.stat().st_size for p in [*(job/'understanding').glob('*.json'), *job.glob('storyboard-*-plan.json'), *(job/n for n in ('brief.json', 'plan.json', 'creative-review.json', 'editorial-review.json'))] if p.exists())/4
    out = dict(job=job.parent.name, storyboards=len(pages), previews=len(list(job.glob('preview-[0-9].mp4'))+list(job.glob('preview-[0-9][0-9].mp4'))), computerMinutes=round(sum(busy.values())/60, 1), slowest=max(busy, key=busy.get) if busy else None, aboutTokens=round((seen+text)/1000)*1000)
    out['over'] = [f'{k}: {out[k]} of {v}' for k, v in LIMITS.items() if out[k] > v]
    return out


if __name__ == '__main__':
    if len(sys.argv) > 1: print(json.dumps(count(Path(sys.argv[1]).resolve()), indent=1))
    else:
        for job in sorted((home/'workspace/jobs').glob('*/v001'), key=lambda p: p.stat().st_mtime):
            b = job/'brief.json'
            if b.exists() and json.loads(b.read_text(encoding='utf8')).get('review'):
                c = count(job)
                print(f"{c['job'][:8]}  storyboards {c['storyboards']}, previews {c['previews']}, computer {str(c['computerMinutes'])+' min, most in '+c['slowest'] if c['slowest'] else 'time not logged'}, at least {c['aboutTokens']:,} tokens {'; '.join(c['over'])}")
