"""Generated moving samples for the effects, so they can be tested without anyone's footage."""
import math, subprocess, sys, wave
import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import gaussian_filter
from runtime_paths import ff, root
import steady, story

base = root/'samples/effects'
W, H = 540, 960
SKIES = [('#f6a56b', '#4b3b73', '#2b2140'), ('#8fd0d8', '#2d6f86', '#143946'), ('#1b1f4a', '#0c1030', '#05060f')]


def town(k):
    """A wide painted street, 2400 by 1100, with one lit window tower to aim at."""
    rng = np.random.default_rng(30+k)
    low, high, dark = SKIES[k]
    rgb = lambda s: np.array([int(s[i:i+2], 16) for i in (1, 3, 5)], float)
    fade = np.linspace(0, 1, 1100)[:, None, None]
    sky = rgb(high)*(1-fade)+rgb(low)*fade
    noise = gaussian_filter(rng.standard_normal((1100, 2400)), 14)
    im = Image.fromarray((np.broadcast_to(sky, (1100, 2400, 3))+noise[..., None]/noise.std()*9).clip(0, 255).astype(np.uint8))
    d = ImageDraw.Draw(im)
    d.ellipse((520, 210, 700, 390), fill='#fff0c4')
    x = -20
    while x < 2400:
        w, h = int(rng.integers(90, 210)), int(rng.integers(260, 640))
        shade = tuple(int(v) for v in rgb(dark)*rng.uniform(.7, 1.7)+8)
        d.rectangle((x, 1000-h, x+w, 1100), fill=shade)
        for a in range(x+14, x+w-20, 30):
            for b in range(1016-h, 960, 42):
                d.rectangle((a, b, a+14, b+22), fill='#ffd98a' if rng.random() < .35 else tuple(int(v*.7) for v in shade))
        x += w+int(rng.integers(0, 24))
    d.rectangle((1130, 250, 1290, 1100), fill='#c8442c')
    d.ellipse((1160, 290, 1260, 390), fill='#fff6d8')
    d.line((1210, 340, 1210, 305), fill='#333', width=7)
    d.line((1210, 340, 1236, 350), fill='#333', width=7)
    return im


def write(name, frames, fps, sound=None):
    out = base/name
    extra = ['-i', str(sound), '-c:a', 'aac', '-shortest'] if sound else []
    run = subprocess.Popen([str(ff), '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(fps), '-i', '-', *extra, '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '18', str(out)], stdin=subprocess.PIPE)
    for f in frames:
        run.stdin.write(f.tobytes())
    run.stdin.close()
    if run.wait():
        raise RuntimeError('Sample encoding failed')


def rider(im, x, t):
    d = ImageDraw.Draw(im)
    y = 850+4*math.sin(t*9)
    for a in (-46, 46):
        d.ellipse((x+a-30, y-30, x+a+30, y+30), outline='#111', width=8)
        for q in range(3):
            c = t*8+q*math.pi/3
            d.line((x+a-26*math.cos(c), y-26*math.sin(c), x+a+26*math.cos(c), y+26*math.sin(c)), fill='#ddd', width=3)
    d.polygon([(x-46, y), (x, y-62), (x+46, y)], outline='#f2f2f2', width=7)
    d.rounded_rectangle((x-20, y-160, x+20, y-60), 16, fill='#2ec4b6')
    d.ellipse((x-22, y-206, x+22, y-162), fill='#ffd2a8')
    return im


def generate():
    base.mkdir(parents=True, exist_ok=True)
    street = [town(k) for k in range(3)]
    crop = lambda k, x: street[k].crop((round(x), 100, round(x)+W, 100+H))
    write('turn-a.mp4', (crop(0, 300+f*9) for f in range(60)), 30)
    write('turn-b.mp4', (crop(1, 500+f*9) for f in range(60)), 30)
    write('night.mp4', (crop(2, 1000-f*.5) for f in range(75)), 30)
    ticks = base/'ticks.wav'
    n = np.arange(48000*4)/48000
    beat = np.sin(2*np.pi*620*n)*np.exp(-((n*4) % 1)*14)*.5
    with wave.open(str(ticks), 'wb') as w:
        w.setparams((1, 2, 48000, 0, 'NONE', 'NONE'))
        w.writeframes((beat*32767).astype('<i2').tobytes())
    for fps in (60, 30):
        write(f'ride-{fps}.mp4', (rider(crop(0, 900), -60+660*f/fps/4, f/fps) for f in range(fps*4)), fps, ticks)
    ticks.unlink()


