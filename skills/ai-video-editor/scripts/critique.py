"""Gate 3: a reviewer who has not seen the editor's reasons judges the story.

  python scripts/critique.py --packet JOB               make the folder the reviewer may see, and print it
  python scripts/critique.py --save JOB reply.json      check the reviewer's answer and store it with the job
  python scripts/critique.py --answer JOB answers.json  the editor's reply to each point: [{"point": 1, "answer": "..."}]

The packet holds the request, the film's frames and its sound levels. Shot names, the plan, the story and the editor's
notes stay out of it. The reviewer cannot hear or watch at normal speed, and only the creator can approve a film.
"""
import argparse, json, os, subprocess, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
import edit, gates
from edit import digest, load, require, save
from runtime_paths import home, ff

ASKS = dict(hook='Do the first two seconds make a stranger want to keep watching?', relevance='Does the film do what the request asked, and leave out nothing it asked for?',
            story='Can a stranger tell what happens and why it ends there?', pacing='Is any shot too long, too short or too alike the one before?',
            emotion='What should a viewer feel, and do the frames earn it?', effects='Would the film lose anything without each visible effect?',
            own='Could this film have been made from anyone\'s clips? Name what only this footage could give it. It fails if nothing does')
FIRST = tuple(ASKS)[:6]   # reviews from before the last question was added stay valid
SEVERE = ('serious', 'minor')


def form():
    return dict(oneLine='what this film says, in one sentence', judged={k: dict(verdict='works, weak or fails', saw='what in the frames shows it', at=['seconds']) for k in ASKS},
                points=[dict(time='seconds', severity='serious or minor', what='the problem', why='what it costs the viewer', suggestion='the smallest change that would help')], best='the moment to protect, with its time')


def packet(job):
    state = load(job/'state.json')
    require(state.get('status') == 'technical_pass' and digest(job/state['preview']) == state['encoded'], 'Gates 1 and 2 must pass first')
    film, t = job/state['preview'], load(job/'timeline.json')
    out = edit.home/'workspace/critique'/state['encoded'][:16]
    out.mkdir(parents=True, exist_ok=True)
    fps = t['project']['fps']
    frames = gates.read(film, (270, round(270*t['project']['height']/t['project']['width']/2)*2))
    every, cols, rows = round(fps/3), 8, 3
    pick = list(range(0, len(frames), every))
    h, w = frames.shape[1:3]
    names = []
    for i in range(0, len(pick), cols*rows):
        page = Image.new('RGB', (cols*(w+4), rows*(h+4)), '#181818')
        pen = ImageDraw.Draw(page)
        for n, f in enumerate(pick[i:i+cols*rows]):
            x, y = n % cols*(w+4), n//cols*(h+4)
            page.paste(Image.fromarray(frames[f]), (x, y))
            pen.text((x+6, y+6), f'{f/fps:.2f} s', fill='white', stroke_width=3, stroke_fill='black', font_size=22)
        names.append(f'frames-{len(names)+1}.jpg')
        page.save(out/names[-1], quality=88)
    raw = subprocess.run([str(ff), '-v', 'error', '-i', str(film), '-vn', '-ac', '1', '-ar', '16000', '-f', 'f32le', '-'], capture_output=True).stdout
    pcm = np.frombuffer(raw, np.float32)
    levels = [[round(i/16000, 1), round(float(20*np.log10(max(1e-5, np.sqrt((pcm[i:i+8000]**2).mean())))))] for i in range(0, len(pcm)-4000, 8000)]
    save(out/'film.json', dict(request=load(job/'brief.json')['request'], seconds=len(frames)/fps, frameEvery=round(every/fps, 2), soundLevels=dict(note='seconds and loudness in dB. -100 is silence. Nobody has listened', values=levels), sheets=names))
    save(out/'form.json', dict(preview=state['encoded'], questions=ASKS, reply=form()))
    return out


def unwrap(given, encoded):
    """form.json holds the answer inside reply, so a reviewer may send the whole form back."""
    if not isinstance(given.get('reply'), dict): return given
    require(given.get('preview', encoded) == encoded, 'The story review describes a different preview')
    return given['reply']


def problems(review, encoded):
    """Why this review cannot be used yet. An empty list means it can."""
    if not review:
        return ['The independent story review is missing. See quality-review, gate 3']
    if review.get('preview') != encoded:
        return ['The story review describes a different preview']
    bad = [f'Not judged: {k}' for k in review.get('asked', FIRST) if review.get('judged', {}).get(k, {}).get('verdict') not in ('works', 'weak', 'fails') or not str(review['judged'][k].get('saw', '')).strip()]
    if not str(review.get('oneLine', '')).strip(): bad.append('The review does not say what the film is about')
    for i, p in enumerate(review.get('points', []), 1):
        if p.get('severity') not in SEVERE or not isinstance(p.get('time'), (int, float)) or not all(str(p.get(k, '')).strip() for k in ('what', 'why', 'suggestion')):
            bad.append(f'Point {i} needs a time, severity, what, why and suggestion')
    if any(v.get('verdict') == 'fails' for v in review.get('judged', {}).values()) and not any(p.get('severity') == 'serious' for p in review.get('points', [])):
        bad.append('Something fails but no serious point explains it')
    return bad


def unanswered(review):
    return [f"Story point {i} at {p['time']} s has no answer: {p['what']}" for i, p in enumerate(review.get('points', []), 1) if p['severity'] == 'serious' and not str(p.get('answer', '')).strip()]


def left(job, encoded):
    """What still stops approval."""
    p = job/'editorial-review.json'
    review = load(p) if p.exists() else None
    return problems(review, encoded) or unanswered(review)


def main():
    os.chdir(edit.root)
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('--packet', type=Path)
    a.add_argument('--save', nargs=2, type=Path)
    a.add_argument('--answer', nargs=2, type=Path)
    a = a.parse_args()
    require(sum(map(bool, (a.packet, a.save, a.answer))) == 1, 'Choose one action')
    job = (a.packet or (a.save or a.answer)[0]).resolve()
    require(job.parent.parent == edit.jobs, 'Name a job')
    if a.packet:
        return print(packet(job))
    encoded, given = load(job/'state.json').get('encoded'), load((a.save or a.answer)[1])
    if a.save:
        given = unwrap(given, encoded)
        given = dict(given, preview=encoded, asked=list(ASKS))
        for p in given.get('points', []): p.pop('answer', None)
        require(not problems(given, encoded), '; '.join(problems(given, encoded)))
    else:
        review = load(job/'editorial-review.json')
        for x in given:
            require(1 <= x['point'] <= len(review['points']) and str(x['answer']).strip(), 'Name an existing point and an answer')
            review['points'][x['point']-1]['answer'] = x['answer']
        given = review
    save(job/'editorial-review.json', given)
    print('\n'.join(left(job, encoded)) or 'Story review complete')


if __name__ == '__main__':
    try: main()
    except ValueError as e: sys.exit(str(e))
