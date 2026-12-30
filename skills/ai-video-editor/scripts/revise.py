"""Change exactly what the creator asked for, and nothing else.

A revision is a new job copied from an existing one, so an approved film is never touched. Claude turns the creator's
words into a short list of changes. This file moves everything after them, refuses changes to locked shots, and proves
that every other shot kept its picture, crop, colour, sound and length. The new storyboard still needs approval.

  python scripts/revise.py --job JOB --words "their exact words" --ops changes.json [--lock SHOT ...]
  python scripts/revise.py --prove NEWJOB        after its preview: compare the untouched shots frame by frame
  python scripts/revise.py --repair JOB --ops repair.json      a few frames in the same job, only if they allowed small repairs with
                                                 this storyboard: [{"shot": "s4", "trim": {"head": 3}, "why": "the blink is gone"}]

Each change names one shot and one thing:
  {"shot": "s1", "trim": {"head": 10, "tail": 5}}       frames to take off. Negative numbers add footage back
  {"shot": "s5", "remove": true}
  {"shot": "s9", "join": "cut"}                         plain cut into this shot
  {"shot": "s9", "join": {"type": "flash", "reason": "...", "fallback": "..."}}
  {"shot": "s7", "replace": {"file": "clip.mp4", "start": 3.2, "what": "...", "job": "..."}}
  {"shot": "s7", "filter": "contrast(1.1)"}
  {"shot": "s7", "frame": {"scale": 1.7, "x": -200, "y": 480}}   still framing: size and shift in pixels from the centre
  {"shot": "s7", "volume": 0.4}
  {"order": ["s1", "s3", "s2"]}                          every shot in its new order, as the only change
say (optional, on any change) replaces the storyboard's sentence about how the shot follows the one before.
"""
import argparse, copy, json, os, shutil, sys, uuid
from pathlib import Path
import numpy as np
import edit, gates, listen, steady
from edit import digest, load, require, save
from storyboard import STILL, look, value

TRACKS = ('selects', 'layout', 'motion', 'type', 'mix')
KINDS = {'trim', 'remove', 'join', 'replace', 'filter', 'volume', 'frame'}


class Span:
    """One shot before and after."""
    def __init__(self, scene):
        self.id, self.a, self.n = scene['id'], scene['startFrame'], scene['durationFrames']
        self.head = self.tail = 0
        self.gone = False

    @property
    def b(self): return self.a+self.n

    @property
    def length(self): return self.n-self.head-self.tail

    def move(self, f):
        """A frame of the old film in the new one, and the old frame whose content is shown there."""
        o = f-self.a
        if o == 0 and self.head < 0: return self.start, self.a
        inside = min(max(o, self.head), self.n-max(0, self.tail))
        return self.start+inside-self.head, self.a+inside


def read(ops, spans, locks):
    """Check the changes and gather them by shot."""
    names = [s.id for s in spans]
    require(isinstance(ops, list) and ops, 'No change was given')
    require(set(locks) <= set(names), 'Unknown locked shot: '+', '.join(sorted(set(locks)-set(names))))
    todo = {}
    for op in ops:
        k = op.get('shot')
        require(k in names, f'Unknown shot {k}. The shots are '+', '.join(names))
        what = KINDS & set(op)
        require(len(what) == 1 and set(op) <= KINDS | {'shot', 'say'}, f'{k}: give one change at a time')
        kind = what.pop()
        require(kind not in todo.setdefault(k, {}), f'{k}: {kind} is given twice')
        require(k not in locks, f'{k} is locked. Ask the creator before changing it')
        if kind == 'join':
            i = names.index(k)
            require(i, 'The first shot has nothing before it')
            require(names[i-1] not in locks, f'The join into {k} also changes the end of {names[i-1]}, which is locked')
        todo[k][kind] = op[kind]
        if op.get('say'): todo[k]['say'] = op['say']
    return todo


