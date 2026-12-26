"""Check competing film concepts against the footage and song, and turn one into a straight-cut plan.json.

stories.json is written by Claude. This proves the concepts are complete, possible and really different on paper.
Whether a story moves anyone is for a viewer to say.
"""
import argparse, json, sys
from pathlib import Path
import numpy as np
from scipy.interpolate import PchipInterpolator
import effects
import overlays
import steady
import intake

FPS = 30
GRADE = {'contrast': (.8, 1.3), 'saturate': (0, 1.4), 'brightness': (.8, 1.3)}
W, H = 1080, 1920
DIALS = {'energy', 'warmth', 'pacing', 'texture', 'motionIntensity', 'textDensity', 'soundIntensity', 'humour', 'polish'}
CUTS = {'on', 'before', 'after', 'free'}
CLOSEST = 2.2   # a closer view than this is too soft
OVER = {'dissolve': .8, 'wipe': .5}   # joins where both shots are seen at once, and their usual seconds
NEED = ['title', 'oneLine', 'question', 'answer', 'feelFirst', 'feelLast', 'motif', 'restraint', 'risk']


def footage(moments):
    """Seconds of footage worth using. A film should not be longer than this."""
    return round(sum(m['end']-m['start'] for m in moments['moments']), 1)


def frames(concept):
    """Shot boundaries in film frames, rounded once so nothing drifts."""
    edges = [0]
    total = 0.
    for s in concept['shots']:
        total += float(steady.clock(s['speed'], s['in'], s['out'])[1][-1]) if s.get('speed') else s['out']-s['in']
        edges.append(round(total*FPS))
    return edges


def laps(concept):
    """Frames each shot also shows before and after its own time, because a dissolve or wipe lies around the cut.
    The cut, the beat and the length of the film stay where they are."""
    shots, edges = concept['shots'], frames(concept)
    out = [[0, 0] for _ in shots]
    for i, s in enumerate(shots):
        e = s.get('effect') or {}
        if 'seconds' in e and e.get('type') not in (*OVER, 'fade'): raise ValueError(f"shot {i+1}: seconds is only for a dissolve, wipe or fade")
        if e.get('type') not in (*OVER, 'fade'): continue
        long = e.get('seconds', OVER.get(e['type'], 1))
        if not isinstance(long, (int, float)) or not .2 <= long <= 3: raise ValueError(f"shot {i+1}: a {e['type']} lasts 0.2 to 3 seconds")
        if e['type'] == 'fade': continue
        if s.get('speed') or shots[i-1].get('speed'): raise ValueError(f"shot {i+1}: a {e['type']} cannot touch a shot that changes speed. Use a fade or a straight cut")
        n = round(long*FPS)
        out[i][0], out[i-1][1] = n//2, n-n//2
    for i in range(len(shots)):
        over = (out[i-1][1] if i else 0)+(out[i+1][0] if i+1 < len(shots) else 0)
        if over and edges[i+1]-edges[i]-over < 6: raise ValueError(f'shot {i+1}: too short for the dissolve or wipe around it. It needs at least {(over+6)/FPS:.1f} s')
    return out


