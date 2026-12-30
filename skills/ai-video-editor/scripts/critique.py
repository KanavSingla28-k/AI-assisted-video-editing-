"""Gate 3: a reviewer who has not seen the editor's reasons judges the story.

  python scripts/critique.py --packet JOB               make the folder the reviewer may see, and print it
  python scripts/critique.py --save JOB reply.json      check the reviewer's answer and store it with the job
  python scripts/critique.py --answer JOB answers.json  the editor's reply to each point: [{"point": 1, "answer": "..."}]. A weak swap test needs one too: {"point": "own", "answer": "..."}.
                                                        In jobs with a director every weak or failed question does: {"point": "hook", "answer": "... shot 3 ..."}

  python scripts/critique.py --cold JOB [--stills]      the cold viewer: pictures of the first two seconds only. Prints the folder
  python scripts/critique.py --told JOB reply.json      store what they are waiting for, and make the next step, up to two thirds
  python scripts/critique.py --match JOB match.json     beside the question map: [{"match": "same, other or nothing", "ending": true if they guessed it, "why": "..."}]

The cold viewer runs on planned pictures before the storyboard and on the film after the preview. The pictures of a later step do not
exist until the earlier one is answered. A weak place asks for work and never stops a film.

The packet holds the request, the film's frames and its sound levels. Shot names, the plan, the story and the editor's
notes stay out of it. It also holds strips of the person's last films without their names, and pairs of films they called their own and generic.
The reviewer cannot hear or watch at normal speed, and only the creator can approve a film.
"""
import argparse, hashlib, json, os, re, subprocess, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
import edit, gates, listen, original, story, storyboard
from edit import digest, load, require, save
from runtime_paths import home, ff

ASKS = dict(hook='Do the first two seconds make a stranger want to keep watching?', relevance='Does the film do what the request asked, and leave out nothing it asked for?',
            story='Can a stranger tell what happens and why it ends there?', pacing='Is any shot too long, too short or too alike the one before?',
            emotion='What should a viewer feel, and do the frames earn it?', effects='Would the film lose anything without each visible effect?',
            own='Swap test: put a stranger\'s clips of the same kind under the same order, words, moves and joins. If the film still works, say weak or fails. Works only if you can name what these clips alone give it, and something was made or ordered for them',
            moves='What does each move, join and drawn thing point at or tell? Name them. Weak if some are only there because films have them, fails if most are',
            flat='Is a stretch so flat, next to what the request asked for, that a viewer would drift away? Name it. Look at the joins sheets too: three frames before and after each cut. That a film could be livelier is not weak by itself',
            before='Look at the earlier strips. Would somebody who follows this person feel they have seen this film already? Name what is the same. Weak if lettering, joins, devices or order repeat')
FIRST = tuple(ASKS)[:6]   # reviews from before the last question was added stay valid
FLAT = 'flat'              # asked in jobs that have a director
SAME = 'before'            # asked only when there are earlier films to look at
SEVERE = ('serious', 'minor')


def form(asks=ASKS):
    return dict(oneLine='what this film says, in one sentence', judged={k: dict(verdict='works, weak or fails', saw='what in the frames shows it', at=['seconds']) for k in asks},
                points=[dict(time='seconds', severity='serious or minor', what='the problem', why='what it costs the viewer', suggestion='the smallest change that would help')], best='the moment to protect, with its time',
                generic=dict(time='seconds', what='the moment most like every other film. There is always one', why='where a viewer has seen it before'))