def revise(plan, ops, locks=()):
    """A new plan, and what changed."""
    old, plan = plan, copy.deepcopy(plan)
    d, fps = plan['decisions'], plan['project']['fps']
    spans = [Span(s) for s in d['board']]
    by = {s.id: s for s in spans}
    todo = read(ops, spans, locks)
    joins = {j['sceneId']: j for j in d['joins']}
    calm = {e['sceneId']: e for e in plan.get('steady', [])}
    touched = set(todo)

    for k, change in todo.items():
        s = by[k]
        if 'trim' in change:
            t = change['trim']
            require(set(t) <= {'head', 'tail'} and all(type(v) is int for v in t.values()) and any(t.values()), f'{k}: trim needs whole frames for head or tail')
            s.head, s.tail = t.get('head', 0), t.get('tail', 0)
        s.gone = change.get('remove') is True
        if 'join' in change:
            before = spans[spans.index(s)-1]
            touched.add(before.id)
            gone = joins.pop(k, {})
            # A dissolve lies over the end of the shot before. Without it, that end is cut so nothing else moves.
            before.tail += gone.get('overlapFrames', 0)
            require(gone or change['join'] != 'cut', f'{k} already starts with a plain cut')
            if change['join'] != 'cut': joins[k] = dict(change['join'], sceneId=k)

    for k, j in joins.items():
        i = next(i for i, s in enumerate(spans) if s.id == k)
        if j.get('type') == 'object' and spans[i-1].head and 'join' not in todo.get(k, {}):
            j['at'] = round(j['at']-spans[i-1].head/fps, 4)
            touched.add(k)
    kept = [s for s in spans if not s.gone]
    require(kept, 'Every shot would be removed')
    joins = {k: j for k, j in joins.items() if not by[k].gone and k != kept[0].id}
    at = 0
    for s in kept:
        require(s.length >= 6, f'{s.id} would be shorter than a fifth of a second')
        s.start = at-joins.get(s.id, {}).get('overlapFrames', 0)
        at = s.start+s.length
    for i, s in enumerate(spans):
        # Something that began in a removed shot now begins with the next one.
        if s.gone: s.next = next((x.start for x in spans[i+1:] if not x.gone), at)

    def place(f, own, end=False):
        inside = (lambda s: s.a < f <= s.b) if end else (lambda s: s.a <= f < s.b)
        s = own if inside(own) else next((x for x in (spans if end else spans[::-1]) if inside(x)), own)
        if s.gone: return s.next, f
        if end and f == s.b: return s.start+s.length, f
        return s.move(f)

    for track in TRACKS:
        out = []
        for l in d[track]:
            s = by[l['sceneId']]
            for mark in (l.get('keep'), l.get('follow')):
                # The marked moment stays on the same picture when the start is trimmed.
                if mark and s.head: mark['at'] = round(mark['at']-s.head/fps, 4)
            a, b = l['startFrame'], l['startFrame']+l['durationFrames']
            wide = b > s.b or a < s.a
            if s.gone and not wide: continue
            (na, shown), (nb, _) = place(a, s), place(b, s, True)
            if nb <= na: continue
            if s.gone: l['sceneId'] = next(x.id for x in kept if x.start <= na < x.start+x.length)
            made = l['sceneId'] in calm and l.get('file') in (steady.name(calm[l['sceneId']]), steady.sound_name(calm[l['sceneId']]))
            if 'file' in l and (track in ('selects', 'mix') or 'sourceStartFrame' in l) and not wide and not made and Path(l['file']).suffix.lower() not in STILL:       # a photo has no earlier or later
                skip = s.head if a == s.a and s.head < 0 else shown-a
                begin = l.get('sourceStartFrame', 0)+skip*l.get('playbackRate', 1)
                require(begin >= 0, f'{s.id}: the clip has no earlier footage')
                if skip: l['sourceStartFrame'] = round(begin)
            for holder, prop, keys in [(x, p, ks) for x in (l, l.get('mask') or {}) for p, ks in x.get('keyframes', {}).items()]:
                new = {}
                for k in keys:
                    f, real = place(a+k['frame'], s)
                    f = min(max(0, f-na), nb-na-1)
                    new[f] = dict(k, frame=f, value=k['value'] if real == a+k['frame'] else round(value(keys, real-a, 0), 4))
                holder['keyframes'][prop] = [new[f] for f in sorted(new)]
            l.update(startFrame=na, durationFrames=nb-na)
            out.append(l)
        d[track] = out
    if d.get('groups'): d['groups'] = [g for g in d['groups'] if any(l.get('group') == g['id'] for k in ('layout', 'motion', 'type') for l in d[k])]

    for k, change in todo.items():
        s = by[k]
        if s.gone: continue
        picture = next(l for l in d['selects'] if l['sceneId'] == k)
        sounds = [l for l in d['mix'] if l['sceneId'] == k and l['durationFrames'] <= s.length]
        if k in calm and 'trim' in change and 'replace' not in change:
            e = calm[k]
            new = dict(e, frames=s.length)
            rate = e['speed'][0][1] if e.get('speed') else 1
            new['start'] = round(e['start']+(s.head/fps*rate if s.head < 0 else float(steady.source_at(e, s.head/fps))), 4)
            require(new['start'] >= 0, f'{k}: the clip has no earlier footage')
            for l in [picture, *sounds]:
                l['file'] = {steady.name(e): steady.name(new), steady.sound_name(e): steady.sound_name(new)}.get(l['file'], l['file'])
            calm[k] = new
        if 'replace' in change:
            r = change['replace']
            require({'file', 'start', 'what'} <= set(r), f'{k}: a replacement needs file, start and what')
            was = picture['file']
            calm.pop(k, None)
            picture.pop('keyframes', None)
            picture.update(file=r['file'], sourceStartFrame=round(r['start']*fps), objectFit='cover', **r.get('framing', {}))
            old_file = {was, next((e['file'] for e in old.get('steady', []) if e['sceneId'] == k), was)}
            d['mix'] = [l for l in d['mix'] if not (l in sounds and (l['file'] in old_file or l['file'].startswith(k+'-')))]
            if r.get('volume'):
                d['mix'].append(dict(id=k+'-a', sceneId=k, startFrame=s.start, durationFrames=s.length, file=r['file'], sourceStartFrame=picture['sourceStartFrame'], volume=r['volume'],
                                     entrance=dict(preset='fade', durationFrames=4), exit=dict(preset='fade', durationFrames=4)))
        if 'trim' in change:
            # A cut through running sound clicks, so its new edges get a very short fade.
            for l in sounds:
                for edge, cut in (('entrance', s.head), ('exit', s.tail)):
                    if cut and not l.get(edge): l[edge] = dict(preset='fade', durationFrames=3)
        if 'frame' in change:
            f, size = change['frame'], (plan['project']['width'], plan['project']['height'])
            require(set(f) == {'scale', 'x', 'y'} and 1 <= f['scale'] <= 2, f'{k}: frame needs scale (1 to 2), x and y')
            require(k not in calm, f'{k} is steadied, which sets its own framing')
            require(all(abs(f[p]) <= n/2*(f['scale']-1)+.5 for p, n in zip('xy', size)), f'{k}: this framing leaves an empty edge')
            picture['keyframes'] = dict(picture.get('keyframes', {}), **{p: [dict(frame=0, value=float(f[p]))] for p in ('scale', 'x', 'y')})
        if 'filter' in change: picture['filter'] = change['filter']
        if 'volume' in change:
            require(sounds, f'{k} has no sound of its own')
            for l in sounds: l['volume'] = change['volume']

    for s, after in zip(kept, kept[1:]):
        # When both sides of a cut were trimmed, the first sound runs out under the second. Two fades to nothing leave a hole.
        if not (s.tail > 0 and todo.get(s.id, {}).get('trim') and after.head > 0 and todo.get(after.id, {}).get('trim')) or {s.id, after.id} & set(calm): continue
        one = [l for l in d['mix'] if l['sceneId'] == s.id and l['startFrame']+l['durationFrames'] == after.start and l.get('exit') == dict(preset='fade', durationFrames=3)]
        two = [l for l in d['mix'] if l['sceneId'] == after.id and l['startFrame'] == after.start and l.get('entrance') == dict(preset='fade', durationFrames=3)]
        if len(one) != 1 or len(two) != 1 or 'keyframes' in one[0]: continue
        l = one[0]
        del l['exit']
        two[0]['entrance'] = dict(preset='fade', durationFrames=4)
        d['mix'].append({k: v for k, v in dict(l, id=l['id']+'-out', sceneId=after.id, startFrame=after.start, durationFrames=4, sourceStartFrame=l.get('sourceStartFrame', 0)+round(l['durationFrames']*l.get('playbackRate', 1)), exit=dict(preset='fade', durationFrames=4)).items() if k != 'entrance'})

    d['board'] = [dict(next(x for x in d['board'] if x['id'] == s.id), startFrame=s.start, durationFrames=s.length) for s in kept]
    d['joins'] = [joins[s.id] for s in kept if s.id in joins]
    names = {s.id for s in kept}
    for item in d['treatment']:
        if 'shots' in item:
            item['shots'] = [x for x in item['shots'] if x.get('sceneId') in names]
            for x in item['shots']:
                c = todo.get(x['sceneId'], {})
                if 'join' in c:
                    x.pop('effect', None)
                    if c['join'] != 'cut': x['effect'] = c['join'].get('reason', '')
                if 'say' in c: x['joins'] = c['say']
                x.update({k: c['replace'][k] for k in ('what', 'job', 'title') if k in c.get('replace', {})})
        if isinstance(item.get('effects'), list):
            speeds = [x for x in item['effects'] if x.get('type') == 'speed' and x['sceneId'] in calm]
            item['effects'] = d['joins']+speeds or 'none, straight cuts only'
    for t in listen.tied(plan):
        s = by.get(t.get('sceneId'))
        if s and t['what'] == 'cut' and 'join' in todo.get(s.id, {}): t['offset'] = joins.get(s.id, {}).get('overlapFrames', 0)//2
        elif s and t['what'] != 'cut': t['offset'] -= s.head
    if 'steady' in plan:
        plan['steady'] = [calm[s.id] for s in kept if s.id in calm]
        if not plan['steady']: del plan['steady']
    plan['project']['durationFrames'] = at
    return plan, report(old, plan, spans, touched)


