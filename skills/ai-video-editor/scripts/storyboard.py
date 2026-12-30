"""Draw a storyboard page from a checked timeline. No film is rendered: only single pictures and, for new films, short silent samples.

Each version is kept. The page collects the creator's notes as text to paste into the chat. Nothing leaves the computer.
"""
import base64, html, io, json, os, re, shutil, subprocess, uuid
from pathlib import Path
import numpy as np
from PIL import Image, ImageChops, ImageColor, ImageDraw, ImageFilter, ImageFont, ImageOps
from runtime_paths import ff, fonts
import card, effects, intake, moves, steady, typefaces

STILL = {'.jpg', '.jpeg', '.png', '.webp'}
CW, CH = 270, 480


def clock(frame, fps):
    """Minutes, seconds and hundredths, as in 0:02.27."""
    cs = round(frame/fps*100)
    return f'{cs//6000}:{cs//100%60:02d}.{cs%100:02d}'


def easing(kind, t):
    """The same curves as Remotion's, by the names capabilities.json lists."""
    half = lambda f: f(2*t)/2 if t < .5 else 1-f(2-2*t)/2
    sine, power = (lambda u: 1-np.cos(np.pi*u/2)), (lambda u: 2**(10*(u-1)))
    back = lambda u: u*u*(2.4*u-1.4)
    swing = lambda u: 1-np.exp(-2.67*u)*(np.cos(4.36*u)+2.67/4.36*np.sin(4.36*u))
    return {'linear': lambda: t, 'easeIn': lambda: t**3, 'easeOut': lambda: 1-(1-t)**3, 'easeInOut': lambda: half(lambda u: u**3), 'soft': lambda: half(sine),
            'snapIn': lambda: power(t), 'snapOut': lambda: 1-power(1-t), 'overshoot': lambda: 1-back(1-t),
            'glide': lambda: 1-(1-t)**1.7, 'gentleIn': lambda: t**2.07, 'lean': lambda: swing(t)/swing(1)}[kind or 'linear']()


def value(keys, frame, default):
    """A moving setting at one frame, eased the way the renderer does it."""
    if not keys:
        return default
    if frame <= keys[0]['frame']:
        return keys[0]['value']
    for a, b in zip(keys, keys[1:]):
        if frame <= b['frame']:
            return a['value']+(b['value']-a['value'])*easing(b.get('easing'), (frame-a['frame'])/max(1, b['frame']-a['frame']))
    return keys[-1]['value']


def picture(layer, assets, project, frame, wide=CW):
    """The film frame for one shot, cropped the way the renderer will crop it. overlays() adds what lies over it."""
    src = assets/layer['file']
    if src.suffix.lower() in STILL:
        im = ImageOps.exif_transpose(Image.open(src)).convert('RGB')      # a camera held upright only writes it down
    else:
        t = (layer.get('sourceStartFrame', 0)+frame*layer.get('playbackRate', 1))/project['fps']
        raw = subprocess.run([str(ff), '-v', 'error', '-ss', f'{t:.4f}', '-i', str(src), '-frames:v', '1', '-c:v', 'png', '-f', 'image2pipe', '-'], capture_output=True, check=True).stdout
        if not raw:
            raise ValueError(f"No picture at {t:.2f} s in {layer['file']}")
        im = Image.open(io.BytesIO(raw)).convert('RGB')
    return lay(im, layer, project, frame, wide)


def colour(im, layer, frame):
    """The layer's contrast, saturation and brightness, worked out the way a browser does."""
    k = layer.get('keyframes', {})
    steps = [(n, float(v)) for n, v in re.findall(r'(contrast|saturate|brightness)\(([\d.]+)\)', layer.get('filter') or '')]
    steps += [(n, value(k[n], frame, 1)) for n in ('brightness', 'contrast', 'saturate') if k.get(n)]
    if not steps:
        return im
    a = np.asarray(im, np.float32)/255
    for n, v in steps:
        if n == 'saturate':
            grey = (a @ np.float32([.213, .715, .072]))[..., None]
            a = grey+(a-grey)*v
        else:
            a = a*v if n == 'brightness' else (a-.5)*v+.5
        a = a.clip(0, 1)
    return Image.fromarray((a*255+.5).astype(np.uint8))


def lay(im, layer, project, frame, wide=CW):
    """Place a decoded picture in the film frame."""
    height = round(wide*project['height']/project['width'])
    k = layer.get('keyframes', {})
    if layer.get('backdrop') or k.get('tiltX') or k.get('tiltY') or k.get('rotate'): return lean(im, layer, project, frame, wide)
    fit = (min if layer.get('objectFit') == 'contain' else max)(wide/im.width, height/im.height)*value(k.get('scale'), frame, 1)
    f = wide/project['width']
    im = colour(im.resize((max(1, round(im.width*fit)), max(1, round(im.height*fit))), Image.LANCZOS), layer, frame)
    page = Image.new('RGB', (wide, height), project.get('background', '#14140f'))
    page.paste(im, (round((wide-im.width)/2+value(k.get('x'), frame, layer.get('x', 0))*f), round((height-im.height)/2+value(k.get('y'), frame, layer.get('y', 0))*f)))
    return page


def arrive(a, frame, length, leaving=False):
    """How far an overlay has come in or gone out, close to what the renderer does: opacity, x, y, scale, drawn part."""
    if not a or a.get('preset', 'none') == 'none': return 1, 0, 0, 1, 1
    p, kind = min(1, max(0, (length-1-frame if leaving else frame)/max(1, a['durationFrames']))), a['preset']
    e = 1-(1-p)**3
    return (p if kind in ('fade', 'slideUp', 'slideLeft', 'pop', 'swish', 'flick') else min(1, 3*p) if kind == 'rise' else 1, 80*(1-e) if kind == 'slideLeft' else (420 if leaving else -420)*(1-e) if kind == 'swish' else (-150 if leaving else 150)*(1-e) if kind == 'flick' else 0,
            95*(1-e) if kind == 'slideUp' else 190*(1-easing('overshoot', p)) if kind == 'rise' else 0,
            .65+.35*e if kind == 'pop' else .8+.2*easing('overshoot', p) if kind == 'rise' else 1, p if kind == 'draw' else 1)


def face(font):
    """The font file the renderer uses. Hindi uses the one that comes with Windows."""
    if font == 'hindi': return str(Path(os.environ.get('WINDIR', 'C:/Windows'))/'Fonts/Nirmala.ttc')
    if font in typefaces.ALL: return str(typefaces.path(font))
    if font in ('heavy', 'italic'):
        p = Path(os.environ.get('WINDIR', 'C:/Windows'))/'Fonts'/dict(heavy='impact.ttf', italic='georgiai.ttf')[font]
        if not p.is_file(): raise ValueError(f'The font {p.name} is not on this computer. Use sans or serif')
        return str(p)
    if font == 'script':
        p = Path(os.environ.get('WINDIR', 'C:/Windows'))/'Fonts/SCRIPTBL.TTF'
        if not p.is_file(): raise ValueError('The calligraphy font Script MT Bold is not on this computer. Use serif, or ask the creator about another font')
        return str(p)
    return str(fonts/('georgia.ttf' if font == 'serif' else 'arialbd.ttf'))


def paint(c):
    c = c.strip()
    if re.fullmatch('#[0-9a-fA-F]{4}', c): c = '#'+''.join(x*2 for x in c[1:])
    return ImageColor.getcolor(c, 'RGBA')


def lettered(size, items, font, color, z):
    """Letters on their way, each turned, moved and squeezed by itself: (piece, x, y, pose) with x and y where its line begins."""
    page, up, down = Image.new('RGBA', size, (0, 0, 0, 0)), *font.getmetrics()
    for s, x, y, (seen, dy, scale, upright, turn), style in items:
        if seen <= 0: continue
        w, h, m = font.getlength(s), up+down, round(font.size)
        one = Image.new('L', (round(w)+2*m, round(h)+2*m))
        ImageDraw.Draw(one).text((m, m), s, fill=round(255*seen), font=font)
        ox, oy = {'turn': (0, .8), 'stand': (.5, .82)}.get(style, (.5, .55))
        cx, cy = m+ox*w, m+oy*h
        a, sx, sy = np.radians(turn), 1/max(scale, .01), 1/max(scale*upright, .01)
        # The way back from the finished picture to the letter, turning and squeezing around its own point.
        c, d = np.cos(a), np.sin(a)
        one = one.transform(one.size, Image.AFFINE, (c*sx, d*sx, cx-(c*cx+d*cy)*sx, -d*sy, c*sy, cy-(-d*cx+c*cy)*sy), Image.BICUBIC)
        ink = Image.new('RGBA', one.size, color)
        ink.putalpha(one)
        whole = Image.new('RGBA', size, (0, 0, 0, 0))
        whole.paste(ink, (round(x)-m, round(y+dy*font.size)-m))
        page = Image.alpha_composite(page, whole)
    return page


