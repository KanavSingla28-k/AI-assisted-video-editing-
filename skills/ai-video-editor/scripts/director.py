"""The director stays: does the plan, and later the film, still carry its idea and its questions?

  python scripts/director.py --look JOB [--stills]      make the folder for the director's look, and print it. Planned pictures before the
                                                        storyboard is shown, the film itself after the preview
  python scripts/director.py --save JOB reply.json      check and store the judgement
  python scripts/director.py --answer JOB answers.json  the editor's reply to each weak place: [{"ask": "peak", "answer": "..."}]
  python scripts/director.py --show JOB                 everything found, with the fix for each. Give this to the person with a weak preview

One fresh agent looks, and unlike the independent reviewer it is told the idea. So there are two views: critique.py knows nothing,
this one knows what was meant. The program adds what it can count: numbers in the idea that the viewer never learns, and a turn that
changes less of the picture than the other cuts. It cannot tell whether a film is good. Only the creator can.
"""
import argparse, os, re, subprocess, sys
from pathlib import Path
import numpy as np
from PIL import Image
import card, critique, edit, gates, listen, story, storyboard
from edit import digest, load, require, save

ASKS = dict(idea='Is the idea visible to somebody who was never told it? Say first what a stranger would think the film is about',
            peak='Is the peak the strongest moment on a phone: size, time, sound level? If something else is stronger, name it',
            fact='Did the best true fact reach the screen or the sound? Compare the idea, the map and the request with what a viewer really sees and reads. Name the strongest fact they never learn',
            questions='Does each question open and get its answer where the map says, large and long enough that a viewer notices?',
            flat='Is a stretch so flat, next to what the request asked for, that a viewer would drift away? Look at the joins too')
SCALE = dict(works='An ordinary viewer on a phone gets it, even if it could be better. Then put the improvement in fix, and it stays optional',
             weak='Most viewers would miss it, or drift away there. The film loses what it was made for at this point',
             fails='Viewers would understand something else, or nothing')
VERDICTS, ROUNDS, SMALL = ('works', 'weak', 'fails'), 2, .5      # a turn is small when it changes less than half of what the usual cut changes


def wanted(job): return bool(load(job/'brief.json').get('directed'))
def kept(job): return load(job/'director.json') if (job/'director.json').exists() else {}


def meant(job):
    """What the film was meant to be, in the words of its card, map and request."""
    c, plan = card.read(card.path(job)) if card.path(job).exists() else {}, load(job/'plan.json')
    idea = next((x['idea'] for x in c.get('ideas') or [] if x.get('chosen')), None) or next((x.get('oneLine') for x in plan['decisions']['treatment'] if x.get('title')), '')
    return dict(request=load(job/'brief.json')['request'], idea=idea, made=(c.get('made') or {}).get('what'), peak=c.get('peak'), ends=c.get('ends'), map=story.mapped(plan))


def shown(job, t):
    """Every word a viewer can read or hear."""
    return [l['text'] for k in t['tracks'] if k['kind'] == 'text' for l in k['layers'] if l.get('text')]+critique.spoken(job, t, 0, t['project']['durationFrames']/t['project']['fps'])


def unseen(told, words):
    """Numbers with what they count that are in the idea and never reach the viewer."""
    text, out = ' '.join(map(str, words)), []
    for m in re.finditer(r'\b(\d+(?:[.,]\d+)*)\b[ -]?([^\W\d_]+)?', told or ''):
        if not re.search(rf'(?<!\d){re.escape(m[1])}(?!\d)', text): out.append(' '.join(x for x in m.groups() if x))
    return out


