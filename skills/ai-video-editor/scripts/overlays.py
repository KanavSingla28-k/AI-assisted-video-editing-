"""Turn the text, drawings, camera moves and sounds written in stories.json into plan layers.

Everything is timed in seconds from the start of a shot, or by the moment in the clip it belongs to (clipAt).
The plan it produces is checked again by the controller, and the creator sees it drawn on the storyboard.
"""
from PIL import ImageFont
import letters, moves
from runtime_paths import root

FPS, W, H = 30, 1080, 1920
SOUNDS = {k: k+'.wav' for k in ('pop', 'impact', 'swoosh', 'click', 'glitch', 'slash')}
LENGTH = {'pop': .28, 'impact': .5, 'swoosh': .4, 'click': .07, 'glitch': .3, 'slash': .7}
SHAPES = {'underline', 'check', 'arrow', 'card', 'circle', 'paint'}
DRAWN = {'underline', 'check', 'arrow', 'paint', 'pen', 'brush'}
KINDS = SHAPES | {'text', 'write', 'brush', 'picture', 'part', 'video'}
OWN = {'follow', 'behind', 'id', 'shot', 'at', 'clipAt', 'until', 'kind', 'in', 'out', 'keys', 'sound', 'soundVolume', 'size', 'why', 'reveal', 'brush', 'mask', 'from'}
STYLE = {'video': {'file', 'width', 'height', 'radius', 'shadow', 'focus', 'filter'}, 'part': {'part', 'props', 'width', 'height'}, 'text': {'text', 'font', 'fontSize', 'color', 'letterSpacing', 'align', 'width', 'path', 'outline', 'shadow'}, 'write': {'text', 'color', 'thickness'}, 'brush': {'points', 'color', 'thickness', 'seed'}, 'picture': {'file', 'width', 'height', 'radius', 'shadow', 'seed'}}
BIGGEST = 12000     # above this the browser drops part of a letter
LEAN = ('scale', 'x', 'y', 'tiltX', 'tiltY', 'rotate', 'brightness')
RANGE = {'scale': (1, 2.2), 'rotate': (-45, 45), 'brightness': (0, 1.5)}


def when(e, shots, edges, name):
    """The film frame an entry names."""
    n = e.get('shot')
    if not isinstance(n, int) or not 1 <= n <= len(shots):
        raise ValueError(f'{name}: shot must be 1 to {len(shots)}')
    s = shots[n-1]
    if ('at' in e) == ('clipAt' in e):
        raise ValueError(f'{name}: give either at (seconds into the shot) or clipAt (seconds in the clip)')
    if 'clipAt' in e and s.get('speed'):
        raise ValueError(f'{name}: shot {n} changes speed, so use at instead of clipAt')
    f = edges[n-1]+round((e['at'] if 'at' in e else e['clipAt']-s['in'])*FPS)
    if not edges[n-1] <= f < edges[n]:
        raise ValueError(f'{name}: that moment is outside shot {n}')
    return f, n


def ends(e, shots, edges, n, name):
    u = e.get('until', 'cut')
    if u == 'cut': return edges[n]
    if u == 'end': return edges[-1]
    if isinstance(u, dict): return when(u, shots, edges, name+' until')[0]
    raise ValueError(f'{name}: until must be cut, end, or a moment such as {{"shot": 2, "at": 1.5}}')


def room(e, size):
    """Width and height of some words in the fonts the renderer uses."""
    import storyboard
    font = ImageFont.truetype(storyboard.face(e.get('font')), size)
    rows = e['text'].split('\n')
    return e.get('width') or max(font.getlength(r)+e.get('letterSpacing', 0)*len(r) for r in rows), 1.1*size*len(rows)