def in_time(plan, ops, locks, found):
    """The change that was asked for, made a few frames longer or shorter when that keeps what comes after it on its beat."""
    best = revise(plan, ops, locks)
    def wrong(plan):
        rows = listen.drift(plan, found)
        return len(listen.missed(rows)), round(sum(abs(r[2]) for r in rows if r[2] is not None))
    left = wrong(best[0])
    trims = [i for i, o in enumerate(ops) if 'trim' in o]
    if left[0] and trims:
        i, asked, by = trims[-1], ops[trims[-1]]['trim'], 0
        side = 'tail' if 'tail' in asked else 'head'
        for d in sorted(range(-15, 16), key=abs)[1:]:
            new = copy.deepcopy(ops)
            new[i]['trim'][side] += d
            if (asked[side] > 0) != (new[i]['trim'][side] > 0): continue        # a shorter shot stays shorter
            try: tried = revise(plan, new, locks)
            except ValueError: continue
            n = wrong(tried[0])
            if n[0] <= left[0] and n < left: best, left, by = tried, n, d
        if by: best[1]['notes'].append(f"{ops[i]['shot']} was trimmed by {asked[side]+by} frames and not {asked[side]}, so that what follows stays on the beat")
    snap(best[0], set(o['shot'] for o in ops), found)
    best[1]['notes'] += listen.settle(best[0], found)
    return best