def ride(l, z, at, pad):
    """Words along a line, letter by letter as the browser sets them. Letters past either end are left out."""
    font, points = ImageFont.truetype(face(l.get('font')), max(1, round(l.get('fontSize', 60)*z))), l['path']
    whole, x = moves.length(points), value(l.get('keyframes', {}).get('along'), at, 0)
    size = (round(l.get('width', 1)*z)+2*pad, round(l.get('height', 1)*z)+2*pad)
    items = Image.new('L', size)
    for ch in l['text']:
        w = font.getlength(ch)/z
        mid = x+w/2
        x += w
        if not 0 <= mid <= whole: continue
        near = moves.cut(points, max(0, mid-1), min(whole, mid+1))
        a, b = near[0], near[-1]
        m = font.size*2
        one = Image.new('L', (2*m, 2*m))
        ImageDraw.Draw(one).text((m, m), ch, fill=255, font=font, anchor='ms')
        one = one.rotate(-np.degrees(np.arctan2(b[1]-a[1], b[0]-a[0])), Image.BICUBIC)
        spot = Image.new('L', size)
        spot.paste(one, (round(pad+(a[0]+b[0])/2*z)-m, round(pad+(a[1]+b[1])/2*z)-m))
        items = ImageChops.lighter(items, spot)
    out = Image.new('RGBA', size, paint(l.get('color', '#fff')))
    out.putalpha(items)
    return out, l.get('width', 1), l.get('height', 1)


def brushed(size, strokes, thickness, seed, drawn, z, off=0):
    """Where a wide brush has been, as a mask, and the marks themselves."""
    mask, marks = Image.new('L', size), list(moves.hairs(strokes, thickness, seed or 1, drawn))
    pen = ImageDraw.Draw(mask)
    for points, _, wide in marks: pen.line([(off+x*z, off+y*z) for x, y in points], fill=255, width=max(1, round(wide*z)), joint='curve')
    return mask, marks


def painted(size, brush, p, z=1, off=0):
    """How much of a picture has been painted on, as a mask. The last dry gaps close at the end."""
    if p >= 1: return Image.new('L', size, 255)
    mask, _ = brushed(size, brush['strokes'], brush['thickness'], brush.get('seed'), p/.85, z, off)
    return mask.point(lambda v: max(v, round(255*max(0, (p-.8)/.2))))


def tile(l, kind, z, drawn, assets, at=10**6):
    """One overlay on its own, z times its size in the film, with empty space around it. Returns it with the box it fills. at is its own frame."""
    pad = round(70*z)
    if kind == 'text' and l.get('path'): return ride(l, z, at, pad)
    if kind == 'text':
        size, serif = l.get('fontSize', 60), l.get('font') == 'serif'
        font, gap = ImageFont.truetype(face(l.get('font')), max(1, round(size*z)), index=1 if l.get('font') == 'hindi' else 0), l.get('letterSpacing', 0)*z
        long = lambda s: font.getlength(s)+gap*len(s)
        lines = []
        for part in l['text'].split('\n'):
            line = ''
            for word in part.split(' '):
                if l.get('width') and line and long(line+' '+word) > l['width']*z: lines, line = lines+[line], word
                else: line = (line+' '+word).strip()
            lines.append(line)
        w, step = l['width']*z if l.get('width') else max(map(long, lines)), 1.1*size*z
        h = step*len(lines)
        mask = Image.new('L', (round(w)+2*pad, round(h)+2*pad))
        edge, rim = Image.new('L', mask.size), round(l.get('outline', 0)*z)
        around = ImageDraw.Draw(edge)
        pen, rise = ImageDraw.Draw(mask), (step-sum(font.getmetrics()))/2
        r, way, n = l.get('reveal'), [], 0
        pose = lambda i: moves.pose(r['style'], (at-r['starts'][i]+1)/r['length'])
        for i, line in enumerate(lines):
            x = pad+dict(center=.5, right=1).get(l.get('align'), 0)*(w-long(line))
            if r and r['by'] == 'words':
                for word in line.split(' '):
                    if word:
                        way.append((word, x, pad+i*step+rise, (lambda q: (q[0], q[2], q[3], q[4], q[5]))(pose(n)), r['style']))
                        n += 1
                    x += long(word+' ')
                continue
            if typefaces.whole(l.get('font'), line):       # its letters join, so a line is drawn whole
                pen.text((x, pad+i*step+rise), line, fill=255, font=font)
                if rim: around.text((x, pad+i*step+rise), line, fill=255, font=font, stroke_width=rim)
                continue
            for ch in line:
                if r and ch != ' ':
                    q, n = pose(n), n+1
                    if q[0] < 1 or q[2:] != (0, 1, 1, 0):
                        way.append((ch, x, pad+i*step+rise, (q[0], q[2], q[3], q[4], q[5]), r['style']))
                        x += font.getlength(ch)+gap
                        continue
                pen.text((x, pad+i*step+rise), ch, fill=255, font=font)
                if rim: around.text((x, pad+i*step+rise), ch, fill=255, font=font, stroke_width=rim)
                x += font.getlength(ch)+gap
        out = Image.new('RGBA', mask.size, (0, 0, 0, 0))
        flying = lettered(out.size, way, font, paint(l.get('color', '#fff')), z) if way else None
        if l.get('shadow') is not False: out.putalpha(ImageChops.offset(ImageChops.lighter(mask, flying.getchannel('A')) if way else mask, 0, round(4*z)).filter(ImageFilter.GaussianBlur(9*z)).point(lambda v: round(v*.73)))
        if rim:
            dark = Image.new('RGBA', mask.size, (0, 0, 0, 255))
            dark.putalpha(edge)
            out = Image.alpha_composite(out, dark)
        ink = Image.new('RGBA', mask.size, paint(l.get('color', '#fff')))
        ink.putalpha(mask)
        out = Image.alpha_composite(out, ink)
        if way: out = Image.alpha_composite(out, flying)
        return out, w/z, h/z
    w, h = l.get('width', 200), l.get('height', 100)
    out = Image.new('RGBA', (round(w*z)+2*pad, round(h*z)+2*pad), (0, 0, 0, 0))
    pen, own, at = ImageDraw.Draw(out), at, lambda x, y: (pad+x*z, pad+y*z)
    if kind == 'image':
        im = Image.open(assets/l['file']).convert('RGBA')
        fit = max(w*z/im.width, h*z/im.height)
        im = im.resize((round(im.width*fit), round(im.height*fit)))
        x, y = (im.width-round(w*z))//2, (im.height-round(h*z))//2
        out.paste(im.crop((x, y, x+round(w*z), y+round(h*z))), (pad, pad))
        if l.get('strokes') and drawn < 1: out.putalpha(ImageChops.multiply(out.getchannel('A'), painted(out.size, l, drawn, z, pad)))
        return out, w, h
    if l['shape'] == 'part':        # not an imitation: the engine itself drew these
        import parts
        out.paste(parts.picture(assets.parent, l, own).resize((max(1, round(w*z)), max(1, round(h*z))), Image.LANCZOS), (pad, pad))
        return out, w, h
    color, shape = paint(l.get('color', '#f4d286')), l['shape']
    if shape == 'card':
        dark = Image.new('RGBA', out.size, (0, 0, 0, 0))
        ImageDraw.Draw(dark).rounded_rectangle([*at(0, 20), *at(w, h+20)], 24*z, fill=(0, 0, 0, 136))
        out = dark.filter(ImageFilter.GaussianBlur(22*z))
        ImageDraw.Draw(out).rounded_rectangle([*at(0, 0), *at(w, h)], 24*z, fill=paint(l.get('background', '#27332e')), outline=color, width=max(1, round(3*z)))
    elif shape == 'paint':
        for a, b, c, thick in bristles(w, h, l['color'], drawn):
            pen.line([at(*a), at(*b)], fill=c, width=max(1, round(thick*z)))
            for x, y in (at(*a), at(*b)): pen.ellipse([x-thick*z/2, y-thick*z/2, x+thick*z/2, y+thick*z/2], fill=c)
    elif shape == 'brush':
        base = np.array(ImageColor.getrgb(l['color']))
        for points, tone, wide in brushed((1, 1), l['strokes'], l.get('thickness', 90), l.get('seed'), drawn, z)[1]:
            c = base*.94 if tone < .25 else base*.8+51 if tone > .75 else base
            pen.line([at(*q) for q in points], fill=(*(int(v+.5) for v in c), 255), width=max(1, round(wide*z)), joint='curve')
    elif shape == 'circle': pen.ellipse([*at(0, 0), *at(w, h)], outline=color, width=max(1, round(8*z)))
    else:
        paths = dict(underline=[[(5, h/2), (w-5, h/2)]], check=[[(10, h*.55), (w*.38, h-10), (w-10, 10)]], arrow=[[(10, h-10), (w-15, 15)], [(w*.53, 15), (w-15, 15), (w-15, h*.5)]], pen=l.get('strokes'))[shape]
        thick = (l.get('thickness', 14) if shape == 'pen' else 8 if shape == 'underline' else 12)*z
        left = drawn*sum(np.hypot(b[0]-a[0], b[1]-a[1]) for p in paths for a, b in zip(p, p[1:]))
        for p in paths:
            for a, b in zip(p, p[1:]):
                n = np.hypot(b[0]-a[0], b[1]-a[1])
                part = min(1, left/n) if n else 0
                left = max(0, left-n)
                if part <= 0: continue
                ends = [at(*a), at(a[0]+(b[0]-a[0])*part, a[1]+(b[1]-a[1])*part)]
                pen.line(ends, fill=color, width=max(1, round(thick)))
                for x, y in ends: pen.ellipse([x-thick/2, y-thick/2, x+thick/2, y+thick/2], fill=color)
    return out, w, h