def build(concept, edges, ids, heads=None):
    """Layers for the plan: graphics, text and sounds. Raises with a plain reason when an entry cannot work."""
    shots, out, seen = concept['shots'], dict(motion=[], type=[], mix=[], layout=[]), set()
    for e in concept.get('overlays', []):
        name, kind = f"overlay {e.get('id', '?')}", e.get('kind')
        if not e.get('id') or e['id'] in seen: raise ValueError(f'{name}: every overlay needs its own id')
        seen.add(e['id'])
        if kind not in KINDS: raise ValueError(f'{name}: kind must be one of {", ".join(sorted(KINDS))}')
        odd = set(e)-OWN-STYLE.get(kind, {'width', 'height', 'color', 'background'})-{'x', 'y', 'z', 'opacity', 'group'}
        if odd: raise ValueError(f'{name}: does not understand {", ".join(sorted(odd))}')
        if not all(isinstance(e.get(k), (int, float)) for k in ('x', 'y')): raise ValueError(f'{name}: needs x and y')
        a, n = when(e, shots, edges, name)
        b = ends(e, shots, edges, n, name)
        if b <= a: raise ValueError(f'{name}: ends before it starts')
        l = dict(id=e['id'], sceneId=ids[n-1], startFrame=a, durationFrames=b-a, **{k: v for k, v in e.items() if k not in OWN})
        if b > edges[n]: l['acrossCuts'] = True
        if e.get('behind'): l['behind'] = 'careful' if e['behind'] == 'careful' else True
        if e.get('follow'):
            f = e['follow']
            if set(f)-{'at', 'box', 'grow'} or not {'at', 'box'} <= set(f): raise ValueError(f'{name}: follow needs at (seconds into the shot) and box [left, top, width, height] in the finished frame, and may have grow')
            head = heads[n-1] if heads else 0      # a dissolve starts the picture before the shot's own time
            l['follow'] = dict(f, at=round(f['at']+head/FPS, 4)) if head else f
        if kind == 'text':
            if not str(e.get('text', '')).strip(): raise ValueError(f'{name}: needs text')
            l.setdefault('fontSize', e.get('size', 60))
            w, h = room(l, l['fontSize'])
            if e.get('path'):
                if e.get('reveal') or e.get('width'): raise ValueError(f'{name}: words on a line have no width and no reveal')
                l['path'] = moves.sweep(letters.soft(*map(tuple, e['path'])))
                if moves.bend(l['path']) < 1.6*l['fontSize']: raise ValueError(f'{name}: the line turns too sharply for letters of this size. Make the bend wider or the letters smaller')
                w, h = (max(1, max(p[i] for p in l['path'])) for i in (0, 1))
                l.update(width=round(w), height=round(h))
            if e.get('reveal'):
                if 'in' in e: raise ValueError(f'{name}: use reveal or in, not both')
                l['reveal'] = moves.landing(l['text'], e['reveal'], FPS, name, l.get('font'))
                if moves.done(l) > b-a: raise ValueError(f'{name}: the last piece lands {(moves.done(l)-(b-a))/FPS:.2f} s after the text has gone')
        elif kind == 'write':
            size = e.get('size', 150)
            l['strokes'], w, h = letters.write(e.get('text', ''), size)
            l.update(shape='pen', width=w, height=h, color=e.get('color', '#22318f'), thickness=e.get('thickness', round(size*.12)))
        elif kind == 'brush':
            points = l.pop('points', None)
            if not points or len(points) < 2: raise ValueError(f'{name}: a brush needs points, [[x, y], ...] from its x and y')
            l.update(shape='brush', strokes=[moves.sweep(letters.soft(*map(tuple, points)))], thickness=e.get('thickness', 90), seed=e.get('seed', len(seen)))
            w, h = (max(1, max(p[i] for p in l['strokes'][0])) for i in (0, 1))
            l.update(width=round(w), height=round(h))
        elif kind == 'part':
            if not e.get('part'): raise ValueError(f'{name}: name the part, as in parts/parts.json')
            l.update(shape='part', width=e.get('width', W), height=e.get('height', H))
            w, h = l['width'], l['height']
        elif kind == 'picture':
            if not (e.get('file') and e.get('width') and e.get('height')): raise ValueError(f'{name}: a picture needs file, width and height')
            w, h = e['width'], e['height']
            if e.get('brush'):          # painted on, travelling this way
                if 'in' not in e or e['in'][0] != 'draw': raise ValueError(f'{name}: a painted picture comes in with draw')
                l.update(moves.cover(e['brush'], e.get('seed', len(seen)), w, h))
        elif kind == 'video':
            if not e.get('file') or not isinstance(e.get('from'), (int, float)) or e['from'] < 0: raise ValueError(f'{name}: a second video needs file and from, the second in that clip where it begins')
            l.update(width=e.get('width', W), height=e.get('height', H), sourceStartFrame=round(e['from']*FPS))
            w, h = l['width'], l['height']
        else:
            if not (e.get('width') and e.get('height')): raise ValueError(f'{name}: needs width and height')
            l['shape'], w, h = kind, e['width'], e['height']
        if e.get('mask'): l['mask'] = through(e['mask'], b-a, name)
        if not e.get('keys') and not e.get('mask') and not e.get('group') and not (0 <= e['x'] and e['x']+w <= W and 0 <= e['y'] and e['y']+h <= H):
            raise ValueError(f"{name}: runs outside the picture. It covers {e['x']:.0f} to {e['x']+w:.0f} across (0 to {W}) and {e['y']:.0f} to {e['y']+h:.0f} down (0 to {H})")
        for side, key in (('in', 'entrance'), ('out', 'exit')):
            if side in e:
                preset, seconds = e[side]
                if preset == 'draw' and l.get('shape') not in DRAWN and not l.get('strokes'): raise ValueError(f'{name}: only {", ".join(sorted(DRAWN))} can be drawn on')
                l[key] = dict(preset=preset, durationFrames=round(seconds*FPS))
        if sum(l.get(k, {}).get('durationFrames', 0) for k in ('entrance', 'exit')) > b-a:
            raise ValueError(f'{name}: arrives and leaves for longer than it is on screen')
        if e.get('keys'): l['keyframes'] = {p: moving(ks, b-a, name) for p, ks in e['keys'].items()}
        if 'along' in l.get('keyframes', {}) and not l.get('path'): raise ValueError(f'{name}: along needs a path')
        out['type' if kind == 'text' else 'layout' if kind in ('picture', 'video') else 'motion'].append(l)
        if e.get('sound'): out['mix'].append(noise(dict(file=e['sound'], volume=e.get('soundVolume', .5)), a, edges, ids, n, e['id']+'-sound'))
    made = [l for k in ('motion', 'type', 'layout') for l in out[k]]
    for n, g in (concept.get('groups') or {}).items():
        own = [l for l in made if l.get('group') == n]
        if not own: raise ValueError(f'group {n}: no overlay names it')
        if set(g)-{'keys', 'mask', 'origin', 'why'}: raise ValueError(f'group {n}: may have keys, mask, origin and why')
        long = max(l['startFrame']+l['durationFrames'] for l in own)-min(l['startFrame'] for l in own)
        out.setdefault('groups', []).append(dict(id=n, **({'origin': g['origin']} if g.get('origin') else {}), **({'mask': through(g['mask'], long, f'group {n}')} if g.get('mask') else {}),
                                                 **({'keyframes': {p: moving(k, long, f'group {n}') for p, k in g['keys'].items()}} if g.get('keys') else {})))
    if lost := {l['group'] for l in made if l.get('group')}-set(concept.get('groups') or {}): raise ValueError(f"{', '.join(sorted(lost))}: describe this group in groups")
    for i, e in enumerate(concept.get('sounds', []), 1):
        a, n = when(e, shots, edges, f'sound {i}')
        out['mix'].append(noise(e, a, edges, ids, n, f'sound-{i}'))
    return out