def snap(plan, touched, found):
    """Words, drawings and sounds in a changed shot go back to their beat. In other shots nothing is moved."""
    d = plan['decisions']
    scenes = {s['id']: s for s in d['board']}
    for t, cue, off in listen.missed(listen.drift(plan, found)):
        l = next((l for k in ('type', 'motion', 'layout', 'mix') for l in d[k] if l['id'] == t.get('id')), None)
        if off is None or not l or l['sceneId'] not in touched or abs(off) > 15 or t['offset']: continue
        s, a = scenes[l['sceneId']], l['startFrame']-round(off)
        if s['startFrame'] <= a and a+l['durationFrames'] <= s['startFrame']+s['durationFrames']: l['startFrame'] = a


def reorder(plan, order, locks=()):
    """The same shots in another order. Sound and text that belong to a shot travel with it. A song under the whole film stays."""
    old, plan = plan, copy.deepcopy(plan)
    d, spans = plan['decisions'], [Span(s) for s in plan['decisions']['board']]
    names, by, total = [s.id for s in spans], {s.id: s for s in spans}, plan['project']['durationFrames']
    require(isinstance(order, list) and sorted(map(str, order)) == sorted(names), 'The new order must name every shot once: '+', '.join(names))
    require(order != names, 'That is already the order')
    require(not [k for k in locks if order.index(k) != names.index(k)], 'A locked shot would move. Ask the creator first')
    pairs, notes, joins = set(zip(order, order[1:])), [], []
    for j in d['joins']:
        i = names.index(j['sceneId'])
        if (names[i-1], names[i]) in pairs: joins.append(j)
        else:
            require('overlapFrames' not in j, f"{j['sceneId']} overlaps the shot before it. Turn that join into a cut first")
            notes.append(f"The {j['type']} into {j['sceneId']} is gone, because another shot now comes before it")
    at, lap = 0, {j['sceneId']: j.get('overlapFrames', 0) for j in joins}
    for k in order:
        by[k].start = at-lap.get(k, 0)
        at = by[k].start+by[k].n
    require(at == total, 'The film would change length')
    for track in TRACKS:
        for l in d[track]:
            a, b = l['startFrame'], l['startFrame']+l['durationFrames']
            under = [s.id for s in spans if s.a < b and s.b > a]
            if a == 0 and b == total and len(under) == len(spans):
                l['sceneId'] = order[0]
                notes.append(f"{l.get('file', l['id'])} runs under the whole film and stays where it is, so check cuts against its beat")
                continue
            i = order.index(under[0])
            require(order[i:i+len(under)] == under, f"{l['id']} runs across {' and '.join(under)}, which would be separated. End it at the cut first")
            l['startFrame'] += by[under[0]].start-by[under[0]].a
    place = lambda x: order.index(x['sceneId'])
    d['selects'].sort(key=place)
    d['joins'] = sorted(joins, key=place)
    d['board'] = [dict(next(x for x in d['board'] if x['id'] == k), startFrame=by[k].start) for k in order]
    before, after = dict(zip(names[1:], names)), dict(zip(order[1:], order))
    for item in d['treatment']:
        if 'shots' in item:
            item['shots'].sort(key=place)
            for x in item['shots']:
                k = x['sceneId']
                if before.get(k) != after.get(k):
                    x.pop('joins', None)
                    if k not in {j['sceneId'] for j in d['joins']}: x.pop('effect', None)
                    if k in after: notes.append(f'{k} now follows {after[k]}. Check that join and say how it follows')
        if isinstance(item.get('effects'), list):
            item['effects'] = d['joins']+[x for x in item['effects'] if x.get('type') == 'speed'] or 'none, straight cuts only'
    fps = plan['project']['fps']
    return plan, dict(changed=[], unchanged=order, places=[dict(shot=k, was=by[k].a, now=by[k].start, frames=by[k].n) for k in order], seconds=[total/fps, total/fps], notes=notes)