def check(data, moments, signals, song=None, heard=None):
    bad = []
    cards = {m['id']: m for m in moments['moments']}
    clips = {c['file']: c for c in signals['clips']}
    usable = footage(moments)
    concepts = data.get('concepts', [])
    if len(concepts) != 2:
        bad.append('Write exactly two competing concepts')
    for c in concepts:
        n = c.get('id', '?')
        bad += [f'{n}: missing {k}' for k in NEED if not str(c.get(k, '')).strip()]
        dials = c.get('dials', {})
        if set(dials) != DIALS or not all(isinstance(v, (int, float)) and 0 <= v <= 10 for v in dials.values()):
            bad.append(f'{n}: needs all nine dials from 0 to 10')
        shots = c.get('shots', [])
        if len(shots) < 2:
            bad.append(f'{n}: needs at least two shots')
            continue
        used = []
        for i, s in enumerate(shots):
            t = f"{n} shot {i+1}"
            m = cards.get(s.get('moment'))
            if not m:
                bad.append(f"{t}: no card for {s.get('moment')}")
                continue
            a, b = s.get('in', -1), s.get('out', -1)
            if not 0 <= a < b <= clips[m['file']]['seconds']+.001:
                bad.append(f'{t}: outside the clip')
            if b > m.get('neverAfter', 1e9):
                bad.append(f"{t}: runs past the card's neverAfter limit")
            if b <= m['prepare'] or a >= m['finish']:
                bad.append(f"{t}: misses the moment on its card")
            if any(f == m['file'] and a < y and x < b for f, x, y in used):
                bad.append(f'{t}: repeats footage already shown')
            used.append((m['file'], a, b))
            bad += [f'{t}: missing {k}' for k in ('job', 'ifRemoved') if not str(s.get(k, '')).strip()]
            if i and not str(s.get('joins', '')).strip():
                bad.append(f'{t}: say how it follows the shot before')
            if i and s.get('cut') not in CUTS:
                bad.append(f'{t}: cut must be on, before, after or free')
            if soft(s.get('closer', 1), next((x['size'] for x in signals['clips'] if x['file'] == m['file']), None)):
                bad.append(f'{t}: closer must be 1 to 1.5, or up to {CLOSEST} where the clip is sharp enough, or the picture gets too soft')
            if not graded(s.get('grade', c.get('grade'))):
                bad.append(f'{t}: grade may hold only contrast .8 to 1.3, saturate 0 to 1.4 and brightness .8 to 1.3')
            e = s.get('effect')
            if e:
                if not i or e.get('type') not in {*effects.KINDS, *OVER, 'match', 'object'} or not str(e.get('reason', '')).strip():
                    bad.append(f'{t}: an effect needs a cut before it, a known type and a reason')
                if not str(e.get('fallback', '')).strip():
                    bad.append(f'{t}: name the simpler fallback for the effect')
            if s.get('speed') and (not str(s.get('speedWhy', '')).strip() or s.get('speedSound') not in ('bend', 'air', 'both', 'silent')):
                bad.append(f'{t}: a speed change needs speedWhy and speedSound (bend, air, both or silent)')
            if s.get('focus') and any(not 0 <= x <= 1 or not a-.05 <= at <= b+.05 for at, x in s['focus']):
                bad.append(f'{t}: focus points must lie inside the shot and the picture')
        if not bad:
            try:
                plan(c, moments, signals, 'song', heard)
            except ValueError as e:
                bad.append(f'{n}: {e}')
        length = frames(c)[-1]/FPS if not any('outside the clip' in x for x in bad) else 0
        if length > usable:
            bad.append(f'{n}: {length:.1f} s is longer than the {usable} s of good footage')
        if song:
            start = c.get('music', {}).get('start', 0)
            if start+length > song['lastSound']:
                bad.append(f'{n}: the song ends before the film')
            if song['beat']['confidence'] == 'high':
                beat = np.array(song['beat']['times'])
                for i, (f, s) in enumerate(zip(frames(c)[1:-1], shots[1:])):
                    off = start+f/FPS-beat
                    d = off[np.abs(off).argmin()]
                    ok = dict(on=abs(d) <= .05, before=-.3 <= d < -.03, after=.03 < d <= .3, free=True).get(s.get('cut'), True)
                    if not ok:
                        bad.append(f"{n} shot {i+2}: cut is {d*1000:+.0f} ms from the beat but says '{s['cut']}'")
    if len(concepts) == 2 and all(len(c.get('shots', [])) > 1 for c in concepts):
        a, b = [[s.get('moment') for s in c['shots']] for c in concepts]
        shared = len(set(a) & set(b))/min(len(a), len(b))
        if shared > .5:
            bad.append(f'The concepts share {shared:.0%} of their moments. Tell a different story')
        if a[0] == b[0] or a[-1] == b[-1]:
            bad.append('The concepts must open and end differently')
        if concepts[0].get('question') == concepts[1].get('question'):
            bad.append('The concepts ask the viewer the same question')
    for c in data.get('choice', {}).get('ranking', []):
        if c not in {x.get('id') for x in concepts}:
            bad.append(f'choice: unknown concept {c}')
    if not data.get('choice', {}).get('reason'):
        bad.append('Say which concept is stronger and why')
    return bad


