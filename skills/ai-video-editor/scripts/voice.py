"""Bring a speaker to a normal loudness. Makes a new sound file for the job, the clip itself is never changed.

The whole clip gets one steady gain, so quiet and loud words keep their relation, and a gentle limiter holds back the few
peaks that would distort. Room noise rises together with the voice: this cannot clean a noisy recording.
"""
import hashlib, json, re, subprocess, wave
import numpy as np
from scipy import ndimage as nd
import intake
from runtime_paths import ff

HZ, TARGET, CEILING, MOST = 48000, -14., .75, 24.   # Hz, LUFS, highest sample, dB


def name(entry):
    return 'voice-'+hashlib.sha256(json.dumps([1, entry], sort_keys=True).encode()).hexdigest()[:12]+'.wav'


def entry(file, ranges, target=TARGET):
    """ranges are the parts of the clip that are heard in the film. Only they are measured."""
    if not -24 <= target <= -12: raise ValueError('loudness must be -24 to -12 LUFS')
    e = dict(file=file, ranges=[[round(a, 3), round(b, 3)] for a, b in ranges], target=float(target))
    return dict(e, name=name(e))


def loudness(x):
    """Integrated loudness in LUFS, measured by FFmpeg."""
    r = subprocess.run([str(ff), '-hide_banner', '-nostats', '-f', 'f32le', '-ar', str(HZ), '-ac', '2', '-i', '-', '-af', 'ebur128', '-f', 'null', '-'], input=x.astype('<f4').tobytes(), capture_output=True)
    found = re.findall(r'I:\s+(-?[\d.]+|-?inf|nan) LUFS', r.stderr.decode('utf8', 'replace'))
    if not found: raise ValueError('The loudness could not be measured')
    return float(found[-1])


def limit(x, reach=.05):
    """Turn down around peaks above the ceiling, smoothly and without delay."""
    n = int(reach*HZ)
    need = np.minimum(1, CEILING/np.maximum(np.abs(x).max(1), 1e-9))
    return x*nd.uniform_filter1d(nd.minimum_filter1d(need, 2*n+1), 2*n+1)[:, None]


def make(src, out, e):
    raw = subprocess.run([str(ff), '-v', 'error', '-i', str(src), '-vn', '-af', 'aresample=async=1:first_pts=0', '-ac', '2', '-ar', str(HZ), '-f', 'f32le', '-'], capture_output=True, check=True).stdout
    x = np.frombuffer(raw, '<f4').reshape(-1, 2).astype(float)
    heard = lambda y: np.concatenate([y[int(a*HZ):int(b*HZ)] for a, b in e['ranges']])
    before = loudness(heard(x))
    if not before > -60: raise ValueError(f"{e['file']}: no voice to raise")
    gain = min(MOST, e['target']-before)
    for _ in range(4):
        y = limit(x*10**(gain/20))
        after = loudness(heard(y))
        if abs(after-e['target']) < .3 or gain >= MOST: break
        gain = min(MOST, gain+e['target']-after)
    held = float((np.abs(heard(x)*10**(gain/20)).max(1) > CEILING).mean())
    part = out.with_suffix('.part')
    with wave.open(str(part), 'wb') as w:
        w.setparams((2, 2, HZ, 0, 'NONE', 'NONE'))
        w.writeframes((y*32767).round().astype('<i2').tobytes())
    part.replace(out)
    return dict(before=round(before, 1), after=round(after, 1), gain=round(gain, 1), limited=round(held, 4))


def run(plan, assets, folder, record):
    """Make every voice file the plan names. An existing one is reused while its record still fits."""
    old = json.loads(record.read_text(encoding='utf8')) if record.exists() else {}
    out = {}
    for e in plan.get('voice', []):
        if e['name'] != name({k: v for k, v in e.items() if k != 'name'}): raise ValueError('A voice entry was changed by hand. Run talk.py --plan again')
        if e['file'] not in assets: raise ValueError(f"Unknown clip {e['file']}")
        p, was = folder/e['name'], old.get(e['name'])
        if was and p.exists() and was['sha256'] == intake.digest(p): out[e['name']] = was; continue
        facts = make(folder/e['file'], p, e)
        info = json.loads(intake.ffprobe(p, '-show_streams', '-show_format', '-of', 'json'))
        out[e['name']] = dict(kind='audio', role='voice', file=str(p), source=e['file'], sha256=intake.digest(p), streams=info['streams'], format=info['format'], voice=facts)
    if out: intake.save(record, out)
    return out