def pin(plan, timeline, ops, removed):
    """Effects nobody asked about keep the exact strength, colour and direction already seen."""
    seen = {s['id']: (before['id'], s['cutEffect']) for before, s in zip(timeline['scenes'], timeline['scenes'][1:]) if s.get('cutEffect')}
    new = {op['shot'] for op in ops if {'replace', 'filter', 'frame'} & set(op)}
    asked = {op['shot'] for op in ops if 'join' in op}
    for j in plan['decisions']['joins']:
        j.pop('keep', None)
        before, effect = seen.get(j['sceneId'], (None, None))
        if effect and effect['type'] == j['type'] and j['sceneId'] not in asked and not {before, j['sceneId']} & (new | removed):
            j['keep'] = effect
    return plan


def own(plan, name):
    """Everything belonging to one shot, timed from its own start."""
    d = plan['decisions']
    scene = next(s for s in d['board'] if s['id'] == name)
    a, n, out = scene['startFrame'], scene['durationFrames'], []
    for track in TRACKS:
        for l in d[track]:
            if l['sceneId'] == name and l['startFrame'] >= a and l['startFrame']+l['durationFrames'] <= a+n:
                out.append((track, dict(l, startFrame=l['startFrame']-a)))
    return dict(length=n, layers=out, join=next((j for j in d['joins'] if j['sceneId'] == name), None), steady=next((e for e in plan.get('steady', []) if e['sceneId'] == name), None))