def broken(concept, moments, heard):
    """Cuts that fall in the middle of a word, for shots that keep their own sound."""
    import speech
    files, out, over = {m['id']: m['file'] for m in moments['moments']}, [], laps(concept)
    for i, s in enumerate(concept['shots'], 1):
        clip = ((heard or {}).get('clips') or {}).get(files[s['moment']])
        if not clip or not s.get('sound') or s.get('speed'): continue
        for at, side in ((s['in']-over[i-1][0]/FPS, 'starts'), (s['out']+over[i-1][1]/FPS, 'ends')):
            w = speech.cut_through(clip, at)
            if w: out.append(f'shot {i} {side} in the middle of the word "{w}"')
    return out


def graded(grade):
    return grade is None or isinstance(grade, dict) and all(k in GRADE and isinstance(v, (int, float)) and GRADE[k][0] <= v <= GRADE[k][1] for k, v in grade.items())


def soft(closer, size):
    """Whether a closer view is not allowed. Past 1.5 the clip's own pixels may not be enlarged more than a hand-made move may do."""
    if not isinstance(closer, (int, float)) or not 1 <= closer <= CLOSEST: return True
    return closer > 1.5 and (not size or max(W/size[0], H/size[1])*closer > CLOSEST+.01)


def unbroken(before, after):
    """True when the second sound carries straight on from the first, so a fade between them would be heard as a dip."""
    return bool(before and after) and before['file'] == after['file'] and before['volume'] == after['volume'] and \
        before['startFrame']+before['durationFrames'] == after['startFrame'] and before['sourceStartFrame']+before['durationFrames'] == after['sourceStartFrame']


def reframe(shot, size, a, n):
    """Crop a wide picture to a full vertical frame, following the subject without jumps."""
    w, h = size
    upright = w/h <= W/H+.01
    if upright and shot.get('closer', 1) == 1:
        return dict(objectFit='cover')
    # An upright clip already fills the frame, so only the closer view leaves room to follow the subject.
    scale = shot['closer'] if upright else round((H/(W*h/w)+.004)*shot.get('closer', 1), 4)
    wide = W*scale
    spare = .0002 if upright else .001
    points = sorted(shot.get('focus') or [[shot['in'], .5]])
    at = np.arange(0, n+5, 6).clip(0, n-1)
    at = np.unique(at)
    if len(points) == 1:
        x = np.full(len(at), points[0][1])
    else:
        t, v = zip(*points)
        x = PchipInterpolator(t, v)(np.clip(a+at/FPS, t[0], t[-1]))
    edge = W/2/wide
    x = np.clip(x, edge+spare, 1-edge-spare)
    keys = [dict(frame=int(f), value=round(float((.5-v)*wide), 1)) for f, v in zip(at, x)]
    if np.ptp([k['value'] for k in keys]) < 2:
        keys = keys[:1]
    out = dict(objectFit='cover' if upright else 'contain', keyframes=dict(scale=[dict(frame=0, value=scale)], x=keys))
    if shot.get('closer', 1) > 1:
        tall = H*scale if upright else wide*h/w
        y = np.clip(shot.get('focusY', .5), H/2/tall+spare, 1-H/2/tall-spare)
        out['keyframes']['y'] = [dict(frame=0, value=round(float((.5-y)*tall), 1))]
    return out