def company(job, out, before=None):
    """Strips of the last films and pairs to compare with, all without names, and never another version of this film."""
    note, t = {}, job/'approvals.json'
    if t.exists() and load(t).get('preview'): before = load(t)['preview']['time']
    n = 0
    for f in original.recent(job, before=before):
        if f.get('strip'):
            n += 1
            (out/f'earlier-{n}.jpg').write_bytes((original.HERE/'strips'/f['strip']).read_bytes())
    if n: note['earlier'] = f'earlier-1.jpg to earlier-{n}.jpg are this person\'s last films, newest first, twelve pictures each'
    marks = {} if original.owner(job) else (original.read(original.HERE/'creator-marks.json', {}) or {}).get('films', {})
    if not marks: return note
    clips, seen, sides = original.learn.footage(original.learn.chain(job)[0]), [], dict(mine=[], generic=[])
    for f in reversed(original.slop.films()):
        m, own = marks.get(f['id'], {}), original.learn.footage(f['job'])
        if m.get('film') not in sides or not f['film'] or original.learn.same(own, clips) or any(original.learn.same(own, x) for x in seen): continue
        seen.append(own)
        sides[m['film']].append((f, ' / '.join(x['words'].strip()[:300] for x in m.get('moments', []) if x.get('words'))))
    note['pairs'] = []
    for i, ((good, _), (bad, said)) in enumerate(zip(sides['mine'], sides['generic']), 1):
        if i > 3: break
        for side, f in (('own', good), ('generic', bad)): original.strip(f['film'], out/f'pair-{i}-{side}.jpg')
        note['pairs'].append(dict(own=f'pair-{i}-own.jpg', generic=f'pair-{i}-generic.jpg', theySaid=said or 'They called the second one generic without a reason'))
    if note['pairs']: note['pairsNote'] = 'The person called the first film of each pair their own and the second generic. Learn what they mean by it. These are not rules, and a quiet film can be their own'
    else: note.pop('pairs')
    return note