def report(old, new, spans, touched):
    """Prove the other shots are the same. Raises if one is not."""
    kept = [s for s in spans if not s.gone]
    same = [s for s in kept if s.id not in touched]
    notes = []
    for s in same:
        a, b = own(old, s.id), own(new, s.id)
        if a['join'] and not b['join']:
            notes.append(f'{s.id} now opens the film, so the effect into it is gone')
            a['join'] = None
        require(a == b, f'{s.id} would change although nobody asked. Nothing was saved')
    for i, s in enumerate(kept[1:], 1):
        if s in same and spans[spans.index(s)-1].gone: notes.append(f'{s.id} now follows {kept[i-1].id}. Check that join')
    moved = [s for s in same if s.start != s.a]
    for l in new['decisions']['mix']:
        if l['durationFrames'] > next(s for s in kept if s.id == l['sceneId']).length and moved:
            notes.append(f"{l['file']} runs under several shots. From {moved[0].id} on, another part of it is heard, so check cuts against its beat")
    return dict(changed=sorted(touched), unchanged=[s.id for s in same], places=[dict(shot=s.id, was=s.a, now=s.start, frames=s.length) for s in same],
                seconds=[old['project']['durationFrames']/old['project']['fps'], new['project']['durationFrames']/new['project']['fps']], notes=notes)


def fork(job, plan, words, ops, locks, told):
    """A new job with the same footage and the revised plan. The old one is only read."""
    state = load(job/'state.json')
    require(digest(job/'media.json') == state['manifest'] and digest(job/'brief.json') == state['briefHash'], 'The first job was changed by hand')
    new = edit.jobs/uuid.uuid4().hex/'v001'
    new.mkdir(parents=True)
    for n in ('brief.json', 'media.json'): shutil.copyfile(job/n, new/n)
    shutil.copytree(job/'assets', new/'assets', ignore=shutil.ignore_patterns('*.part*'))
    if (job/'understanding').is_dir(): shutil.copytree(job/'understanding', new/'understanding')
    if (job/'parts').is_dir(): shutil.copytree(job/'parts', new/'parts', ignore=shutil.ignore_patterns('work-*'))
    if (job/'direction.json').exists(): shutil.copyfile(job/'direction.json', new/'direction.json')
    for made in ('steady.json', 'cutouts.json', 'voice.json', 'held.json'):
        if (job/made).exists(): save(new/made, {n: dict(m, file=str(new/'assets'/n)) for n, m in load(job/made).items() if (new/'assets'/n).exists()})
    if (job/'storyboards.json').exists():
        # The first page of the revision can then say what changed since the film it came from.
        shown = load(job/'storyboards.json')[-1]
        if (job/'timeline.json').exists():
            pictures = {l['sceneId']: l for tr in load(job/'timeline.json')['tracks'] if tr['kind'] == 'visual' for l in tr['layers']}
            for r in shown['rows']:
                if r['id'] in pictures: r.setdefault('look', look(pictures[r['id']]))
        shutil.copyfile(job/shown['file'], new/shown['file'])
        save(new/'storyboards.json', load(job/'storyboards.json')[:-1]+[dict(shown, key='parent')])
    save(new/'plan.json', plan)
    save(new/'revision.json', dict(parent=str(job), preview=state.get('preview'), previewHash=state.get('encoded'), words=words, ops=ops, locks=sorted(locks), report=told))
    save(new/'state.json', dict(briefHash=digest(new/'brief.json'), manifest=digest(new/'media.json'), attempts=0, failures=[]))
    return new


def compare(before, was, after, now, told):
    """Each untouched shot in two previews. Encoding alone moves a pixel by about one step in 255."""
    a, b, skip, rows = gates.read(before, (180, 320)), gates.read(after, (180, 320)), set(), []
    for name, lo, c, hi, kind in gates.joins(now):
        # A changed effect reaches a few frames into its neighbours.
        if name in told['changed']: skip.update(range(lo, hi+1))
    for name, lo, c, hi, kind in gates.joins(was):
        if name in told['changed']: skip.update(p['now']+f-p['was'] for p in told['places'] for f in range(lo, hi+1) if p['was'] <= f < p['was']+p['frames'])
    for p in told['places']:
        diff = [float(np.abs(a[p['was']+i].astype(int)-b[p['now']+i]).mean()) for i in range(p['frames']) if p['now']+i not in skip]
        rows.append(dict(shot=p['shot'], compared=len(diff), of=p['frames'], worst=round(max(diff, default=0), 2), same=bool(diff) and max(diff) < 3))
    return rows