def through(m, length, name):
    """What a layer is seen through, in places of the finished frame. One of circle [x, y, radius], box [left, top, width, height],
    points [[x, y], ...], text, brush (a way to sweep) or person. invert shows it everywhere else, feather softens the edge."""
    kinds = [k for k in ('circle', 'box', 'points', 'text', 'brush', 'person') if m.get(k)]
    odd = set(m)-{'circle', 'box', 'points', 'text', 'brush', 'person', 'invert', 'feather', 'keys', 'radius', 'font', 'size', 'letterSpacing', 'at', 'seed', 'pivot'}
    if len(kinds) != 1 or odd: raise ValueError(f'{name}: a mask is one of circle, box, points, text, brush or person'+(f', and does not understand {", ".join(sorted(odd))}' if odd else ''))
    kind = kinds[0]
    out, at = dict(kind=kind), m.get('at', [W/2, H/2])
    if kind == 'circle': out.update(zip('xyr', m['circle']))
    elif kind == 'box':
        a, b, w, h = m['box']
        out.update(x=a+w/2, y=b+h/2, width=w, height=h, **({'radius': m['radius']} if m.get('radius') else {}))
    elif kind == 'points': out.update(points=m['points'])
    elif kind == 'text':
        import storyboard
        size, font = m.get('size', 300), m.get('font', 'anton')
        wide = max(ImageFont.truetype(storyboard.face(font), size).getlength(r)+m.get('letterSpacing', 0)*len(r) for r in m['text'].split('\n'))
        if wide > W-40 and not m.get('keys'): raise ValueError(f'{name}: the words are {wide:.0f} wide and the frame is {W}. Make them smaller or put them on two lines')
        out.update(x=at[0], y=at[1], text=m['text'], font=font, fontSize=size, **({'letterSpacing': m['letterSpacing']} if m.get('letterSpacing') else {}))
    elif kind == 'brush': out.update(moves.cover(m['brush'], m.get('seed', 1)), x=W/2, y=H/2, whole=True)
    else: out.update(x=at[0], y=at[1], **({'careful': True} if m['person'] == 'careful' else {}))
    if m.get('pivot'): out['pivot'] = m['pivot']
    if m.get('invert'): out['invert'] = True
    if m.get('feather'): out['feather'] = m['feather']
    if m.get('keys'):
        if set(m['keys'])-{'x', 'y', 'scale', 'rotate', 'draw'}: raise ValueError(f'{name}: a mask can change x, y, scale, rotate or draw')
        out['keyframes'] = {p: moving(k, length, name) for p, k in m['keys'].items()}
        most = max((k['value'] for k in out['keyframes'].get('scale', [])), default=1)
        if kind == 'text' and most*out['fontSize'] > BIGGEST: raise ValueError(f'{name}: letters larger than {BIGGEST} are drawn with pieces missing. Grow at most {BIGGEST/out["fontSize"]:.0f} times, from a pivot inside a letter')
    return out