def sheets(pics, out, name='frames', cols=8, rows=3):
    """Pages of pictures, each with its film second. pics is [[second, picture], ...]."""
    names = []
    for i in range(0, len(pics), cols*rows):
        w, h = pics[0][1].size
        page = Image.new('RGB', (cols*(w+4), min(rows, -(-len(pics[i:])//cols))*(h+4)), '#181818')
        pen = ImageDraw.Draw(page)
        for n, (at, im) in enumerate(pics[i:i+cols*rows]):
            x, y = n % cols*(w+4), n//cols*(h+4)
            page.paste(im, (x, y))
            pen.text((x+6, y+6), f'{at:.2f} s', fill='white', stroke_width=3, stroke_fill='black', font_size=22)
        names.append(f'{name}-{len(names)+1}.jpg')
        page.save(out/names[-1], quality=88)
    return names


def joins(t, frame, out):
    """Three frames before and after each cut, with seconds and no shot names, which would tell what was meant. frame gives one picture as an array."""
    fps, total, pics = t['project']['fps'], t['project']['durationFrames'], []
    for s in t['scenes'][1:]: pics += [[f/fps, Image.fromarray(frame(min(max(f, 0), total-1)))] for f in range(s['startFrame']-3, s['startFrame']+3)]
    return sheets(pics, out, 'joins', 12, 4) if pics else []


def levels(film):
    raw = subprocess.run([str(ff), '-v', 'error', '-i', str(film), '-vn', '-ac', '1', '-ar', '16000', '-f', 'f32le', '-'], capture_output=True).stdout
    pcm = np.frombuffer(raw, np.float32)
    return [[round(i/16000, 1), round(float(20*np.log10(max(1e-5, np.sqrt((pcm[i:i+8000]**2).mean())))))] for i in range(0, len(pcm)-4000, 8000)]


# The cold viewer

WAIT = ('What are you waiting for? Say nothing if you are waiting for nothing', 'What do you think comes next?')
MATCH = ('same', 'other', 'nothing')


def look(t):
    """What the pictures of a film depend on. Sounds may still change after the cold viewer has seen it."""
    return hashlib.sha256(json.dumps([t['project'], [k for k in t['tracks'] if k['kind'] != 'audio'], t['scenes']], sort_keys=True).encode()).hexdigest()


def steps(total):
    """Two seconds, a third, two thirds. Never the ending."""
    if total <= 4: return [round(total/2, 2)]
    out = []
    for x in (2, total/3, total*2/3):
        if x < total-.5 and (not out or x > out[-1]+.5): out.append(round(x, 2))
    return out


def spoken(job, t, a, b):
    """Words from the clips that are heard between two film seconds. A program wrote them down."""
    p = job/'understanding/speech.json'
    if not p.exists(): return []
    clips, fps, out = load(p).get('clips', {}), t['project']['fps'], []
    plan = load(job/'plan.json') if (job/'plan.json').exists() else {}
    real = {v['name']: v['file'] for v in plan.get('voice', [])}
    for l in (l for k in t['tracks'] if k['kind'] == 'audio' for l in k['layers']):
        shift = l['startFrame']/fps-l.get('sourceStartFrame', 0)/fps
        for w in (clips.get(real.get(l['file'], l['file'])) or {}).get('words', []):
            at = w['start']+shift
            if a <= at < b and l['startFrame']/fps <= at < (l['startFrame']+l['durationFrames'])/fps and w.get('sure', 0) >= .5: out.append((at, w['text']))
    return [w for _, w in sorted(out)]


def pictures(job, t, stage, a, b):
    fps, total = t['project']['fps'], t['project']['durationFrames']
    pick = range(round(a*fps), min(total, round(b*fps)), round(fps/(3 if stage == 'preview' else 2)))
    if stage == 'preview':
        frames = gates.read(job/load(job/'state.json')['preview'], (270, round(270*t['project']['height']/t['project']['width']/2)*2))
        return [[f/fps, Image.fromarray(frames[f])] for f in pick if f < len(frames)]
    return [[f/fps, storyboard.still(job, t, f)] for f in pick]


def cold(job, stage=None):
    """The next step for the cold viewer, or None when every step is answered."""
    state, t = load(job/'state.json'), load(job/'timeline.json')
    done = state.get('status') == 'technical_pass' and (job/state['preview']).exists() and digest(job/state['preview']) == state['encoded']
    stage = stage or ('preview' if done else 'stills')
    require(stage == 'stills' or done, 'There is no finished preview yet. Use --stills')
    key, kept = look(t), load(job/'cold.json') if (job/'cold.json').exists() else {}
    if kept.get(stage, {}).get('key') != key: kept[stage] = dict(key=key, steps=[])
    ends = steps(t['project']['durationFrames']/t['project']['fps'])
    kept['now'], n = stage, len(kept[stage]['steps'])
    save(job/'cold.json', kept)
    if n >= len(ends): return None
    a, b = ends[n-1] if n else 0, ends[n]
    out = edit.home/'workspace/cold'/f'{key[:12]}-{stage}'/f'step-{n+1}'
    out.mkdir(parents=True, exist_ok=True)
    names = sheets(pictures(job, t, stage, a, b), out)
    words = ' '.join(spoken(job, t, a, b))
    save(out/'step.json', dict(note='You see a short video from its beginning, a part at a time. You know nothing else about it. Look at every picture in order, then answer both questions honestly. Nothing is a good answer when it is true',
                               seconds=[a, b], pictures=names, wordsHeard=words or 'none that are known. You cannot hear the video', questions=WAIT, reply=dict(waitingFor='', next='')))
    return out


def told(job, given):
    kept = load(job/'cold.json')
    given = given.get('reply') if isinstance(given.get('reply'), dict) else given
    require(all(str(given.get(k, '')).strip() for k in ('waitingFor', 'next')), 'The viewer answers both: waitingFor and next')
    stage, t = kept['now'], load(job/'timeline.json')
    ends, steps_ = steps(t['project']['durationFrames']/t['project']['fps']), kept[stage]['steps']
    require(kept[stage]['key'] == look(t), 'The pictures have changed since. Begin again with --cold')
    require(len(steps_) < len(ends), 'Every step is answered')
    steps_.append(dict(until=ends[len(steps_)], waitingFor=given['waitingFor'].strip(), next=given['next'].strip()))
    save(job/'cold.json', kept)
    return cold(job, stage)


def nothing(words): return bool(re.match(r"(i.m |i am )?(waiting for )?(nothing|none|no one|not waiting|not really)\b", words.strip().lower()))


def beside(job, stage=None):
    """Each answer next to the questions that are open at that second."""
    kept, t = load(job/'cold.json'), load(job/'timeline.json')
    holds = story.mapped(load(job/'plan.json'))
    rows = story.timed(holds, t['scenes'], t['project']['fps']) if holds else []
    return [dict(s, open=[r['ask'] for r in rows if r['opens'] is not None and r['opens'] <= s['until'] and (r['paid'] is None or r['paid'] > s['until'])]) for s in kept[stage or kept['now']]['steps']]


def match(job, given):
    kept = load(job/'cold.json')
    said = kept[kept['now']]['steps']
    require(isinstance(given, list) and len(given) == len(said), f'Give one entry for each of the {len(said)} steps')
    for s, g in zip(said, given):
        require(g.get('match') in MATCH and str(g.get('why', '')).strip(), 'Each step needs match (same, other or nothing) and why')
        require(g['match'] == 'nothing' or not nothing(s['waitingFor']), f'At {s["until"]:g} s the viewer waits for nothing. Do not read a question into it')
        s.update(match=g['match'], ending=bool(g.get('ending')), why=g['why'].strip())
    save(job/'cold.json', kept)


def calm(job): return bool((story.mapped(load(job/'plan.json')) or {}).get('quiet'))


def strangers(job, stage):
    """For a film its map calls calm, "nothing" is no fault. The person decides whether the film is for strangers. None when there is nothing to say."""
    if not calm(job) or weak(job, stage) is None: return None
    at, last = [], 0
    for s in load(job/'cold.json')[stage]['steps']:
        if s['match'] == 'nothing': at.append(f"{last:g} to {s['until']:g} s")
        last = s['until']
    return f"Strangers may scroll on here: {', '.join(at)}. Is this film for them, or for people who were there?" if at else None


def weak(job, stage):
    """What the cold viewer found, for the editor. None when nobody has looked at these pictures."""
    p, t = job/'cold.json', load(job/'timeline.json')
    kept = load(p).get(stage) if p.exists() else None
    if not kept or kept['key'] != look(t) or len(kept['steps']) < len(steps(t['project']['durationFrames']/t['project']['fps'])) or not all(s.get('match') for s in kept['steps']): return None
    out, last, quiet = [], 0, calm(job)
    for i, s in enumerate(kept['steps']):
        where = 'The opening' if not i else f"{last:g} to {s['until']:g} s"
        if s['match'] == 'nothing' and not quiet: out.append(f'{where} is weak: a stranger is waiting for nothing')
        elif s['match'] == 'other': out.append(f'{where} is weak: a stranger is waiting for something else, "{s["waitingFor"]}". Does the film pay that?')
        if s.get('ending'): out.append(f"The turn is weak: at {s['until']:g} s a stranger already guesses the ending, \"{s['next']}\"")
        last = s['until']
    return out


def tell(job, stage):
    """For edit.py. Films without a question map are left alone."""
    if not story.mapped(load(job/'plan.json')): return []
    found = weak(job, stage)
    if found is None: return [f'Nobody who knows nothing about this film has looked at it yet. Before the person sees it: python scripts/critique.py --cold "{job}"'+(' --stills' if stage == 'stills' else '')]
    note = strangers(job, stage)
    return ['The cold viewer: '+x for x in found]+([f'For the person to decide, not a fault: {note}'+(' It is on the storyboard' if stage == 'stills' else ' Tell them with the preview')] if note else [])


def packet(job, before=None):
    """before is a time, for looking again at an old film without the ones made after it."""
    state = load(job/'state.json')
    require(state.get('status') == 'technical_pass' and digest(job/state['preview']) == state['encoded'], 'Gates 1 and 2 must pass first')
    film, t = job/state['preview'], load(job/'timeline.json')
    out = edit.home/'workspace/critique'/state['encoded'][:16]
    out.mkdir(parents=True, exist_ok=True)
    fps = t['project']['fps']
    frames = gates.read(film, (270, round(270*t['project']['height']/t['project']['width']/2)*2))
    every = round(fps/3)
    names = sheets([[f/fps, Image.fromarray(frames[f])] for f in range(0, len(frames), every)], out)
    import director
    directed = director.wanted(job)
    if directed: names += joins(t, lambda f: frames[min(f, len(frames)-1)], out)
    for old in [*out.glob('earlier-*.jpg'), *out.glob('pair-*.jpg')]: old.unlink()
    others = company(job, out, before)
    asks = {k: v for k, v in ASKS.items() if (k != SAME or 'earlier' in others) and (k != FLAT or directed)}
    look = [dict(rule=r['id'], name=r['name'], ask=r['question']) for r in original.slop.rules() if r['by'] == 'reviewer' and r['id'] not in ('S1', 'M5')]
    save(out/'film.json', dict(request=load(job/'brief.json')['request'], seconds=len(frames)/fps, frameEvery=round(every/fps, 2), soundLevels=dict(note='seconds and loudness in dB. -100 is silence', values=levels(film)), listening=listen.told(job, state['encoded']), sheets=names, **others))
    save(out/'form.json', dict(preview=state['encoded'], questions=asks, alsoLook=dict(note='Write a point only where you really see one of these', list=look), reply=form(asks)))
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
    g = review.get('generic') or {}
    if 'moves' in review.get('asked', FIRST) and (not isinstance(g.get('time'), (int, float)) or not all(str(g.get(k, '')).strip() for k in ('what', 'why'))): bad.append('The review does not name the most generic moment, with time, what and why')
    if any(v.get('verdict') == 'fails' for v in review.get('judged', {}).values()) and not any(p.get('severity') == 'serious' for p in review.get('points', [])):
        bad.append('Something fails but no serious point explains it')
    return bad


def silent(review):
    """Every weak place needs a change to the film or a reason that names something in it. For jobs that have a director."""
    import director
    told = review.get('answers', {})
    return [f"The reviewer calls {k} {v['verdict']} and there is no answer: {v.get('saw')}" for k, v in review.get('judged', {}).items() if v.get('verdict') in ('weak', 'fails') and k != 'own' and not director.names_something(told.get(k, ''))]


def unanswered(review):
    weak = review.get('judged', {}).get('own', {})
    swap = [f"The swap test is weak and has no answer: {weak.get('saw')}"] if 'moves' in review.get('asked', FIRST) and weak.get('verdict') == 'weak' and not str(review.get('ownAnswer', '')).strip() else []
    return swap+[f"Story point {i} at {p['time']} s has no answer: {p['what']}" for i, p in enumerate(review.get('points', []), 1) if p['severity'] == 'serious' and not str(p.get('answer', '')).strip()]


def left(job, encoded):
    """What still stops approval."""
    import director
    p = job/'editorial-review.json'
    review = load(p) if p.exists() else None
    return problems(review, encoded) or unanswered(review)+(silent(review) if director.wanted(job) else [])


def main():
    os.chdir(edit.root)
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('--packet', type=Path)
    a.add_argument('--save', nargs=2, type=Path)
    a.add_argument('--answer', nargs=2, type=Path)
    a.add_argument('--cold', type=Path)
    a.add_argument('--stills', action='store_true')
    a.add_argument('--told', nargs=2, type=Path)
    a.add_argument('--match', nargs=2, type=Path)
    a = a.parse_args()
    two = a.save or a.answer or a.told or a.match
    require(sum(map(bool, (a.packet, a.save, a.answer, a.cold, a.told, a.match))) == 1, 'Choose one action')
    job = (a.packet or a.cold or two[0]).resolve()
    require(job.parent.parent == edit.jobs, 'Name a job')
    if a.packet:
        return print(packet(job))
    if a.cold or a.told:
        out = cold(job, 'stills' if a.stills else None) if a.cold else told(job, load(two[1]))
        if out: return print(out)
        for s in beside(job): print(f"Until {s['until']:g} s\n  waits for: {s['waitingFor']}\n  thinks comes next: {s['next']}\n  open on the map: {'; '.join(s['open']) or 'nothing'}")
        return print('Compare each step with --match')
    if a.match:
        match(job, load(two[1]))
        now = load(job/'cold.json')['now']
        return print('\n'.join(weak(job, now)+[x for x in [strangers(job, now)] if x]) or 'A stranger waits for what the film pays, at every step')
    encoded, given = load(job/'state.json').get('encoded'), load((a.save or a.answer)[1])
    if a.save:
        given = unwrap(given, encoded)
        sent = edit.home/'workspace/critique'/str(encoded)[:16]/'form.json'
        given = dict(given, preview=encoded, asked=list(load(sent)['questions']) if sent.exists() else [k for k in ASKS if k not in (SAME, FLAT)])
        given.pop('ownAnswer', None)
        given.pop('answers', None)
        for p in given.get('points', []): p.pop('answer', None)
        require(not problems(given, encoded), '; '.join(problems(given, encoded)))
    else:
        review = load(job/'editorial-review.json')
        for x in given:
            if x['point'] == 'own':
                require(str(x['answer']).strip(), 'Give an answer')
                review['ownAnswer'] = x['answer']
                continue
            if x['point'] in ASKS:
                import director
                require(review['judged'].get(x['point'], {}).get('verdict') in ('weak', 'fails'), f"{x['point']} is not weak")
                require(director.names_something(str(x['answer'])), f"{x['point']}: change the film, or give a reason that names a shot or a second")
                review.setdefault('answers', {})[x['point']] = x['answer'].strip()
                continue
            require(isinstance(x['point'], int) and 1 <= x['point'] <= len(review['points']) and str(x['answer']).strip(), 'Name an existing point and an answer')
            review['points'][x['point']-1]['answer'] = x['answer']
        given = review
    save(job/'editorial-review.json', given)
    print('\n'.join(left(job, encoded)) or 'Story review complete')


if __name__ == '__main__':
    try: main()
    except ValueError as e: sys.exit(str(e))