def plan(concept, moments, signals, song_file, heard=None):
    """A complete Phase 5 plan: shots, camera moves, text, drawings and sound."""
    cards = {m['id']: m for m in moments['moments']}
    clips = {c['file']: c for c in signals['clips']}
    edges = frames(concept)
    selects, board, mix, listening, calm, joins, seen = [], [], [], [], [], [], []
    over, last = laps(concept), len(concept['shots'])-1
    fades = {i: round(s['effect'].get('seconds', 1)*FPS) for i, s in enumerate(concept['shots']) if (s.get('effect') or {}).get('type') == 'fade'}
    black = {}
    for word, key, i in (('fromBlack', 'fadeIn', 0), ('toBlack', 'fadeOut', last)):
        if not concept.get(word): continue
        if not isinstance(concept[word], (int, float)) or not .2 <= concept[word] <= 3: raise ValueError(f'{word} is 0.2 to 3 seconds')
        black[key] = round(concept[word]*FPS)
        if black[key] > edges[i+1]-edges[i]: raise ValueError(f'{word} is longer than its shot')
    for i, s in enumerate(concept['shots']):
        m = cards[s['moment']]
        a, n = edges[i], edges[i+1]-edges[i]
        span = n if not s.get('speed') else round((s['out']-s['in'])*FPS)
        src = min(round(s['in']*FPS), int(clips[m['file']]['seconds']*FPS)-span)
        head, tail = over[i]
        if head or tail:
            # Both shots are seen during the join, so each needs footage beyond its own time.
            spare = int(clips[m['file']]['seconds']*FPS)-src-span
            if src < head: raise ValueError(f"shot {i+1}: the join needs {head/FPS:.2f} s of the clip before its in, and there is {src/FPS:.2f} s")
            if spare < tail or s['out']+tail/FPS > m.get('neverAfter', 1e9): raise ValueError(f"shot {i+1}: the join needs {tail/FPS:.2f} s of usable clip after its out, and there is {max(0, min(spare/FPS, m.get('neverAfter', 1e9)-s['out'])):.2f} s")
            a, n, src = a-head, n+head+tail, src-head
        used = (src/FPS, src/FPS+s['out']-s['in']+(head+tail)/FPS)
        for j, f, x, y, wide in seen:
            if f == m['file'] and (wide or head or tail) and used[0] < y-.02 and x < used[1]-.02: raise ValueError(f'shots {j} and {i+1} show the same footage once the join around them is counted')
        seen.append((i+1, m['file'], *used, bool(head or tail)))
        if s.get('effect'):
            e = dict(s['effect'])
            e.pop('seconds', None)
            if i in fades: e.update(before=fades[i]//2, after=fades[i]-fades[i]//2)
            if e['type'] in OVER: e['overlapFrames'] = head+over[i-1][1]
            if e['type'] == 'object': e['at'] = round(e['at']+over[i-1][0]/FPS, 4)
        sid = f"s{i+1}-{s['moment']}"
        if s.get('effect'): joins.append(dict(sceneId=sid, **e))
        board.append(dict(id=sid, startFrame=a, durationFrames=n))
        base = dict(sceneId=sid, startFrame=a, durationFrames=n, file=m['file'], sourceStartFrame=src)
        if concept.get('steady') or s.get('speed'):
            # The steadied copy is already cut to the frame, so the layer needs no crop of its own.
            entry = dict(sceneId=sid, file=m['file'], start=round(src/FPS, 4), frames=n, size=[W, H], closer=s.get('closer', 1),
                         focus=[[t, x, s.get('focusY', .5)] for t, x in s.get('focus') or [[s['in'], .5]]])
            if s.get('speed'):
                entry.update(speed=s['speed'], sound=s['speedSound'])
            if not concept.get('steady'):
                entry['hold'] = True
            calm.append(entry)
            selects.append(dict(base, id=sid+'-v', file=steady.name(entry), sourceStartFrame=0, objectFit='cover'))
        else:
            selects.append(dict(base, id=sid+'-v', **reframe(s, clips[m['file']]['size'], src/FPS, n)))
        if s.get('keep'):
            if s.get('focus') or s.get('move') or s.get('closer', 1) != 1: raise ValueError(f'shot {i+1}: use keep, or move, closer and focus, not both')
            for k in ('keyframes', 'objectFit'): selects[-1].pop(k, None)
            selects[-1]['keep'] = dict(s['keep'], at=round(s['keep']['at']+head/FPS, 4)) if head else s['keep']
        overlays.camera(s, selects[-1], f'shot {i+1}', head)
        grade = s.get('grade', concept.get('grade'))
        if grade:
            selects[-1]['filter'] = ' '.join(f'{k}({grade[k]:g})' for k in GRADE if k in grade)
        if s.get('speed'):
            if s['speedSound'] != 'silent':
                # Louder or softer with the film's own sound dial.
                mix.append(dict(sceneId=sid, startFrame=a, durationFrames=n, file=steady.sound_name(entry), id=sid+'-a', volume=round(.4+.06*concept['dials']['soundIntensity'], 2)))
        elif s.get('sound') and clips[m['file']]['sound']:
            # Speech is cut close to the words, so it brings its own shorter fades.
            # Under a dissolve or wipe the two sounds cross, and at a fade they sink and rise with the picture.
            into, away = s.get('fades') or (max(4, 2*head, fades[i]-fades[i]//2 if i in fades else 0), max(4, 2*tail, fades.get(i+1, 0)//2))
            own = dict(base, startFrame=edges[i], durationFrames=edges[i+1]-edges[i], sourceStartFrame=src+head) if s.get('fades') else base
            mix.append(dict(own, id=sid+'-a', volume=s['sound'], entrance=dict(preset='fade', durationFrames=into), exit=dict(preset='fade', durationFrames=away)))
        listening.append(dict(file=m['file'], cue=m['sound'], certainty='not heard'))
    for x, y in zip(mix, mix[1:]):
        if 'sourceStartFrame' in x and 'sourceStartFrame' in y and unbroken(x, y):
            x.pop('exit', None)
            y.pop('entrance', None)
    music = concept.get('music')
    total = edges[-1]
    if not music and mix and mix[-1].get('exit') and not concept['shots'][-1].get('fades') and mix[-1]['startFrame']+mix[-1]['durationFrames'] == total:
        mix[-1]['exit'] = dict(preset='fade', durationFrames=min(max(24, black.get('fadeOut', 0)), mix[-1]['durationFrames']))   # no song to end the film, so its own sound does
    if music: levels = [dict(frame=min(total-1, max(0, round(t*FPS))), value=v) for t, v in music['levels']]
    if music: mix.insert(0, dict(id='song', sceneId=board[0]['id'], file=song_file, startFrame=0, durationFrames=total, sourceStartFrame=round(music['start']*FPS),
                       volume=1, keyframes=dict(volume=levels), entrance=dict(preset='fade', durationFrames=3), exit=dict(preset='fade', durationFrames=music.get('fadeOut', 24))))
    extra = overlays.build(concept, edges, [b['id'] for b in board], [h for h, _ in over])
    mix += extra['mix']
    spoken = overlays.captions(dict(concept, shots=[dict(s, file=cards[s['moment']]['file']) for s in concept['shots']]), edges, [b['id'] for b in board], heard)
    told = [dict(sceneId=b['id'], title=s.get('title') or s['moment'].capitalize(), what=s.get('what') or cards[s['moment']]['what'], **{k: s[k] for k in ('job', 'ifRemoved', 'joins', 'cut', 'ask') if s.get(k)}, **({'effect': s['effect']['reason']} if s.get('effect') else {}))
            for b, s in zip(board, concept['shots'])]
    treatment = [{k: concept[k] for k in NEED if k in concept}, dict(dials=concept['dials']), dict(effects=[dict(sceneId=b['id'], **s['effect']) for b, s in zip(board, concept['shots']) if s.get('effect')]+[dict(sceneId=b['id'], type='speed', reason=s['speedWhy']) for b, s in zip(board, concept['shots']) if s.get('speed')] or 'none, straight cuts only'), dict(shots=told)]
    return dict(**(dict(steady=calm) if calm else {}), project=dict(id=concept['id'], width=W, height=H, fps=FPS, durationFrames=total, **black),
                decisions=dict(selects=selects, influence=[], listening=listening, treatment=treatment, board=board, joins=joins, layout=[], motion=extra['motion'], type=extra['type']+spoken, mix=mix))


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('folder', type=Path, help='holds stories.json, moments.json and signals.json')
    ap.add_argument('--song-map', type=Path)
    ap.add_argument('--concept')
    ap.add_argument('--song-file', default='song.mp3', help='name of the song inside the job')
    ap.add_argument('--plan', type=Path, help='write plan.json for the chosen concept here')
    a = ap.parse_args()
    read = lambda p: json.loads(p.read_text(encoding='utf-8-sig'))
    data, moments, signals = [read(a.folder/n) for n in ('stories.json', 'moments.json', 'signals.json')]
    heard = read(a.folder/'speech.json') if (a.folder/'speech.json').exists() else None
    way = read(a.folder.parent/'direction.json') if (a.folder.parent/'direction.json').exists() else {}
    chosen = way.get('chosen')
    if not chosen and (a.folder.parent/'brief.json').exists():
        saved = read(a.folder.parent/'brief.json').get('preferences', {}).get('flavour') or {}
        for c in data['concepts']:
            if 'colour' in saved and 'grade' not in c: c['grade'] = saved['colour']['grade']
            for k in ('fromBlack', 'toBlack'):
                if saved.get('joins', {}).get(k) and k not in c: c[k] = saved['joins'][k]
        if set(saved) & {'colour', 'joins'}: print('The saved look gives the colour and black ends wherever the story names none. Tell the person')
    for c in data['concepts'] if chosen else []:   # the direction's colour and black ends, unless the concept says otherwise
        c.setdefault('grade', chosen['colour']['grade'])
        for k in ('fromBlack', 'toBlack'):
            if chosen['joins'].get(k): c.setdefault(k, chosen['joins'][k])
    problems = check(data, moments, signals, read(a.song_map) if a.song_map else None, heard)
    import taste
    own = taste.of(a.folder.parent)
    for c in data['concepts'] if own else []: problems += taste.problems(c.get('taste'), own, taste.spoken(a.folder.parent), bool(a.plan) and c['id'] == a.concept, c['id'], [s['effect']['type'] for s in c.get('shots', []) if s.get('effect')])
    if problems:
        sys.exit('\n'.join(problems))
    for c in data['concepts']:
        print(f"{c['id']}: {c['title']}, {frames(c)[-1]/FPS:.1f} s, {len(c['shots'])} shots")
    print('Good footage available:', footage(moments), 's')
    if a.plan:
        picked = next((c for c in data['concepts'] if c['id'] == a.concept), None)
        if not picked:
            sys.exit('Name a concept from stories.json with --concept')
        made = plan(picked, moments, signals, a.song_file, heard)
        # The controller would refuse these later, so say it now, while the story is being decided.
        media = a.folder.parent/'assets'
        stuck = [f"{e['sceneId']}: {why}" for e in made.get('steady', []) if (media/e['file']).is_file() and (why := steady.refused(media/e['file'], e, FPS))]
        if stuck: sys.exit('\n'.join(stuck))
        for x in overlays.clashes(made['decisions'])+overlays.repeated(made['decisions'])+broken(picked, moments, heard):
            print('Look at this:', x)
        import flavour
        if chosen: flavour.carry(way, dict(picked), made)
        made['decisions']['influence'] = flavour.influence(a.folder.parent)
        if own: made['decisions']['treatment'].append(taste.record(picked['taste'], own))
        intake.save(a.plan, made)
        print('Wrote', a.plan)