def captions(concept, edges, ids, heard):
    """Text for what is said in a shot. words replaces what the program heard, one line per caption."""
    import speech
    out = []
    for c in concept.get('captions', []):
        n = c.get('shot')
        if not isinstance(n, int) or not 1 <= n <= len(ids): raise ValueError('captions: shot must be a shot number')
        name, s = f'captions of shot {n}', concept['shots'][n-1]
        odd = set(c)-{'shot', 'words', 'y', 'fontSize', 'font', 'color', 'reveal'}
        if odd: raise ValueError(f'{name}: does not understand {", ".join(sorted(odd))}')
        if s.get('speed'): raise ValueError(f'{name}: the shot changes speed, so the words would not fit')
        clip = ((heard or {}).get('clips') or {}).get(s['file'])
        said = speech.lines(clip, s['in'], s['out']) if clip else []
        if not said: raise ValueError(f'{name}: no words were heard in this part of the clip')
        given = [x.strip() for x in c.get('words', '').split('\n') if x.strip()]
        if given:
            a, z = said[0]['start'], said[-1]['end']
            if len(given) != len(said): said = [dict(start=a+(z-a)*i/len(given), end=a+(z-a)*(i+1)/len(given)) for i in range(len(given))]
            said = [dict(l, text=x) for l, x in zip(said, given)]
        elif min(l['sure'] for l in said) < speech.SURE: raise ValueError(f"{name}: the program is not sure what was said ({said[0]['text']} ...). Ask the creator and give words")
        size = c.get('fontSize', 58)
        for i, l in enumerate(said):
            a = max(edges[n-1], edges[n-1]+round((l['start']-s['in'])*FPS)-2)
            z = min(edges[n], edges[n-1]+round((l['end']-s['in'])*FPS)+6)
            if i+1 < len(said): z = min(z, edges[n-1]+round((said[i+1]['start']-s['in'])*FPS)-2)
            if z-a < 4: continue
            font = c.get('font') or ('hindi' if any('\u0900' <= ch <= '\u097f' for ch in l['text']) else 'sans')
            t = dict(id=f'caption-{n}-{i+1}', sceneId=ids[n-1], startFrame=a, durationFrames=z-a, text=l['text'], font=font, fontSize=size, color=c.get('color', '#ffffff'), align='center', x=90, y=c.get('y', 1330), width=900)
            if room(dict(t, width=None), size)[0] > 900: raise ValueError(f'{name}: "{l["text"]}" is too long for one line. Split it with words')
            if c.get('reveal'):
                t['reveal'] = spoken(t, c['reveal'], [round((w.get('onset', w['start'])-s['in'])*FPS)+edges[n-1] for w in clip['words'] if l['start']-.05 <= w.get('onset', w['start']) and w['end'] <= l['end']+.05], name)
            out.append(t)
    return out