def turned(job, t, told, frame):
    """How much of the picture changes at the turn, next to the usual cut. frame gives one picture of the film as an array."""
    n, scenes = (told.get('peak') or {}).get('shot'), t['scenes']
    where = ((told.get('map') or {}).get('turn') or {}).get('sceneId') or (scenes[n-1]['id'] if isinstance(n, int) and 1 <= n <= len(scenes) else None)
    def change(s, f): return float((np.abs(frame(s['startFrame']-1).astype(int)-frame(f).astype(int)).max(-1) > 24).mean())
    grows = lambda s: max(change(s, f) for f in range(s['startFrame'], s['startFrame']+s['durationFrames'], max(1, s['durationFrames']//6)))      # a peak may build inside its shot
    cuts = {s['id']: grows(s) if s['id'] == where else change(s, s['startFrame']) for s in scenes[1:] if not (s.get('transitionIn') or s.get('cutEffect'))}
    if where not in cuts or len(cuts) < 3: return None
    return dict(at=round(next(s['startFrame'] for s in scenes if s['id'] == where)/t['project']['fps'], 2), share=round(cuts[where], 2), usual=round(float(np.median([v for k, v in cuts.items() if k != where])), 2))


def counted(job, t, told, frame):
    out = [f'"{x}" is in the idea, and the viewer never reads or hears it. Is it the best fact of this film?' for x in unseen(told['idea'], shown(job, t))]
    r = turned(job, t, told, frame)
    if r and r['share'] < SMALL*r['usual']: out.append(f"{r['at']:.1f} s: the turn changes {r['share']:.0%} of the picture. The usual cut of this film changes {r['usual']:.0%}. Is it too small to be noticed on a phone?")
    return out


def place(job, stage=None):
    state = load(job/'state.json')
    done = state.get('status') == 'technical_pass' and (job/state['preview']).exists() and digest(job/state['preview']) == state['encoded']
    stage = stage or ('preview' if done else 'stills')
    require(stage == 'stills' or done, 'There is no finished preview yet. Use --stills')
    return stage, state['encoded'] if stage == 'preview' else critique.look(load(job/'timeline.json'))


def look(job, stage=None):
    stage, key = place(job, stage)
    t, told, was = load(job/'timeline.json'), meant(job), kept(job)
    fps, total = t['project']['fps'], t['project']['durationFrames']
    out = edit.home/'workspace/director'/f'{key[:12]}-{stage}'
    out.mkdir(parents=True, exist_ok=True)
    if stage == 'preview':
        frames = gates.read(job/load(job/'state.json')['preview'], (270, round(270*t['project']['height']/t['project']['width']/2)*2))
        frame = lambda f: frames[min(f, len(frames)-1)]
    else:
        made = {}
        def frame(f):
            if f not in made: made[f] = np.asarray(storyboard.still(job, t, min(f, total-1)).convert('RGB'))
            return made[f]
    pages = critique.sheets([[f/fps, Image.fromarray(frame(f))] for f in range(0, total, round(fps/(3 if stage == 'preview' else 2)))], out)
    pages += critique.joins(t, frame, out)
    moving, board = [], load(job/'storyboards.json')[-1] if (job/'storyboards.json').exists() else {}
    if stage == 'stills' and board.get('clips') and board['key'] == digest(job/'plan.json'):
        # The moving samples of the page, laid out in order, because the look is taken on pictures.
        for i, c in enumerate(board['clips'], 1):
            rows = gates.read(job/c['file'], (270, round(270*t['project']['height']/t['project']['width']/2)*2))
            step = max(1, round(len(rows)/16))
            moving.append(dict(why=c['why'], sheets=critique.sheets([[(c['first']+k)/fps, Image.fromarray(rows[k])] for k in range(0, len(rows), step)], out, f'moving-{i}')))
    save(out/'film.json', dict(meant=told, seconds=total/fps, sheets=pages, moving=moving,words=shown(job, t), sound=critique.levels(job/load(job/'state.json')['preview']) if stage == 'preview' else 'not made yet',
                               listening=listen.told(job, load(job/'state.json').get('encoded')) if stage == 'preview' else 'not made yet', note='A sheet named joins shows three frames before and after each cut'))
    save(out/'form.json', dict(questions=ASKS, verdicts=SCALE, note='Every film can be better. That alone is not weak. Judge what comes across', reply=dict(judged={k: dict(verdict='works, weak or fails', saw='what in the frames shows it', at=['seconds'], fix='the smallest change that would help. Optional when it works') for k in ASKS})))
    now = was.get(stage) or {}
    if now.get('key') != key: was[stage] = dict(key=key, round=now.get('round', 0), counted=counted(job, t, told, frame), judged={})
    was['now'] = stage
    save(job/'director.json', was)
    return out


def names_something(words):
    """A reason points at the film: a shot or a second. "It feels right" is none."""
    return bool(re.search(r'\bshots?\s*\d|\d+([.,:]\d+)?\s*(s|sec|seconds?)\b', words.lower()))


def store(job, given):
    was, given = kept(job), given.get('reply') if isinstance(given.get('reply'), dict) else given
    now = was.get(was.get('now'))
    require(now and now['key'] == place(job, was['now'])[1], 'The film has changed since. Look again with --look')
    judged = given.get('judged') or {}
    for k in ASKS:
        x = judged.get(k) or {}
        require(x.get('verdict') in VERDICTS and str(x.get('saw', '')).strip(), f'Not judged: {k}')
        require(x['verdict'] == 'works' or str(x.get('fix', '')).strip(), f'{k} is {x["verdict"]} and has no fix')
    if not now['judged']: now['round'] = now.get('round', 0)+1        # a look counts when its verdict is kept, not when its pictures are made
    if judged['idea']['verdict'] != 'works':
        rows, idea = was.setdefault('weakIdeas', []), meant(job)['idea']
        if not any(r['idea'] == idea and r['saw'] == judged['idea']['saw'] for r in rows): rows.append(dict(idea=idea, verdict=judged['idea']['verdict'], saw=judged['idea']['saw']))
    now['judged'] = {k: {f: judged[k].get(f) for f in ('verdict', 'saw', 'at', 'fix')} for k in ASKS}
    save(job/'director.json', was)


def answer(job, given):
    was = kept(job)
    now = was.get(was.get('now')) or {}
    for x in given:
        k = x.get('ask')
        require(now.get('judged', {}).get(k, {}).get('verdict') in VERDICTS[1:], f'{k} is not a weak place')
        require(names_something(str(x.get('answer', ''))), f'{k}: change the film, or give a reason that names a shot or a second')
        now['judged'][k]['answer'] = x['answer'].strip()
    save(job/'director.json', was)


def open_(now): return [f"The director, {k}: {x['verdict']}. {x['saw']} Fix: {x['fix']}" for k, x in now.get('judged', {}).items() if x['verdict'] != 'works' and not x.get('answer')]


def dressed(job):
    """The idea that a fresh look called weak is still the idea. Work around it does not count as an answer."""
    idea = meant(job)['idea']
    rows = [r for r in kept(job).get('weakIdeas', []) if r['idea'] == idea]
    return [f"{len(rows)} fresh look{'s' if len(rows) > 1 else ''} called this idea weak, and it is still the idea of the film. {rows[-1]['saw']} Take another idea. A caption, a circle or a longer shot does not save it. If you keep it, tell the person that it was called weak"] if rows else []


def left(job, encoded):
    """What still stops the approval of a preview."""
    now = kept(job).get('preview') or {}
    if now.get('key') != encoded or not now.get('judged'): return ['The director has not looked at this preview: python scripts/director.py --look']
    return [x+' Change it, or answer with --answer' for x in open_(now)]


def tell(job, stage):
    """For edit.py. It reminds and never stops a film here."""
    if not wanted(job): return []
    now, key = kept(job).get(stage) or {}, place(job, stage)[1]
    if now.get('key') != key or not now.get('judged'):
        if stage == 'stills' and now.get('round', 0) >= ROUNDS: return [f'The director has looked at {ROUNDS} plans. Show the storyboard now, with what is still open']+dressed(job)
        return [f'The director has not looked at this yet: python scripts/director.py --look "{job}"'+(' --stills' if stage == 'stills' else '')]+dressed(job)
    may = (edit.approvals(job).get('storyboard') or {}).get('repairs') if stage == 'preview' else None
    few = [f'They allowed small repairs, {2-len(may)} left. If a few frames at a cut fix one of these: python scripts/revise.py --repair "{job}" --ops repair.json. Anything larger goes back to them'] if may is not None and len(may) < 2 and open_(now) else []
    return ['Count: '+x for x in now['counted']]+open_(now)+few+dressed(job)


def main():
    os.chdir(edit.root)
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('--look', type=Path)
    a.add_argument('--stills', action='store_true')
    a.add_argument('--save', nargs=2, type=Path)
    a.add_argument('--answer', nargs=2, type=Path)
    a.add_argument('--show', type=Path)
    a = a.parse_args()
    two = a.save or a.answer
    require(sum(map(bool, (a.look, a.save, a.answer, a.show))) == 1, 'Choose one action')
    job = (a.look or a.show or two[0]).resolve()
    require(job.parent.parent == edit.jobs, 'Name a job')
    if a.look: return print(look(job, 'stills' if a.stills else None))
    if a.save: store(job, load(two[1]))
    if a.answer: answer(job, load(two[1]))
    was = kept(job)
    now = was.get(was.get('now')) or {}
    for x in now.get('counted', []): print('Count:', x)
    for k, x in now.get('judged', {}).items(): print(f"{k}: {x['verdict']}. {x['saw']}"+(f"\n  Fix: {x['fix']}" if x.get('fix') else '')+(f"\n  Answer: {x['answer']}" if x.get('answer') else ''))


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'): sys.stdout.reconfigure(encoding='utf8')
    try: main()
    except (ValueError, OSError, KeyError, subprocess.SubprocessError) as e: sys.exit(str(e))
