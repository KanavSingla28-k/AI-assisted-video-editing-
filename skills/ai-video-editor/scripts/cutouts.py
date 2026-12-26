"""Cut a moving person out of a shot, so titles and drawings can pass behind them.

A model finds the person in every frame (MODNet, Apache 2.0, runs on this computer only). The result is a second copy of
the shot in which everything but the person is see-through. The original is only read. The model is meant for people and
does best when they are large in the picture. It can miss thin hair, held objects and people far away.
"""
import hashlib, json, subprocess
from pathlib import Path
import numpy as np
import intake
from runtime_paths import ff, home, root

VERSION = 2
MODEL = home/'workspace/models/modnet.onnx'
MARK = '07c308cf0fc7e6e8b2065a12ed7fc07e1de8febb7dc7839d7b7f15dd66584df9'


def curve():
    """The renderer hands see-through pictures to the browser marked with a plain 2.2 brightness curve, and the browser then
    converts them, which darkens the shadows. This is the exact opposite, so the person matches the shot underneath."""
    v = np.arange(256)/255
    light = np.where(v <= .04045, v/12.92, ((v+.055)/1.055)**2.4)
    return (255*light**(1/2.2)).round().astype(np.uint8)


def session():
    if not MODEL.is_file(): raise ValueError('The person cut-out model is not on this computer. Ask the creator before downloading it. See LICENSES.md')
    if intake.digest(MODEL) != MARK: raise ValueError('The person cut-out model file is damaged')
    import onnxruntime as ort
    o = ort.SessionOptions()
    o.intra_op_num_threads, o.log_severity_level = 8, 3     # half the processor, so the computer stays usable
    return ort.InferenceSession(str(MODEL), o, providers=['CPUExecutionProvider'])


def alpha(run, rgb):
    """How much each pixel belongs to a person, 0 to 1."""
    from PIL import Image
    h, w = rgb.shape[:2]
    k = 512/min(h, w)
    size = [max(32, round(v*k/32)*32) for v in (w, h)]
    x = np.asarray(Image.fromarray(rgb).resize(size, Image.BILINEAR), np.float32).transpose(2, 0, 1)[None]/127.5-1
    a = run.run(None, {run.get_inputs()[0].name: x})[0][0, 0]
    return np.asarray(Image.fromarray(a.astype(np.float32)).resize((w, h), Image.BILINEAR)).clip(0, 1)


def calm(a):
    """Take out single-frame flicker: a spot that jumps away and straight back is given its neighbours' value."""
    out = a.copy()
    if len(a) > 2:
        before, now, after = (a[i].astype(np.int16) for i in (slice(None, -2), slice(1, -1), slice(2, None)))
        blink = (np.abs(before-after) < 26) & (np.abs(now-before) > 26) & (np.abs(now-after) > 26)
        out[1:-1] = np.where(blink, (before+after)//2, now).astype(np.uint8)
    return out


def name(l, source):
    text = json.dumps([VERSION, source, l.get('sourceStartFrame', 0), l['durationFrames']])
    return f"person-{hashlib.sha256(text.encode()).hexdigest()[:12]}.webm"


def make(src, out, start, n, fps, run):
    import follow
    w, h = follow.shape(src)
    k = min(1, 1920/max(w, h))
    w, h = (int(v*k/2)*2 for v in (w, h))
    tag = json.loads(intake.ffprobe(src, '-select_streams', 'v:0', '-show_entries', 'stream=color_space', '-of', 'json'))['streams'][0].get('color_space', 'unknown')
    matrix = '' if tag not in ('unknown', 'reserved') else ':in_color_matrix=bt709'     # the renderer reads unmarked clips this way
    raw = subprocess.run([str(ff), '-v', 'error', '-ss', f'{start/fps:.4f}', '-i', str(src), '-an', '-vf', f'fps={fps},scale={w}:{h}{matrix}', '-frames:v', str(n), '-pix_fmt', 'rgb24', '-f', 'rawvideo', '-'], capture_output=True, check=True).stdout
    f = np.frombuffer(raw, np.uint8).reshape(-1, h, w, 3)
    if len(f) < n-2: raise ValueError(f'{src.name} ends before the shot does')
    a = calm(np.stack([(alpha(run, x)*255).round().astype(np.uint8) for x in f]))
    part = out.with_name(out.name+'.part')
    p = subprocess.Popen([str(ff), '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgba', '-s', f'{w}x{h}', '-r', str(fps), '-i', '-', '-vf', 'scale=out_color_matrix=bt601:out_range=tv:flags=bicubic+accurate_rnd+full_chroma_int', '-c:v', 'libvpx-vp9', '-pix_fmt', 'yuva420p', '-colorspace', 'smpte170m',
                          '-crf', '16', '-b:v', '0', '-cpu-used', '4', '-row-mt', '1', '-auto-alt-ref', '0', '-f', 'webm', str(part)], stdin=subprocess.PIPE)
    undo = curve()
    for i in range(n):
        j = min(i, len(f)-1)
        p.stdin.write(np.dstack([undo[f[j]], a[j]]).tobytes())
    p.stdin.close()
    if p.wait(): raise ValueError('The cut-out could not be saved')
    part.replace(out)
    share = (a > 128).mean((1, 2))
    sure = 1-((a > 40) & (a < 215)).mean()/max(.001, (a > 40).mean())
    return dict(person=round(float(share.mean()), 3), least=round(float(share.min()), 3), clear=round(float(sure), 3))


def resolve(d, assets, folder, record, fps):
    """Make every cut-out a plan asks for with behind, or reuse it. Marks the shots and returns the new files."""
    behind = [l for k in ('type', 'motion', 'layout') for l in d[k] if l.get('behind')]
    if not behind: return {}
    done = json.loads(record.read_text(encoding='utf8')) if record.exists() else {}
    out, run, order = {}, None, [s['id'] for s in d['board']]
    busy = set()
    for j in d['joins']:
        kind = j.get('effect', j).get('type')
        if kind in ('whip', 'zoom', 'object', 'dissolve', 'wipe'): busy |= {j['sceneId'], order[order.index(j['sceneId'])-1]}
    for l in d['selects']:
        a, b = l['startFrame'], l['startFrame']+l['durationFrames']
        if not any(x['startFrame'] < b and x['startFrame']+x['durationFrames'] > a for x in behind): continue
        m = assets.get(l['file'])
        if not m or m['kind'] != 'video' or l.get('playbackRate', 1) != 1: raise ValueError(f"{l['id']}: only a normal video shot can have something behind its person")
        if l['sceneId'] in busy: raise ValueError(f"{l['id']}: nothing can go behind a person in a shot that touches a dissolve, wipe, whip pan, zoom-through or hidden cut")
        if l.get('backdrop'): raise ValueError(f"{l['id']}: use a floating picture or something behind the person, not both")
        n = name(l, m['sha256'])
        if not (n in done and (folder/n).is_file() and intake.digest(folder/n) == done[n]['sha256']):
            run = run or session()
            notes = make(folder/l['file'], folder/n, l.get('sourceStartFrame', 0), l['durationFrames'], fps, run)
            info = json.loads(intake.ffprobe(folder/n, '-show_streams', '-show_format', '-of', 'json'))
            done[n] = dict(kind='video', role='cutout', file=str(folder/n), sha256=intake.digest(folder/n), source=m['sha256'], streams=info['streams'], format=info['format'], notes=notes)
            intake.save(record, done)
        if done[n]['notes']['least'] < .01: raise ValueError(f"{l['id']}: no person was found for part of this shot, so nothing can go behind them. Shorten the overlay or drop behind")
        l['cutout'], out[n] = n, done[n]
    return out