def plan():
    """One film with every effect: whip, flash, a speed ramp, light leak and zoom-through."""
    shot = lambda moment, a, b, **k: dict(dict(moment=moment, job='Shows one effect', ifRemoved='The effect is not tested', joins='Next sample'), **{'in': a, 'out': b}, **k)
    clip = lambda f, s, sound=False: dict(file=f, seconds=s, size=[W, H], sound=sound)
    clips = [clip('turn-a.mp4', 2), clip('turn-b.mp4', 2), clip('night.mp4', 2.5), clip('ride-60.mp4', 4, True), clip('ride-30.mp4', 4, True)]
    cards = [dict(id=c['file'][:-4], file=c['file'], what='A painted street', sound='none') for c in clips]
    why = dict(reason='Sample of the effect', fallback='straight cut')
    concept = dict(id='effects', title='Effects sample', oneLine='Generated pictures only', question='-', answer='-', feelFirst='-', feelLast='-', motif='-', restraint='-', risk='-',
                   dials={k: 5 for k in story.DIALS}, shots=[
                       shot('turn-a', 0, 1.5), shot('turn-b', .2, 1.7, effect=dict(type='whip', **why)),
                       shot('ride-60', .2, 3.6, effect=dict(type='flash', **why), speed=[[.2, 2.5], [1.3, 2.5], [1.8, .5], [2.4, .5], [3, 1.5]], speedWhy='Sample', speedSound='both'),
                       shot('night', 0, 1.4, effect=dict(type='leak', **why)),
                       shot('turn-b', 1.0, 2.0, effect=dict(type='zoom', aimOut=[.36, .26], aimIn=[.78, .27], **why))])
    return story.plan(concept, dict(moments=cards), dict(clips=clips), None)



def soft():
    """One film with every soft operation: from black, dissolve, wipe, a turning and darkening view, a fade between shots, to black."""
    shot = lambda moment, a, b, **k: dict(dict(moment=moment, job='Shows one operation', ifRemoved='It is not tested', joins='Next sample'), **{'in': a, 'out': b}, **k)
    clips = [dict(file=f, seconds=s, size=[W, H], sound=q) for f, s, q in (('night.mp4', 2.5, False), ('ride-30.mp4', 4, True), ('turn-a.mp4', 2, False))]
    cards = [dict(id=c['file'][:-4], file=c['file'], what='A painted street', sound='none') for c in clips]
    why = dict(reason='Sample of the operation', fallback='straight cut')
    concept = dict(id='soft', title='Soft joins sample', oneLine='Generated pictures only', question='-', answer='-', feelFirst='-', feelLast='-', motif='-', restraint='-', risk='-',
                   dials={k: 5 for k in story.DIALS}, fromBlack=.5, toBlack=.6, shots=[
                       shot('night', .2, 1.7),
                       shot('ride-30', .5, 2.2, sound=.6, effect=dict(type='dissolve', seconds=.6, **why)),
                       shot('turn-a', .4, 1.7, effect=dict(type='wipe', seconds=.4, **why), move=[[0, dict(scale=1.35, rotate=-6, brightness=1.1)], [1.3, dict(scale=1.35, rotate=5, brightness=.55), 'soft']]),
                       shot('ride-30', 2.6, 3.8, sound=.6, effect=dict(type='fade', seconds=.8, **why))],
                   overlays=[dict(id='words', shot=1, at=0, until=dict(shot=1, at=1.2), kind='text', text='Before light', font='serif', fontSize=110, x=230, y=860, color='#ffffff', out=['fade', .3])])
    return story.plan(concept, dict(moments=cards), dict(clips=clips), None)


if __name__ == '__main__':
    generate()