def overlays(im, t, frame, assets):
    """Draw the text, graphics and pictures that lie over the film at this frame."""
    f = 2*im.width/t['project']['width']   # drawn at twice the size, then made smaller for clean edges
    page = None
    layers = [(l.get('z', 0), i, tr['kind'], l) for i, tr in enumerate(t['tracks']) if tr['kind'] in ('image', 'graphics', 'text') for l in tr['layers'] if l['startFrame'] <= frame < l['startFrame']+l['durationFrames']]
    under = [x for x in layers if x[3].get('behind')]
    for item in [*under, None, *sorted((x for x in layers if not x[3].get('behind')), key=lambda x: x[:2])] if under else sorted(layers, key=lambda x: x[:2]):
        if item is None:
            mask = person(t, frame, assets, page.width)     # the person is laid back over what goes behind them
            if mask: page.paste(im.convert('RGBA').resize(page.size, Image.LANCZOS), (0, 0), mask)
            continue
        _, _, kind, l = item
        if page is None: page = im.convert('RGBA').resize((im.width*2, im.height*2), Image.LANCZOS)
        at, k = frame-l['startFrame'], l.get('keyframes', {})
        a, b = arrive(l.get('entrance'), at, l['durationFrames']), arrive(l.get('exit'), at, l['durationFrames'], True)
        grow = value(k.get('scale'), at, 1)*a[3]*b[3]
        pic, w, h = tile(l, kind, f*grow, a[4]*b[4], assets, at)
        seen = value(k.get('opacity'), at, l.get('opacity', 1))*a[0]*b[0]
        pic.putalpha(pic.getchannel('A').point(lambda v: round(v*seen)))
        rush = sum(16*abs(q[1])/420 if (l.get(side) or {}).get('preset') == 'swish' else 10*abs(q[1])/150 for q, side in ((a, 'entrance'), (b, 'exit')) if (l.get(side) or {}).get('preset') in ('swish', 'flick'))
        if rush: pic = pic.filter(ImageFilter.GaussianBlur(rush*f))
        turn = value(k.get('rotate'), at, 0)
        if turn: pic = pic.rotate(-turn, Image.BICUBIC, expand=True)
        x, y = value(k.get('x'), at, l.get('x', 0))+a[1]+b[1]+w/2, value(k.get('y'), at, l.get('y', 0))+a[2]+b[2]+h/2
        whole = Image.new('RGBA', page.size, (0, 0, 0, 0))
        whole.paste(pic, (round(x*f-pic.width/2), round(y*f-pic.height/2)))
        page = Image.alpha_composite(page, whole)
    return im if page is None else page.convert('RGB').resize(im.size, Image.LANCZOS)