def prove(job):
    r, state = load(job/'revision.json'), load(job/'state.json')
    parent = Path(r['parent'])
    require(state.get('status') == 'technical_pass', 'Render the revised preview first')
    require(r['preview'] and digest(parent/r['preview']) == r['previewHash'], 'The earlier preview is missing or changed')
    rows = compare(parent/r['preview'], load(parent/'timeline.json'), job/state['preview'], load(job/'timeline.json'), r['report'])
    out = dict(preview=state['encoded'], shots=rows, allSame=all(x['same'] for x in rows), notCompared='Sound was compared as instructions, not by ear')
    save(job/'revision-proof.json', out)
    return out


FRAMES, SHOTS, TIMES = 5, 3, 2      # a small repair: frames at one edge, shots in one repair, repairs of one approved storyboard


def repair(job, ops):
    """Move a few cuts by a few frames in a checked preview, only when the creator allowed it with this storyboard.
    The approval stays, because no shot, word, sound or join is added, taken away or put in another order."""
    given, state = edit.approvals(job), load(job/'state.json')
    ok = given.get('storyboard') or {}
    require('repairs' in ok, 'Small repairs were not allowed with this storyboard. Show them the change and use --reopen')
    require('preview' not in given, 'This preview is approved, so it stays as it is')
    require(state.get('status') in ('technical_pass', 'gate_failed') and digest(job/state['preview']) == state['encoded'], 'Look at a finished preview first')
    require(digest(job/'plan.json') == state['planHash'], 'The approved plan was changed by hand')
    require(len(ok['repairs']) < TIMES, f'{TIMES} repairs were made already. Show the preview with what is still open')
    require(isinstance(ops, list) and 0 < len({o.get('shot') for o in ops}) == len(ops) <= SHOTS, f'One change for each shot, in at most {SHOTS} shots')
    for o in ops:
        require(set(o) == {'shot', 'trim', 'why'} and str(o['why']).strip(), 'A repair is a trim of a shot, with why')
        require(isinstance(o['trim'], dict) and o['trim'] and all(type(v) is int and 0 < abs(v) <= FRAMES for v in o['trim'].values()), f"{o['shot']}: at most {FRAMES} frames at an edge")
    old, found = load(job/'plan.json'), listen.reports(job/'understanding')
    trims = [dict(shot=o['shot'], trim=o['trim']) for o in ops]
    plan, told = revise(old, trims, set(load(job/'revision.json')['locks']) if (job/'revision.json').exists() else ())
    pin(plan, load(job/'timeline.json'), trims, set())
    told['notes'] += listen.settle(plan, found)
    a, b = old['decisions'], plan['decisions']
    require([s['id'] for s in a['board']] == [s['id'] for s in b['board']] and [(j['sceneId'], j['type']) for j in a['joins']] == [(j['sceneId'], j['type']) for j in b['joins']]
            and [l.get('text') for l in a['type']] == [l.get('text') for l in b['type']] and [l['id'] for k in ('layout', 'motion') for l in a[k]] == [l['id'] for k in ('layout', 'motion') for l in b[k]]
            and [l['id'] for l in a['mix']] == [l['id'] for l in b['mix'] if not l['id'].endswith('-out') or l['id'] in {x['id'] for x in a['mix']}], 'This would change more than a few frames. Show it with --reopen')
    n = len(ok['repairs'])+1
    kept = job/f'before-repair-{n}'
    kept.mkdir(exist_ok=True)
    for name in ('plan.json', 'timeline.json', 'approvals.json', 'state.json'): shutil.copyfile(job/name, kept/name)
    ok['repairs'].append(dict(number=n, changes=ops, preview=state['preview'], previewHash=state['encoded'], report=told))
    new = kept/'repaired.json'
    save(new, plan)
    ok['repairs'][-1]['key'] = digest(new)
    state.update(planHash=digest(new), encoded=None, attemptsBefore=state['attempts'], status='repairing')
    save(job/'approvals.json', given)
    save(job/'state.json', state)
    new.replace(job/'plan.json')
    return told


def settled(job, state, plan_key, timeline_key):
    """For edit.py: the approval goes with a repaired plan to its new timeline, once, and only for the plan the repair wrote."""
    given = edit.approvals(job)
    last = ((given.get('storyboard') or {}).get('repairs') or [None])[-1]
    if not last or last.get('timelineHash') or last['key'] != plan_key: return None
    last['timelineHash'] = given['storyboard']['timelineHash'] = timeline_key
    save(job/'approvals.json', given)
    return given['storyboard']