def spoken(t, spec, frames, name):
    """Each word of a caption lands when it is said. Where the words were changed, they are spread over the time of the line."""
    n = len(t['text'].split())
    at = [max(0, f-t['startFrame'])/FPS for f in frames] if len(frames) == n else [i*t['durationFrames']/FPS*.8/n for i in range(n)]
    at = [max(at[:i+1]) for i in range(n)]
    r = moves.landing(t['text'], dict(spec, at=at), FPS, name, t['font'])
    r['length'] = max(1, min(r['length'], t['durationFrames']-r['starts'][-1]))
    return r


def clashes(built):
    """Words that share space and time with other words, a tick, an arrow or a circle. Not refused, because it can be meant."""
    boxes = []
    for l in [*built['type'], *built['motion']]:
        words = 'text' in l
        if not words and l['shape'] not in ('check', 'arrow', 'circle'): continue
        w, h = (l['width'], l['height']) if 'shape' in l else room(l, l['fontSize'])
        boxes.append((l['id'], words, l['x'], l['y'], w, h, l['startFrame'], l['startFrame']+l['durationFrames']))
    return [f'{p[0]} and {q[0]} overlap on screen' for i, p in enumerate(boxes) for q in boxes[i+1:]
            if (p[1] or q[1]) and p[2] < q[2]+q[4] and q[2] < p[2]+p[4] and p[3] < q[3]+q[5] and q[3] < p[3]+p[5] and p[6] < q[7] and q[6] < p[7]]


def repeated(built):
    """The same words on three or more pictures. Not refused, because a refrain can be meant."""
    said = [' '.join(l['text'].lower().split()).strip('.,!?') for l in built['type'] if l.get('text')]
    return [f'"{w}" is written {said.count(w)} times. Does each picture need the same words, or could each line add something?' for w in dict.fromkeys(said) if said.count(w) > 2]


def noise(e, a, edges, ids, n, name):
    if e.get('file') not in SOUNDS: raise ValueError(f'{name}: the built-in sounds are {", ".join(SOUNDS)}')
    v = e.get('volume', .5)
    if not 0 < v <= 1: raise ValueError(f'{name}: volume must be above 0 and at most 1')
    # A hair shorter than the file, so rounding never asks for sound that is not there.
    return dict(id=name, sceneId=ids[n-1], file=SOUNDS[e['file']], startFrame=a, durationFrames=min(int(LENGTH[e['file']]*FPS), edges[-1]-a), volume=v)