def moments(t, r):
    """Which frames of a shot to draw: its start, middle and end, and where something new has just arrived."""
    at = {min(1, r['frames']-1), r['frames']//2, max(0, r['frames']-2)}
    ready = sorted({l['startFrame']+(l.get('entrance') or {}).get('durationFrames', 0)+moves.done(l)+1-r['start'] for tr in t['tracks'] if tr['kind'] in ('image', 'graphics', 'text') for l in tr['layers']})
    fly = next((l for tr in t['tracks'] if tr['kind'] == 'text' for l in tr['layers'] if (l.get('entrance') or {}).get('preset') in ('swish', 'flick') and 0 <= l['startFrame']-r['start'] < r['frames']), None)
    if fly:         # every phrase once, complete and at rest, just before it leaves
        at = {min(1, r['frames']-1), max(0, r['frames']-2)}
        ends = {l['startFrame']+l['durationFrames']-(l.get('exit') or {}).get('durationFrames', 0)-2-r['start'] for tr in t['tracks'] if tr['kind'] == 'text' for l in tr['layers']}
        at |= {f for f in ends if 0 < f < r['frames']}
        at.add(fly['startFrame']-r['start']+max(1, fly['entrance']['durationFrames']//3))    # one picture of it flying in
    if any(len(l.get('keyframes', {}).get('rotate', [])) > 9 and r['start'] <= l['startFrame'] < r['start']+r['frames'] for tr in t['tracks'] if tr['kind'] == 'text' for l in tr['layers']):
        at |= {round(r['frames']*q/8) for q in range(1, 8)}      # words that travel are followed on their way
    at |= {l['startFrame']+moves.done(l)//2-r['start'] for tr in t['tracks'] if tr['kind'] == 'text' for l in tr['layers'] if l.get('reveal') and r['start'] <= l['startFrame'] < r['start']+r['frames']}     # one picture while they land
    at |= {l['startFrame']+k['frame']-r['start'] for tr in t['tracks'] if tr['kind'] != 'audio' for l in tr['layers'] if l.get('mask') for ks in l['mask'].get('keyframes', {}).values() if len(ks) > 1 for k in [ks[len(ks)//2]] if 0 < l['startFrame']+k['frame']-r['start'] < r['frames']}     # a mask on its way
    for f in ready:
        if 0 < f < r['frames'] and len(at) < 7 and min(abs(f-x) for x in at) >= 5: at.add(f)
    if not fly:     # a long shot is drawn at least once a second, up to nine pictures, so the page does not skip what happens in it
        fps = t['project']['fps']
        if r['start']+r['frames'] >= t['project'].get('durationFrames', 10**9) and t['project'].get('fadeOut'):
            at.add(max(0, r['frames']-t['project']['fadeOut']-1))       # the last clear picture before black
        while len(at) < 9:
            row = sorted(at)
            gap, x = max((b-a, a) for a, b in zip(row, row[1:])) if len(row) > 1 else (0, 0)
            if gap <= fps: break
            at.add(x+gap//2)
    return sorted(at)


def layered(t, frame):
    """Whether something is on screen that only the renderer can draw: a mask, a group or a second video."""
    here = lambda l: l['startFrame'] <= frame < l['startFrame']+l['durationFrames']
    return any(here(l) and (l.get('mask') or l.get('group') or tr['kind'] == 'image' and 'sourceStartFrame' in l) for tr in t['tracks'] if tr['kind'] != 'audio' for l in tr['layers'])


def drawn(job, t, frames, clips=()):
    """These film frames, and these short silent stretches (first, last), as the renderer draws them at half size. They are kept by
    section, so a new version of the film draws only the sections that changed. A stretch stays inside one section."""
    import sections, parts
    from runtime_paths import chrome, root
    job = Path(job).resolve()
    quiet = dict(t, tracks=[tr for tr in t['tracks'] if tr['kind'] != 'audio'])
    work, out, pieces, moves_ = job/('board-'+uuid.uuid4().hex[:8]), {}, [], []
    for n, (a, b) in enumerate(sections.split(quiet)):
        want, runs = sorted({f for f in frames if a <= f < b}), sorted({c for c in clips if a <= c[0] < b})
        if not want and not runs: continue
        p = sections.part(quiet, a, b)
        folder = job/'board'/sections.key(p, job/'assets', .5, {})
        out.update({f: folder/f'{f-a}.png' for f in want})
        out.update({c: folder/f'{c[0]-a}-{c[1]-a}.mp4' for c in runs})
        left = [f for f in want if not out[f].exists()]
        if left:
            pieces.append(dict(name=f'pictures {n}', timeline=p, out=str(work/str(n)), stills=[f-a for f in left]))
            moves_ += [(work/str(n)/f'at-{f-a}.png', out[f]) for f in left]
        for c in runs:
            if out[c].exists(): continue
            made = work/f'{n}-{out[c].name}'
            pieces.append(dict(name=f'clip {n}', timeline=p, out=str(made), range=[c[0]-a, c[1]-a]))
            moves_.append((made, out[c]))
    if pieces:
        parts.lettering(job)
        work.mkdir()
        try:
            for x in pieces:
                if 'stills' in x: Path(x['out']).mkdir()
            (work/'work.json').write_text(json.dumps(dict(assets=str(job/'assets'), chrome=str(chrome), scale=.5, parts={n: str(f) for n, f in parts.code(t, job/'assets').items()}, pieces=pieces)), encoding='utf8')
            r = subprocess.run(['node', 'scripts/sections.cjs', str(work/'work.json')], cwd=root, env=parts.tools(work), capture_output=True, text=True, encoding='utf8', errors='replace', timeout=900)      # the renderer leaves copies of the clips in its temporary folder, so that folder goes too
            if r.returncode: raise ValueError(f'The storyboard pictures could not be drawn: {r.stderr.strip()[:600]}')
            for made, kept in moves_:
                kept.parent.mkdir(parents=True, exist_ok=True)
                if made.suffix == '.mp4':       # smaller, because the page carries it inside
                    small = made.with_suffix('.small.mp4')
                    subprocess.run([str(ff), '-y', '-v', 'error', '-i', str(made), '-an', '-c:v', 'libx264', '-crf', '27', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', str(small)], check=True, capture_output=True)
                    made = small
                made.replace(kept)
        finally: parts.tidy(work)
    return out


def small(path, project):
    return Image.open(path).convert('RGB').resize((CW, round(CW*project['height']/project['width'])), Image.LANCZOS)


JOINED = dict(flash='a flash', leak='warm light passes over', whip='the camera swings across', zoom='a rush through into the next picture', match='one shape becomes another',
              object='something passes, and behind it the picture has changed', dissolve='one picture melts into the next', wipe='the next picture wipes over the last', brush='the next picture is painted on')
LONGEST, SHARE, MOST, EACH = 4, .4, 8, 2      # seconds of one sample, share of the film, samples, and samples of one kind


def moving(t, plan=None):
    """Where a still picture cannot say what happens: [(first frame, last frame, why)], and how many more such places there are.
    The shot the story turns on comes first, then animation and masks, joins, and last words and the camera."""
    import sections, story
    fps, total, scenes = t['project']['fps'], t['project']['durationFrames'], t['scenes']
    layers = [(tr['kind'], l) for tr in t['tracks'] if tr['kind'] != 'audio' for l in tr['layers']]
    turn, found = (((story.mapped(plan) if plan else None) or {}).get('turn') or {}).get('sceneId'), []
    def add(rank, kind, why, shot, at, a, b): found.append((rank-(3 if shot == turn else 0), at, a, b, kind, why))
    def last(k): return max((x['frame'] for ks in (k or {}).values() for x in ks), default=0)
    def far(l, *names): return max((max(v)-min(v) for n in names if (v := [x['value'] for x in (l.get('keyframes') or {}).get(n, [])])), default=0)
    opens = {l['sceneId']: l for _, l in layers if l['id'] == 'open-'+l['sceneId']}
    for s in scenes[1:]:
        c, e, lap = s['startFrame'], s.get('cutEffect'), s.get('transitionIn')
        if s['id'] in opens: add(1, 'open', 'the next picture opens through the last one', s['id'], c, c-9, c+opens[s['id']]['durationFrames']+9)
        elif lap: add(1, lap['type'], JOINED.get(lap['type'], lap['type']), s['id'], c, c-9, c+lap['overlapFrames']+9)
        elif e: add(1, e['type'], JOINED.get(e['type'], e['type']), s['id'], c, c-e.get('before', 6)-9, c+e.get('after', 9)+9)
    for e in (plan or {}).get('steady', []):
        s = next((s for s in scenes if s['id'] == e['sceneId']), None)
        if s and len(e.get('speed') or []) > 1: add(1, 'speed', 'the speed changes', s['id'], s['startFrame'], s['startFrame'], s['startFrame']+s['durationFrames'])
    for g in t.get('groups', []):
        own = [l for _, l in layers if l.get('group') == g['id']]
        a = min(l['startFrame'] for l in own)
        add(1, 'group', 'several things move as one', own[0]['sceneId'], a, a-3, a+max(last(g.get('keyframes')), last((g.get('mask') or {}).get('keyframes')))+12)
    for kind, l in layers:
        if l['id'] == 'open-'+l['sceneId'] or l.get('group'): continue
        a, end, enter, stop = l['startFrame'], l['startFrame']+l['durationFrames'], l.get('entrance') or {}, last(l.get('keyframes'))
        def say(rank, name, why, frm, to): add(rank, name, why, l['sceneId'], a, frm, min(to, end+6))
        if l.get('shape') == 'part': say(0, 'part', f"the animation made for this film, {l['part']}", a, end)
        elif l.get('mask'): say(0, 'mask', 'the picture is seen through '+dict(person='a person', text='words').get(l['mask']['kind'], 'a shape'), a-6, a+last(l['mask'].get('keyframes'))+12 if last(l['mask'].get('keyframes')) else end)
        elif kind == 'visual':
            if far(l, 'scale') > .12 or far(l, 'rotate') > 2 or far(l, 'tiltX', 'tiltY') > 3: say(4, 'camera', 'the picture moves in, out or leans', a, a+stop+9)
        elif kind == 'image' and 'sourceStartFrame' in l: say(2, 'second video', 'two videos at once', a-6, a+2*fps)
        elif l.get('path'): say(2, 'path', 'words travel along a line', a, a+stop+9)
        elif l.get('reveal'): say(3, 'reveal', 'words land one after another', a-3, a+moves.done(l)+12)
        elif enter.get('preset') == 'draw': say(3, 'draw', 'something is drawn while you watch', a-3, a+enter.get('durationFrames', 0)+12)
        elif far(l, 'x', 'y') > 60 or far(l, 'scale') > .1 or far(l, 'rotate') > 5: say(3, 'travel', 'something moves over the picture', a-3, a+stop+9)
        elif l.get('behind'): say(3, 'behind', 'something passes behind a person', a, a+2*fps)
    spans, out, kinds, more, left = sections.split(dict(t, tracks=[tr for tr in t['tracks'] if tr['kind'] != 'audio'])), [], {}, 0, SHARE*total
    for _, at, a, b, kind, why in sorted(found, key=lambda x: x[:2]):
        lo, hi = next((x, y) for x, y in spans if x <= at < y)      # never over a plain cut, which a picture shows just as well
        a = max(lo, a)
        b = min(hi, max(b, a+fps), a+LONGEST*fps)
        a = max(lo, min(a, b-fps))
        same = next((c for c in out if min(b, c[1])-max(a, c[0]) > .3*min(b-a, c[1]-c[0]) and max(b, c[1])-min(a, c[0]) <= LONGEST*fps), None)
        if same:        # one sample shows both
            left += same[1]-same[0]
            same[0], same[1] = min(a, same[0]), max(b, same[1])
            left -= same[1]-same[0]
            if why not in same[2]: same[2].append(why)
        elif len(out) < MOST and kinds.get(kind, 0) < EACH and b-a <= left:
            out.append([a, b, [why]])
            kinds[kind], left = kinds.get(kind, 0)+1, left-(b-a)
        else: more += 1
    return [(a, b-1, ', and '.join(w)) for a, b, w in sorted(out)], more


def still(job, t, frame, visual=None):
    """One planned picture of the film as a viewer would see it, before anything is rendered."""
    if layered(t, frame): return small(drawn(job, t, [frame])[frame], t['project'])
    s = next(s for s in reversed(t['scenes']) if s['startFrame'] <= frame)
    layer = (visual or {l['sceneId']: l for tr in t['tracks'] if tr['kind'] == 'visual' for l in tr['layers']})[s['id']]
    im, left = picture(layer, job/'assets', t['project'], frame-s['startFrame']), effects.edges(t['project'], frame)
    if left < 1: im = im.point(lambda v: round(v*left))
    return overlays(im, t, frame, job/'assets')


def waits(plan, t):
    """A thin line for each question, from where it opens to where it is answered."""
    import story
    holds, fps, total = story.mapped(plan), t['project']['fps'], t['project']['durationFrames']
    if not holds: return ''
    e, out = lambda s: html.escape(str(s), quote=True), ''
    for q in story.timed(holds, t['scenes'], fps):
        if q['opens'] is None: continue
        a, b = q['opens']*fps/total*100, (q['paid'] if q['paid'] is not None else total/fps)*fps/total*100
        when = f"opens at {clock(round(q['opens']*fps), fps)}, "+(f"answered at {clock(round(q['paid']*fps), fps)}" if q['paid'] is not None else 'never answered')
        out += f"<div class='wait{' big' if q['big'] else ''}'><i style='margin-left:{a:.1f}%;width:{max(1, b-a):.1f}%'></i><small><b>{e(q['ask'])}</b> {when}</small></div>"
    return f"<section class='waits' aria-label='What the viewer is waiting for'><small>What the viewer is waiting for</small>{out}</section>"


def chance(n):
    v = np.sin(n*12.9898)*43758.5453
    return float(v-np.floor(v))


def bristles(w, h, color, drawn):
    """The brush marks of a painted block, the same as Paint in engine/index.jsx: from, to, colour, thickness."""
    rows, hairs = max(2, int(h/90+.5)), 12
    gap, base = h/rows/hairs, np.array(ImageColor.getrgb(color))
    for r in range(rows):
        for b in range(hairs):
            n = r*hairs+b+1
            reach = max(0, min(1, (drawn*rows-r)*1.15-.15*chance(n+500)))
            if reach <= 0: continue
            a, z, y, tone = w*.05*chance(n), w-w*.05*chance(n+100), (b+.5)*gap+r*h/rows, chance(n+200)
            start = z if r % 2 else a
            end = start+(a-z if r % 2 else z-a)*reach
            c = base*.94 if tone < .25 else base*.8+51 if tone > .75 else base
            yield (start, y+(start-a)*.012), (end, y+(end-a)*.012), (*(int(v+.5) for v in c), 255), gap*1.9


def corners(layer, project, frame):
    """Where the corners of a leaning picture land in the film."""
    w, h = project['width'], project['height']
    return land(layer, project, frame, np.array([(-w/2, -h/2), (w/2, -h/2), (w/2, h/2), (-w/2, h/2)]))


def land(layer, project, frame, points):
    """Where points of a picture, counted from its middle, land in the film. A leaning picture is seen from 1.5 widths away."""
    k, w, h = layer.get('keyframes', {}), project['width'], project['height']
    a, b, r = (np.radians(value(k.get(n), frame, 0)) for n in ('tiltX', 'tiltY', 'rotate'))
    p = np.asarray(points, float)*value(k.get('scale'), frame, 1)
    x, y = p[:, 0]*np.cos(r)-p[:, 1]*np.sin(r), p[:, 0]*np.sin(r)+p[:, 1]*np.cos(r)
    x, z = x*np.cos(b), -x*np.sin(b)
    y, z = y*np.cos(a)-z*np.sin(a), y*np.sin(a)+z*np.cos(a)
    x, y, near = x+value(k.get('x'), frame, layer.get('x', 0)), y+value(k.get('y'), frame, layer.get('y', 0)), 1.5*w/(1.5*w-z)
    return np.stack([x*near+w/2, y*near+h/2], 1)


def bare(layer, project, flat=False):
    """The first frame where a leaning or turned picture does not fill the film, or None. flat checks level pictures too."""
    k = layer.get('keyframes', {})
    if layer.get('objectFit') == 'contain' and not flat: return None      # a whole picture lies on the film's own colour, so its edges are meant to show
    if layer.get('backdrop') or not flat and not any(k.get(n) for n in ('tiltX', 'tiltY', 'rotate')): return None
    w, h = project['width'], project['height']
    for f in range(layer['durationFrames']):
        c = corners(layer, project, f)
        d = np.roll(c, -1, 0)-c
        for x, y in ((0, 0), (w, 0), (w, h), (0, h)):
            if (d[:, 0]*(y-c[:, 1])-d[:, 1]*(x-c[:, 0]) < 0).any(): return f
    return None


def lean(im, layer, project, frame, wide):
    """A picture leaning in space, drawn as the renderer draws it."""
    height, f = round(wide*project['height']/project['width']), wide/project['width']
    big = 3   # work larger, so a close view stays sharp
    fit = (min if layer.get('objectFit') == 'contain' else max)(wide*big/im.width, height*big/im.height)
    flat = Image.new('RGB', (wide*big, height*big), project.get('background', '#14140f'))
    im = colour(im.resize((round(im.width*fit), round(im.height*fit)), Image.LANCZOS), layer, frame)
    flat.paste(im, ((flat.width-im.width)//2, (flat.height-im.height)//2))
    src = [(0, 0), (flat.width, 0), flat.size, (0, flat.height)]
    rows, right = [], []
    for (x, y), (u, v) in zip(corners(layer, project, frame)*f*2, src):
        rows += [[x, y, 1, 0, 0, 0, -u*x, -u*y], [0, 0, 0, x, y, 1, -v*x, -v*y]]
        right += [u, v]
    turn, size = np.linalg.solve(rows, right), (wide*2, height*2)
    back = Image.new('RGB', size, project.get('background', '#14140f'))
    mask = Image.new('L', flat.size, 255)
    if layer.get('backdrop'):
        soft = flat.resize((round(size[0]*1.2), round(size[1]*1.2))).filter(ImageFilter.GaussianBlur(48*f*2)).point(lambda v: v//2)
        back.paste(soft, ((size[0]-soft.width)//2, (size[1]-soft.height)//2))
        mask = Image.new('L', flat.size)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, flat.width-1, flat.height-1], 24*f*big, fill=255)
    mask = mask.transform(size, Image.PERSPECTIVE, turn, Image.BICUBIC)
    if layer.get('backdrop'):
        shade = Image.new('L', size)
        shade.paste(mask, (0, round(40*f*2)))
        back.paste('black', (0, 0), shade.filter(ImageFilter.GaussianBlur(45*f*2)).point(lambda v: round(v*.8)))
    page = Image.composite(flat.transform(size, Image.PERSPECTIVE, turn, Image.BICUBIC), back, mask)
    return page.resize((wide, height), Image.LANCZOS)


def person(t, frame, assets, wide):
    """Where the cut-out person is in this film frame, as a mask, or None."""
    l = next((l for tr in t['tracks'] if tr['kind'] == 'visual' for l in tr['layers'] if l.get('cutout') and l['startFrame'] <= frame < l['startFrame']+l['durationFrames']), None)
    if not l: return None
    raw = subprocess.run([str(ff), '-v', 'error', '-c:v', 'libvpx-vp9', '-ss', f"{(frame-l['startFrame'])/t['project']['fps']:.4f}", '-i', str(assets/l['cutout']), '-frames:v', '1', '-vf', 'alphaextract', '-c:v', 'png', '-f', 'image2pipe', '-'], capture_output=True, check=True).stdout
    keep = {k: v for k, v in l.get('keyframes', {}).items() if k in ('x', 'y', 'scale', 'rotate', 'tiltX', 'tiltY')}
    plain = {k: v for k, v in l.items() if k not in ('filter', 'backdrop')} | dict(keyframes=keep)
    return lay(Image.open(io.BytesIO(raw)).convert('RGB'), plain, dict(t['project'], background='#000000'), frame-l['startFrame'], wide).convert('L')


def embed(im):
    out = io.BytesIO()
    im.save(out, 'JPEG', quality=82)
    return 'data:image/jpeg;base64,'+base64.b64encode(out.getvalue()).decode()


def words(plan):
    """The shot notes a plan must carry so that the page can explain itself."""
    for item in plan['decisions']['treatment']:
        if 'shots' in item:
            return {s['sceneId']: s for s in item['shots']}
    return {}


def look(layer, made=None):
    """Framing and colour of a shot, so a new version can say when they change. A steadied copy is already cropped,
    so its framing is in the settings it was made with."""
    k = layer.get('keyframes', {})
    crop = dict(crop=[made['closer'], *([x, y] for _, x, y in made['focus'])]) if made else {}
    return dict(**crop, view=[[q['value'] for q in k.get(p, [])] or [d] for p, d in (('scale', 1), ('x', 0), ('y', 0))], colour=layer.get('filter') or '')


def summary(t, notes, calm={}, loud={}, named={}):
    """One readable row per shot, all taken from the timeline that would be rendered."""
    fps = t['project']['fps']
    layers = {tr['kind']: tr['layers'] for tr in t['tracks']}
    visual = {l['sceneId']: l for l in layers.get('visual', [])}
    rows = []
    for i, s in enumerate(t['scenes']):
        a, n = s['startFrame'], s['durationFrames']
        l, w = visual[s['id']], notes.get(s['id'], {})
        if not str(w.get('what', '')).strip() or not str(w.get('job', '')).strip():
            raise ValueError(f"Shot {s['id']} needs a plain description (what) and a purpose (job) in the plan's treatment shots")
        made = calm.get(l['file'])
        clip = made['file'] if made else l['file']
        over = lambda x: x['startFrame'] < a+n and x['startFrame']+x['durationFrames'] > a
        sound = []
        for x in filter(over, layers.get('audio', [])):
            at = [max(0, min(x['durationFrames']-1, a+o-x['startFrame'])) for o in (0, n//2, n-1)]
            v = [round(100*value(x.get('keyframes', {}).get('volume'), f, x.get('volume', 1))) for f in at]
            level = f'{v[0]}%' if max(v)-min(v) < 3 else ' → '.join(f'{q}%' for i, q in enumerate(v) if not i or q != v[i-1])
            sound.append((dict(bend='The clip\'s own sound, bending with the speed ', air='A made rush of air that follows the speed ', both='The clip\'s sound bending with the speed, plus a rush of air ')[made['sound']] if made and made.get('sound', 'silent') != 'silent' and x['file'] == steady.sound_name(made) else 'Sound from the clip ' if x['file'] == clip else f"The clip's sound, {loud[x['file']]['voice']['gain']:+.0f} dB, " if x['file'] in loud else f"Sound effect: {named[x['file']]} at {clock(x['startFrame'], fps)}, " if x['file'] in named else x['file']+' ')+level)
        drawn = [dict({k: v for k, v in x.items() if k != 'sceneId'}, startFrame=x['startFrame']-a) for k in ('text', 'graphics', 'image') for x in filter(over, layers.get(k, [])) if x['startFrame'] >= a]
        extra = [f"Text: {x['text']}" for x in filter(over, layers.get('text', []))]+[f"Handwriting: {x['text']}" if x.get('shape') == 'pen' and x.get('text') else f"{'Second video' if 'sourceStartFrame' in x else 'Graphic'}: {x.get('shape', x.get('file'))}" for k in ('graphics', 'image') for x in filter(over, layers.get(k, []))]
        opens = next((x for x in layers.get('image', []) if x['id'] == 'open-'+s['id']), None)
        if opens: extra = [f"Opens through the last picture, {dict(circle='in a circle', box='as an edge passes' if opens['mask'].get('feather') else 'like a curtain')[opens['mask']['kind']]}, over {opens['durationFrames']/fps:.1f} s"]+[x for x in extra if opens['file'] not in x]
        extra += [f"{'Everywhere but in' if x['mask'].get('invert') else 'Seen through'} {dict(circle='a circle', box='a box', points='a shape', brush='brush strokes', person='the person').get(x['mask']['kind']) or 'the words '+x['mask'].get('text', '')}: {x.get('text') or x.get('shape') or x.get('file')}" for k in ('visual', 'text', 'graphics', 'image') for x in filter(over, layers.get(k, [])) if x.get('mask') and x is not opens]
        join, effect = s.get('transitionIn'), s.get('cutEffect')
        start = l.get('sourceStartFrame', 0)/fps+(made['start'] if made else 0)
        rows.append(dict(id=s['id'], lap=join['overlapFrames'] if join else 0, n=i+1, start=a, frames=n, file=clip, steadied=bool(made and not made.get('hold')), source=[round(start, 2), round(start+(float(steady.source_at(made, n/fps)) if made else n*l.get('playbackRate', 1)/fps), 2)],
                         speed=[[round(x, 2), r] for x, r in made['speed']] if made and made.get('speed') else [], heard=made.get('sound') if made else None,
                         look=look(l, made), enter='Opens the film'+(f", from black over {t['project']['fadeIn']/fps:.2f} s" if t['project'].get('fadeIn') else '') if not i else f"{join['type'].capitalize()} over {join['overlapFrames']/fps:.2f} s" if join else effects.words(effect, fps) if effect else 'Straight cut',
                         leave=f"Fade to black over {t['project']['fadeOut']/fps:.2f} s" if s is t['scenes'][-1] and t['project'].get('fadeOut') else '',
                         why=w.get('effect', ''), sound=sound or ['Silent'], extra=extra, drawn=drawn, **{k: w.get(k, '') for k in ('title', 'what', 'job', 'joins', 'ask', 'ifRemoved')}))
    return rows


def changes(old, new):
    """What is different from the last version, in words."""
    key = lambda r: (r['file'], r['title'] or r['id'])
    a, b = {key(r): r for r in old}, {key(r): r for r in new}
    out = [f"Removed: {r['title'] or r['id']}" for k, r in a.items() if k not in b]
    for k, r in b.items():
        name = f"Shot {r['n']}, {r['title'] or r['id']}"
        if k not in a:
            out.append(name+': new')
            continue
        o, bits = a[k], []
        if o['frames'] != r['frames']: bits.append(f"length {o['frames']/30:.2f} s to {r['frames']/30:.2f} s")
        if o['source'][0] != r['source'][0]: bits.append(f"starts at {r['source'][0]} s of the clip instead of {o['source'][0]} s")
        if o['enter'] != r['enter']: bits.append(f"{o['enter']} to {r['enter']}")
        if o.get('leave', '') != r.get('leave', ''): bits.append(f"end: {o.get('leave') or 'plain'} to {r.get('leave') or 'plain'}")
        if o.get('steadied', False) != r['steadied']: bits.append('camera steadied' if r['steadied'] else 'camera no longer steadied')
        if o['sound'] != r['sound']: bits.append(f"sound {', '.join(o['sound'])} to {', '.join(r['sound'])}")
        if o.get('speed', []) != r['speed']: bits.append('speed changed')
        if o.get('look') and o['look'] != r['look']:
            p, q = o['look']['view'], r['look']['view']
            if p != q: bits.append(f"view {'closer' if q[0][0] > p[0][0] else 'wider' if q[0][0] < p[0][0] else 'shifted'} ({p[0][0]:g}x to {q[0][0]:g}x)")
            c, d = o['look'].get('crop'), r['look'].get('crop')
            # Pages drawn before crops were kept have nothing to compare with.
            if c and d and c != d: bits.append(f"view {'closer' if d[0] > c[0] else 'wider'} ({c[0]:g}x to {d[0]:g}x)" if c[0] != d[0] else 'view shifted')
            if o['look']['colour'] != r['look']['colour']: bits.append('colour changed')
        if o['extra'] != r['extra'] or o.get('drawn', r.get('drawn')) != r.get('drawn'): bits.append('text or graphics changed')
        if bits: out.append(f"{name}: {', '.join(bits)}")
    order = lambda rows, keep: [key(r) for r in rows if key(r) in keep]
    if order(old, b) != order(new, a): out.append('The order of the shots changed')
    return out or ['No change to picture, timing or sound. Descriptions only']


def ramp(r):
    """The speed of one shot as a small drawing."""
    if not r['speed']:
        return ''
    a, b = r['source']
    s, film, rate = steady.clock(r['speed'], a, b)
    y = lambda v: 74-60*(steady.np.log2(v)+2.4)/5.4
    pts = ' '.join(f'{8+264*film[i]/film[-1]:.0f},{y(rate[i]):.1f}' for i in range(0, len(s), max(1, len(s)//60)))
    rates = [v for _, v in r['speed']]
    said = ', then '.join(f'{v:g}×' for i, v in enumerate(rates) if not i or v != rates[i-1])
    return f"<figure class='ramp'><svg viewBox='0 0 280 80' role='img' aria-label='Speed over the shot: {said}'><line x1='8' x2='272' y1='{y(1):.0f}' y2='{y(1):.0f}'/><polyline points='{pts}'/></svg><figcaption>Speed: {said}. The thin line is normal speed</figcaption></figure>"


def strip(e, before, after, assets, project, cut):
    """Six approximate frames of a cut effect, drawn with the engine's arithmetic."""
    a, b = e['before'], e['after']
    at = sorted({-a, -max(1, a//3), -1, 0, max(1, b//4), b-1} if e['type'] != 'object' else {-1, 0, b//4, b//2, 3*b//4, b-1})
    out = []
    for k in at:
        layer = before if k < 0 else after
        im = picture(layer, assets, project, layer['durationFrames']+k if k < 0 else k)
        if e['type'] != 'object': im = effects.draw(im, e, k)
        elif k >= 0:
            # The shot before carries on, and the new one shows where the passing thing has been.
            im = Image.composite(im, picture(before, assets, project, before['durationFrames']+k), effects.uncovered(e, k, im.size))
        if e['type'] == 'zoom' and k in (-a, b-1):
            x, y = (e['aimOut'] if k < 0 else e['aimIn'])
            x, y = x*im.width, y*im.height
            pen = ImageDraw.Draw(im)
            for r, c in ((17, 'black'), (15, '#ffcf3f')):
                pen.ellipse((x-r, y-r, x+r, y+r), outline=c, width=3)
        out.append((cut+k, embed(im)))
    return out


def blend(join, before, after, assets, project, start):
    """Six frames of a dissolve, wipe or brush, drawn the way the renderer lays the second shot over the first."""
    n, out = join['overlapFrames'], []
    for k in sorted({round(q*(n-1)/5) for q in range(6)}):
        a, b = picture(before, assets, project, before['durationFrames']-n+k), picture(after, assets, project, k)
        mask = Image.new('L', a.size, round(255*k/n) if join['type'] == 'dissolve' else 0)
        if join['type'] == 'wipe' and k: ImageDraw.Draw(mask).rectangle((0, 0, round(a.width*k/n)-1, a.height), fill=255)
        if join['type'] == 'brush': mask = painted(a.size, join, k/n, a.width/project['width'])
        out.append((start+k, embed(Image.composite(b, a, mask))))
    return out


STYLE = """
:root{--bg:#f4f1ea;--ink:#23211d;--soft:#6d675c;--line:#d8d1c3;--card:#fffdf8;--mark:#b3401f;--field:#fff}
@media(prefers-color-scheme:dark){:root{--bg:#191816;--ink:#efeae0;--soft:#a59e90;--line:#3a372f;--card:#22201c;--mark:#ee8a63;--field:#191816}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 Georgia,serif}
main{max-width:1080px;margin:auto;padding:32px 20px 120px}h1{font-size:34px;line-height:1.15;margin:0 0 6px;text-wrap:balance}h2{font-size:21px;margin:0;line-height:1.25}
.lead{max-width:62ch;margin:0 0 4px}.soft,small{color:var(--soft)}.sans,button,small,.time,dt,.bar{font-family:'Segoe UI',system-ui,sans-serif}
.bar{display:flex;margin:26px 0 6px;height:46px;gap:2px}.bar a{background:var(--card);border:1px solid var(--line);color:inherit;text-decoration:none;font-size:13px;display:grid;place-items:center;min-width:0;overflow:hidden}
.bar a:hover,.bar a:focus-visible{border-color:var(--mark);color:var(--mark)}.ends{display:flex;justify-content:space-between}
.new{border-left:3px solid var(--mark);padding:2px 0 2px 14px;margin:22px 0}.new ul{margin:4px 0;padding-left:18px}.new dl{grid-template-columns:minmax(92px,190px) minmax(0,1fr);max-width:78ch}
article{display:grid;grid-template-columns:minmax(0,420px) minmax(0,1fr);gap:26px;padding:28px 0;border-top:1px solid var(--line);scroll-margin-top:10px}
.pics{display:grid;grid-template-columns:repeat(3,1fr);gap:5px;align-self:start}.pics img{width:100%;display:block}figure{margin:0}figcaption{font:12px 'Segoe UI',sans-serif;color:var(--soft);padding-top:3px;font-variant-numeric:tabular-nums}
.effect{grid-column:1/-1;border-left:3px solid var(--mark);padding-left:14px}.effect .six{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:5px;max-width:760px;margin-top:8px}.effect img{width:100%;display:block}.effect p{margin:0}
.clips{display:flex;flex-wrap:wrap;gap:10px;margin-top:12px}.clip{width:200px}.clip video{width:100%;display:block;background:#000}
.ramp{max-width:420px;margin-top:10px}.ramp svg{width:100%;background:var(--card)}.ramp line{stroke:var(--line)}.ramp polyline{fill:none;stroke:var(--mark);stroke-width:2.5}
.time{font-size:15px;font-variant-numeric:tabular-nums;color:var(--mark);margin:0 0 2px;font-weight:600}dl{display:grid;grid-template-columns:92px minmax(0,1fr);gap:5px 12px;margin:12px 0}dt{font-size:13px;color:var(--soft);padding-top:2px}dd{margin:0}
.ask{background:color-mix(in srgb,var(--mark) 11%,transparent);padding:8px 12px;margin:10px 0}label{display:block;font:13px 'Segoe UI',sans-serif;color:var(--soft)}
textarea{width:100%;min-height:52px;margin-top:4px;padding:8px 10px;font:15px/1.4 'Segoe UI',sans-serif;color:var(--ink);background:var(--field);border:1px solid var(--line);border-radius:4px;resize:vertical}
textarea:focus-visible,button:focus-visible{outline:2px solid var(--mark);outline-offset:1px}
.end{border-top:1px solid var(--line);padding-top:26px}.row{display:flex;flex-wrap:wrap;gap:10px;margin:14px 0}button{font-size:15px;padding:10px 18px;border-radius:4px;border:1px solid var(--ink);background:none;color:var(--ink);cursor:pointer}button.main{background:var(--ink);color:var(--bg)}
.waits{margin:16px 0 22px}.wait{margin-top:7px}.wait i{display:block;height:3px;background:var(--soft)}.wait.big i{background:var(--mark)}
.cuts{margin:26px 0}.cuts h3{margin:18px 0 4px;font-size:17px}.wide{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:15px}th{font:13px 'Segoe UI',sans-serif;color:var(--soft)}th,td{text-align:left;vertical-align:top;padding:7px 14px 7px 0;border-bottom:1px solid var(--line)}td a{color:var(--mark)}
@media(max-width:760px){article{grid-template-columns:1fr;gap:14px}.pics{max-width:420px}h1{font-size:28px}}
"""

SCRIPT = """
const $=s=>[...document.querySelectorAll(s)],out=document.getElementById('out'),say=document.getElementById('say'),key='storyboard-'+document.body.dataset.key;
let kept={};try{kept=JSON.parse(localStorage.getItem(key)||'{}')}catch(e){}
$('textarea[data-shot]').forEach(t=>{t.value=kept[t.dataset.shot]||'';t.oninput=()=>{kept[t.dataset.shot]=t.value;try{localStorage.setItem(key,JSON.stringify(kept))}catch(e){}}});
async function give(text){out.value=text;out.hidden=false;out.style.minHeight='150px';out.focus();out.select();let ok=false;try{await navigator.clipboard.writeText(text);ok=true}catch(e){try{ok=document.execCommand('copy')}catch(e){}}
say.textContent=ok?'Copied. Paste it into the chat.':'Select the text below, copy it and paste it into the chat.'}
document.getElementById('notes').onclick=()=>{const n=$('textarea[data-shot]').filter(t=>t.value.trim()).map(t=>t.dataset.shot+': '+t.value.trim());
if(!n.length){say.textContent='Write a note on any shot first.';return}give('Notes on storyboard version '+document.body.dataset.version+' of "'+document.body.dataset.title+'"\\n\\n'+n.join('\\n'))};
if('IntersectionObserver' in window&&!matchMedia('(prefers-reduced-motion: reduce)').matches){const see=new IntersectionObserver(es=>es.forEach(e=>e.isIntersecting?e.target.play().catch(()=>{}):e.target.pause()),{threshold:.6});$('video').forEach(v=>see.observe(v))}
const yes=more=>{if($('textarea[data-shot]').some(t=>t.value.trim())){say.textContent='You have notes above. Copy those first, or clear them to approve.';return}
give('I approve storyboard version '+document.body.dataset.version+' of "'+document.body.dataset.title+'". Make the preview.'+more)};
document.getElementById('approve').onclick=()=>yes('');
const repair=document.getElementById('repair');if(repair)repair.onclick=()=>yes(' You may also make small repairs yourself, at most twice, and list each one with the preview.');
"""


def cut_list(rows, cuts, fps):
    """What is said and what is left out, for a film cut from talking. Kept rows come from the timeline itself."""
    if not cuts: return ''
    e = lambda s: html.escape(str(s))
    kept = ''.join(f"<tr><td><a href='#shot{r['n']}'>{r['n']}</a></td><td>{e(r['file'])}<br>{r['source'][0]:.2f} to {r['source'][1]:.2f} s</td><td>{e(r['what'])}</td></tr>" for r in rows)
    gone = ''.join(f"<tr><td>{e(d['file'])}<br>{d['start']:.2f} to {d['end']:.2f} s</td><td>{e(d['words'] or '(no words)')}</td><td>{e(d['why'])}</td></tr>" for d in cuts['dropped'])
    asks = ''.join(f"<p class='ask'><b>Your call:</b> {e(q)}</p>" for q in cuts['questions'])
    return (f"<section class='cuts'><h2>The cut list</h2><p class='lead'>{cuts['before']} s of talking, cut to {sum(r['frames'] for r in rows)/fps:.1f} s. The words were written down by a program, so please check them.</p>{asks}"
            f"<h3>Kept</h3><div class='wide'><table><tr><th>Shot</th><th>Clip</th><th>Words</th></tr>{kept}</table></div>"
            + (f"<h3>Left out</h3><div class='wide'><table><tr><th>Clip</th><th>Words</th><th>Why</th></tr>{gone}</table></div>" if gone else '')+'</section>')


def chosen(way, e):
    """The direction the person chose, what they changed in it, and where the film departs from it."""
    if not way: return ''
    lines = [f"Direction you chose: {way['title']}. {way['idea']}", *(f"{name}: {'. '.join(way[k])}" for k, name in (('mixed', 'Mixed'), ('fixed', 'Fixed by you'), ('away', 'Departs from the direction')) if way.get(k))]
    return ''.join(f"<p class='lead soft'>{e(x)}</p>" for x in lines)


def profile(own, e):
    """What the film does with their profile, in the profile's own words."""
    if not own: return ''
    items = lambda xs: '<ul>'+''.join(f"<li><b>{e(x['level'])}:</b> {e(x['text'].rstrip('.'))}. <i>{e(x['how'])}</i></li>" for x in xs)+'</ul>'
    gone = f"<details><summary>Set aside for this film: {len(own['aside'])}</summary>{items(own['aside'])}</details>" if own['aside'] else ''
    return f"<section class='new'><h2>From your profile</h2>{items(own['uses']) if own['uses'] else '<p>Nothing from it is used here.</p>'}{gone}</section>"


def page(t, rows, pics, version, about, diff, unique, strips={}, cuts=None, way=None, own=None, quiet=None, yours='', open_='', clips=None, more=0):
    """clips are the moving samples of a film whose pictures come from the renderer, or None for a page of quick drawings."""
    e = lambda s: html.escape(str(s))
    real, made, allow = clips is not None, 'no video has been rendered from this version yet', ''
    if real:
        made = f"every picture is drawn by the film engine, with {len(clips)} short moving sample{'s' if len(clips) != 1 else ''}. The film itself has not been made yet"
        if more: made += f". {more} more place{'s move' if more != 1 else ' moves'} too and {'are' if more != 1 else 'is'} shown as pictures only"
        allow = "<p class='lead'>You can also allow small repairs. If I see a cut that is a few frames early or late in the preview, I may then move it by up to five frames, in at most three shots, at most twice. No shot, word or sound is added, and I list every repair with the preview.</p>"
    fps, total = t['project']['fps'], t['project']['durationFrames']
    title = about.get('title') or t['project']['id']
    hush = f"<section class='new'><h2>No sound effects were chosen</h2><p>{e(quiet)}</p></section>" if quiet else ''
    bar = ''.join(f"<a href='#shot{r['n']}' style='flex:{r['frames']} 1 0' title='{e(r['title'] or r['id'])}'>{r['n']}</a>" for r in rows)
    parts = []
    plain = lambda xs: '. '.join(str(x).replace('impact.wav', 'A deep hit').replace('pop.wav', 'A soft pop').replace('swoosh.wav', 'A swoosh').replace('slash.wav', 'A sword slash').replace('click.wav', 'A click').replace('glitch.wav', 'A glitch').rstrip('.') for x in xs)
    for r in rows:
        a, b = r['start'], r['start']+r['frames']
        info = [('Enters with', r['enter']+(f". {r['joins']}" if r['joins'] else '')), ('Why it is here', r['job']), ('Ends with', r['leave']), ('Without it', r['ifRemoved']), ('Sound', plain(r['sound'])),
                ('On screen', plain(r['extra'])), ('Clip', f"{r['file']}, {r['source'][0]:.2f} to {r['source'][1]:.2f} s{', camera steadied' if r['steadied'] else ''}")]
        figs = ''.join(f"<figure><img alt='Shot {r['n']} at {clock(f, fps)}' src='{src}'><figcaption>{clock(f, fps)}</figcaption></figure>" for f, src in pics[r['id']])
        runs = ''
        for lo, hi, why, f in clips or ():
            if a <= (lo+hi)//2 < b:
                runs += (f"<figure class='clip'><video controls loop muted playsinline preload='auto' aria-label='Moving sample, {clock(lo, fps)} to {clock(hi+1, fps)}' src='data:video/mp4;base64,{base64.b64encode(f.read_bytes()).decode()}'></video>"
                         f"<figcaption>{clock(lo, fps)} to {clock(hi+1, fps)}, moving, no sound. Here {e(why)}</figcaption></figure>")
        cells = ''.join(f"<figure><img alt='The effect at {clock(f, fps)}' src='{src}'><figcaption>{clock(f, fps)}</figcaption></figure>" for f, src in strips.get(r['id'], []))
        shown = f"<div class='effect'><p><b>{e(r['enter'])}</b></p><p>{e(r['why'])}</p><div class='six'>{cells}</div><small>{'Drawn by the film engine' if real else 'Approximate drawing of the effect'}. {'Its middle is at' if r.get('lap') else 'The cut stays at'} {clock(a+r.get('lap', 0)//2, fps)}</small></div>" if cells else ''
        parts.append(f"<article id='shot{r['n']}'>{shown}<div><div class='pics'>{figs}</div>{f'<div class="clips">{runs}</div>' if runs else ''}{ramp(r)}</div><div><p class='time'>{clock(a, fps)} to {clock(b, fps)} · {r['frames']/fps:.2f} s</p><h2>{r['n']}. {e(r['title'] or r['id'])}</h2><p>{e(r['what'])}</p>"
                     + (f"<p class='ask'><b>Your call:</b> {e(r['ask'])}</p>" if r['ask'] else '')
                     + '<dl>'+''.join(f'<dt>{k}</dt><dd>{e(v)}</dd>' for k, v in info if v)+'</dl>'
                     + f"<label>Your note on shot {r['n']}<textarea data-shot='Shot {r['n']} ({clock(a, fps)} to {clock(b, fps)}, {e(r['title'] or r['id'])})'></textarea></label></div></article>")
    new = f"<section class='new'><h2>Changed since version {version-1}</h2><ul>{''.join(f'<li>{e(d)}</li>' for d in diff)}</ul></section>" if diff else ''
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{e(title)}, storyboard {version}</title><style>{STYLE}</style></head>
<body data-title="{e(title)}" data-version="{version}" data-key="{e(unique)}"><main><h1>{e(title)}</h1><p class="lead">{e(about.get('oneLine', ''))}</p>{chosen(way, e)}
<p class="soft sans">Storyboard version {version} · {clock(total, fps)} long · {len(rows)} shots · {len(rows)-1} cuts · {made}</p>
<nav class="bar" aria-label="Shots by length">{bar}</nav><div class="ends"><small>0:00.00</small><small>{clock(total, fps)}</small></div>{open_}{new}{yours}{profile(own, e)}{hush}{cut_list(rows, cuts, fps)}{''.join(parts)}
<section class="end"><h2>When you are done</h2><p class="lead">Send your notes to get a new version, or approve this one. The preview is made only after you approve.</p>
<label>Anything about the whole film<textarea data-shot="Whole film"></textarea></label>{allow}<div class="row"><button class="main" id="notes">Copy my notes</button><button id="approve">Copy my approval</button>{'<button id="repair">Copy my approval and allow small repairs</button>' if real else ''}</div>
<p id="say" class="sans" role="status"></p><textarea id="out" hidden aria-label="Text to paste into the chat"></textarea></section></main><script>{SCRIPT}</script></body></html>"""


def build(job, t, plan, key):
    """Write the next storyboard version, or return the current one if nothing changed."""
    index = job/'storyboards.json'
    past = json.loads(index.read_text(encoding='utf8')) if index.exists() else []
    import original          # it needs modules that need this one
    import references
    yours = card.section(job, plan)+references.told(plan)+original.section(job)
    if (job/'cold.json').exists():
        import critique
        note = critique.strangers(job, 'stills')
        if note: yours += f"<section class='new'><h2>Your call: who is this calm film for?</h2><p>{html.escape(note)}</p></section>"
    if past and past[-1]['key'] == key and past[-1].get('yours', '') == yours and (job/past[-1]['file']).exists():
        return past[-1]
    rows = summary(t, words(plan), {steady.name(e): e for e in plan.get('steady', [])}, json.loads((job/'voice.json').read_text(encoding='utf8')) if plan.get('voice') else {}, {p['file']: p['title'] for x in plan['decisions']['treatment'] for p in x.get('soundEffects', {}).get('placed', [])})
    visual = {l['sceneId']: l for tr in t['tracks'] if tr['kind'] == 'visual' for l in tr['layers']}
    pics, strips = {}, {}
    for old, s in zip(t['scenes'], t['scenes'][1:]):
        if s.get('transitionIn'):
            strips[s['id']] = blend(s['transitionIn'], visual[old['id']], visual[s['id']], job/'assets', t['project'], s['startFrame'])
        if s.get('cutEffect'):
            strips[s['id']] = strip(s['cutEffect'], visual[old['id']], visual[s['id']], job/'assets', t['project'], s['startFrame'])
    # New films are drawn by the renderer itself, with short samples where movement matters. Older jobs keep the quick drawings.
    # Everything is drawn at once, because starting the renderer costs the most.
    want, clips, more = {r['id']: [r['start']+f for f in moments(t, r)] for r in rows}, None, 0
    brief = json.loads((job/'brief.json').read_text(encoding='utf-8-sig')) if (job/'brief.json').exists() else {}
    if brief.get('moving'):
        runs, more = moving(t, plan)
        got = drawn(job, t, [*(f for fs in want.values() for f in fs), *(f for cells in strips.values() for f, _ in cells)], [x[:2] for x in runs])
        clips = [(*x, got[x[:2]]) for x in runs]
        pics = {k: [(f, embed(small(got[f], t['project']))) for f in fs] for k, fs in want.items()}
        strips = {k: [(f, embed(small(got[f], t['project']))) for f, _ in cells] for k, cells in strips.items()}
    else:
        drawn(job, t, [f for fs in want.values() for f in fs if layered(t, f)])
        pics = {k: [(f, embed(still(job, t, f, visual))) for f in fs] for k, fs in want.items()}
    version = len(past)+1
    about = next((x for x in plan['decisions']['treatment'] if 'title' in x), {})
    cuts = next((x['cutList'] for x in plan['decisions']['treatment'] if 'cutList' in x), None)
    name = f'storyboard-{version}.html'
    heard = job/'understanding/sfx.json'
    quiet = json.loads(heard.read_text(encoding='utf-8-sig')).get('skipped') if heard.exists() else None
    (job/name).write_text(page(t, rows, pics, version, about, changes(past[-1]['rows'], rows) if past else [], job.parent.name+'-'+str(version), strips, cuts, next((x['direction'] for x in plan['decisions']['treatment'] if 'direction' in x), None), next((x['profile'] for x in plan['decisions']['treatment'] if 'profile' in x), None), quiet, yours, waits(plan, t), clips, more), encoding='utf8')
    intake.save(job/f'storyboard-{version}-plan.json', plan)
    entry = dict(version=version, file=name, key=key, rows=rows, **(dict(yours=yours) if yours else {}), **(dict(clips=[dict(first=a, last=b, why=why, file=f.relative_to(job.resolve()).as_posix()) for a, b, why, f in clips]) if clips is not None else {}))
    intake.save(index, past+[entry])
    return entry