def repairs(job, encoded=None):
    """Every repair in plain words, for the person who sees the preview. With encoded, the other shots are compared once."""
    given = edit.approvals(job)
    rows = (given.get('storyboard') or {}).get('repairs')
    if rows is None: return []
    if encoded and rows and 'proof' not in rows[-1] and (job/rows[-1]['preview']).is_file():
        r = rows[-1]
        r['proof'] = compare(job/r['preview'], load(job/f"before-repair-{r['number']}/timeline.json"), job/load(job/'state.json')['preview'], load(job/'timeline.json'), r['report'])
        save(job/'approvals.json', given)
    out = []
    names = {s['sceneId']: s.get('title') or s['sceneId'] for x in load(job/'plan.json')['decisions']['treatment'] for s in x.get('shots', [])}
    order = [s['id'] for s in load(job/'plan.json')['decisions']['board']]
    for r in rows:
        for c in r['changes']:
            did = ' and '.join(f"{'starts' if edge == 'head' else 'ends'} {abs(v)} frame{'s' if abs(v) != 1 else ''} {'later' if (edge == 'head') == (v > 0) else 'earlier'}" for edge, v in sorted(c['trim'].items()))
            out.append(f"Repair {r['number']}: shot {order.index(c['shot'])+1}, {names.get(c['shot'], c['shot'])}, now {did} in its clip. Why: {c['why'].strip().rstrip('.')}.")
        out += [f"Repair {r['number']}, note: {x}" for x in r['report']['notes']]
        if bad := [x['shot'] for x in r.get('proof', []) if not x['same']]: out.append(f"Repair {r['number']}: {', '.join(bad)} look different although only the shots above were changed. Look at them before you show the preview")
        elif r.get('proof'): out.append(f"Repair {r['number']}: every other shot is the same picture as before ({len(r['proof'])} compared).")
    return ['Tell them each repair with the preview:', *out] if out else []


def main():
    os.chdir(edit.root)
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--job', type=Path)
    p.add_argument('--words', default='')
    p.add_argument('--ops', type=Path)
    p.add_argument('--lock', nargs='+', default=[])
    p.add_argument('--prove', type=Path)
    p.add_argument('--repair', type=Path, metavar='JOB')
    a = p.parse_args()
    if a.repair:
        job = a.repair.resolve()
        require(job.parent.parent == edit.jobs and a.ops, 'Give --repair JOB and --ops')
        import msvcrt
        with (job/'job.lock').open('a+b') as lock:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            told = repair(job, load(a.ops))
        print(json.dumps(told, indent=1))
        return print(f'Now render it: python scripts/edit.py --resume "{job}"')
    if a.prove:
        out = prove(a.prove.resolve())
        print(json.dumps(out, indent=1))
        sys.exit(0 if out['allSame'] else 'A shot nobody asked about looks different')
    require(a.job and a.ops and a.words.strip(), 'Give --job, --ops and the creator\'s --words')
    job = a.job.resolve()
    require(job.parent.parent == edit.jobs and (job/'plan.json').exists(), 'Choose a job that has a plan')
    past = load(job/'revision.json')['locks'] if (job/'revision.json').exists() else []
    ops, locks = load(a.ops), set(a.lock) | set(past)
    turn = next((o for o in ops if 'order' in o), None)
    require(not turn or len(ops) == 1 and set(turn) == {'order'}, 'Give a new order on its own, and other changes in a second revision')
    found = listen.reports(job/'understanding')
    plan, told = reorder(load(job/'plan.json'), turn['order'], locks) if turn else in_time(load(job/'plan.json'), ops, locks, found)
    if turn: told['notes'] += listen.settle(plan, found)
    if (job/'timeline.json').exists(): pin(plan, load(job/'timeline.json'), [] if turn else ops, {op['shot'] for op in ops if op.get('remove')})
    print(json.dumps(told, indent=1))
    print(fork(job, plan, a.words.strip(), ops, locks, told))


if __name__ == '__main__':
    try: main()
    except ValueError as e: sys.exit(str(e))