def moving(keys, length, name):
    """[[seconds, value, easing], ...] as keyframes. The easing describes how that value is reached."""
    out = [dict(frame=min(length-1, round(k[0]*FPS)), value=k[1], **({'easing': k[2]} if len(k) > 2 else {})) for k in keys]
    if any(b['frame'] <= a['frame'] for a, b in zip(out, out[1:])): raise ValueError(f'{name}: moments must be in order and inside the shot')
    return out


def camera(shot, layer, name, head=0):
    """A camera move on one shot: [[seconds, {scale, x, y, tiltX, tiltY, rotate, brightness}, easing], ...]. Changes the picture layer in place.
    head is how many frames the picture starts before the shot's own time, under a dissolve or wipe."""
    import storyboard
    if shot.get('backdrop'): layer['backdrop'] = True
    move, whole = shot.get('move'), shot.get('whole')
    if whole:      # all of the picture, lying on the film's own background colour
        if shot.get('backdrop') or shot.get('focus') or shot.get('closer', 1) != 1: raise ValueError(f'{name}: whole shows all of the picture, so it goes with move only')
        layer.pop('keyframes', None)
        layer['objectFit'] = 'contain'
    if not move: return
    props = {k for m in move for k in m[1]}
    light = props == {'brightness'}     # light alone leaves the view as it is
    if not light and (shot.get('focus') or shot.get('closer', 1) != 1): raise ValueError(f'{name}: use move, or closer and focus, not both')
    if not props <= set(LEAN): raise ValueError(f'{name}: a move may change only {", ".join(LEAN)}')
    if any(set(m[1]) != props for m in move): raise ValueError(f'{name}: give every step of a move the same settings')
    for p, (low, high) in dict(RANGE, **({'scale': (.5, 4)} if whole else {})).items():
        if any(not low <= m[1].get(p, 1) <= high for m in move): raise ValueError(f'{name}: {p} must be {low} to {high}'+(', or the picture gets too soft' if p == 'scale' else ''))
    keys = {p: moving([[m[0]+head/FPS, m[1][p], *m[2:]] for m in move], layer['durationFrames'], name) for p in LEAN if p in props}
    if light:
        layer['keyframes'] = dict(layer.get('keyframes', {}), **keys)
        return
    if whole:
        layer['keyframes'] = keys
        return
    layer['objectFit'], layer['keyframes'] = 'cover', keys
    f = storyboard.bare(layer, dict(width=W, height=H), True)
    if f is not None: raise ValueError(f'{name}: the move shows an empty edge {f/FPS:.2f} s into the shot. Use a larger scale, a smaller shift, or a backdrop')


def bundled(plan, assets, folder, record):
    """Bring the built-in sounds a plan uses into the job. A file of the same name in the creator's footage comes first."""
    import json, shutil
    import intake
    out = {}
    for n in sorted({l.get('file') for l in plan['decisions'].get('mix', [])} & set(SOUNDS.values())-set(assets)):
        src = root/'public'/n
        if not src.is_file(): raise ValueError(f'{n} is missing. Run python generate_sfx.py')
        if not (folder/n).exists():
            part = folder/(n+'.part')   # so a copy cut short is never taken for the real one
            shutil.copyfile(src, part)
            part.replace(folder/n)
        mark = intake.digest(src)
        if intake.digest(folder/n) != mark: raise ValueError(f'{n} in this job is not the built-in sound')
        info = json.loads(intake.ffprobe(src, '-show_streams', '-show_format', '-of', 'json'))
        out[n] = dict(kind='audio', role='bundled', file=str(src), sha256=mark, streams=info['streams'], format=info['format'])
    if out: intake.save(record, out)
    return out
