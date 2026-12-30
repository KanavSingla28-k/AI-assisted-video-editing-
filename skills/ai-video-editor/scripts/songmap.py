"""Map a song: sections, energy, quiet places, accents and a beat grid with an honest confidence.

Beats are one layer of the map. When confidence is low, plan from sections and accents instead.
"""
import argparse, json, subprocess, sys
from pathlib import Path
import numpy as np
from scipy import ndimage as nd
from scipy.signal import find_peaks
from runtime_paths import ff
import intake

VERSION = 4
LATE = .028  # hits register this much early, measured on generated clicks at three speeds
SR = 22050
HOP = 256


def load(p):
    raw = subprocess.run([str(ff), '-v', 'error', '-i', str(p), '-vn', '-ac', '1', '-ar', str(SR), '-f', 's16le', '-'], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.int16).astype(np.float32)/32768


def features(x):
    N = 2048
    f = np.fft.rfftfreq(N, 1/SR)
    edges = np.geomspace(60, 9000, 41)
    bank = np.stack([(f >= a) & (f < max(b, a+12)) for a, b in zip(edges, edges[1:])]).astype(np.float32)
    keep = (f > 80) & (f < 4000)
    pitch = np.round(12*np.log2(f[keep]/440)).astype(int) % 12
    tones = np.stack([pitch == k for k in range(12)]).astype(np.float32)
    frames = np.lib.stride_tricks.sliding_window_view(np.pad(x, (N//2, N)), N)[::HOP][:len(x)//HOP]
    mel, chroma = [], []
    for i in range(0, len(frames), 2000):
        S = np.abs(np.fft.rfft(frames[i:i+2000]*np.hanning(N), axis=1))
        mel.append(np.log1p(20*S @ bank.T))
        chroma.append(S[:, keep] @ tones.T)
    return np.concatenate(mel), np.concatenate(chroma)


def tempo(on, rate):
    """Best beat length for a stretch, and how strongly the music repeats at it."""
    s = on-on.mean()
    ac = np.correlate(s, s, 'full')[len(s)-1:]
    ac = ac/(ac[0]+1e-9)/(1-np.arange(len(ac))/len(ac)*.999)
    lags = np.arange(int(rate*.3), int(rate*1.1))
    at = lambda l: ac[np.clip(np.round(l).astype(int), 0, len(ac)-1)]
    score = at(lags)+.5*at(lags*2)+.25*at(lags*3)
    score = score*np.exp(-.5*(np.log2(lags/rate/.55)/.9)**2)
    l = lags[int(score.argmax())]
    return l/rate, float(max(0, ac[l]))


def beats(on, rate, period):
    """Dynamic programming beat tracker around a known period."""
    p = period*rate
    o = on/(on.std()+1e-9)
    total, back = o.copy(), np.full(len(o), -1)
    offs = np.arange(int(-2*p), int(-p/2)+1)
    cost = -80*np.log(-offs/p)**2
    for i in range(int(2*p)+1, len(o)):
        v = total[i+offs]+cost
        k = int(v.argmax())
        total[i] += v[k]
        back[i] = i+offs[k]
    i = len(o)-int(p)+int(total[-int(p):].argmax())
    out = []
    while i >= 0:
        out.append(i)
        i = back[i]
    return np.array(out[::-1])


def bars(grid, mel, chroma):
    """Every fourth beat, begun where low hits and changes of harmony are strongest. A guess that a second listener has to share."""
    if len(grid) < 12: return []
    low = np.maximum(0, np.diff(mel[:, :6], axis=0, prepend=mel[:1, :6])).sum(1)
    hit = np.array([low[max(0, g-3):g+4].max() for g in grid])
    unit = chroma/(np.linalg.norm(chroma, axis=1, keepdims=True)+1e-9)
    part = np.array([unit[a:b].mean(0) for a, b in zip(grid, np.append(grid[1:], len(unit)))])
    turn = np.append(0, np.linalg.norm(np.diff(part, axis=0), axis=1))
    score = hit/(hit.std()+1e-9)+turn/(turn.std()+1e-9)
    k = max(range(4), key=lambda k: score[k::4].mean())
    return [int(g) for g in grid[k::4]]


def analyse(p):
    x = load(p)
    rate = SR/HOP
    mel, chroma = features(x)
    n = len(mel)
    on = np.maximum(0, np.diff(mel, axis=0, prepend=mel[:1])).sum(1)
    on = np.maximum(0, on-nd.uniform_filter1d(on, int(rate*.5)))
    power = nd.uniform_filter1d(np.pad(x, (0, HOP))[:n*HOP].reshape(n, HOP).__pow__(2).mean(1), int(rate*.4))
    db = 10*np.log10(power+1e-9)
    top = np.percentile(db, 95)
    energy = np.clip((db-top+24)/24, 0, 1)
    audible = np.flatnonzero(db > top-35)
    first, last = audible[0]/rate, audible[-1]/rate

    # Sections: where the sound of the last 8 s differs most from the next 8 s.
    sec = int(rate)
    m = n//sec
    pool = lambda a: a[:m*sec].reshape(m, sec, -1).mean(1)
    M, C, E = pool(mel), pool(chroma), pool(energy[:, None])
    F = np.hstack([(M-M.mean(0))/(M.std(0).mean()+1e-9), 3*C/(np.linalg.norm(C, axis=1, keepdims=True)+1e-9), 5*E])
    nov = np.array([np.linalg.norm(F[max(0, i-8):i].mean(0)-F[i:i+8].mean(0)) if 4 <= i <= m-4 else 0 for i in range(m)])
    pk, _ = find_peaks(nov, distance=8, prominence=max(1e-6, (nov.max()-np.median(nov))*.08))
    # Strength 1 is the clearest change in this song. Weak ones are candidates to confirm by listening.
    change = {float(i): round(float(nov[i]/nov.max()), 2) for i in pk if first+6 < i < last-4}
    bounds = [first]+list(change)+[last]
    sections = []
    lev = [float(energy[int(a*rate):int(b*rate)].mean()) for a, b in zip(bounds, bounds[1:])]
    for i, (a, b) in enumerate(zip(bounds, bounds[1:])):
        seg = energy[int(a*rate):int(b*rate)]
        t = np.arange(len(seg))/rate
        slope = float(np.polyfit(t, seg, 1)[0]*(b-a)) if len(seg) > 10 else 0
        shape = 'builds' if slope > .12 else 'falls' if slope < -.12 else 'steady'
        level = 'high' if lev[i] > np.quantile(lev, .67) else 'low' if lev[i] <= np.quantile(lev, .34) else 'middle'
        sections.append(dict(start=round(float(a), 2), end=round(float(b), 2), energy=round(lev[i], 2), level=level, shape=shape, changeStrength=change.get(a)))

    # Beat grid, checked in 20 s windows so a drifting or free passage is visible.
    windows = []
    for a in np.arange(first, last-10, 20):
        seg = on[int(a*rate):int(min(last, a+20)*rate)]
        if len(seg) > rate*8:
            per, conf = tempo(seg, rate)
            windows.append(dict(start=round(float(a), 1), beat=round(per, 3), strength=round(conf, 2)))
    period, strength = tempo(on[int(first*rate):int(last*rate)], rate)
    grid = beats(on, rate, period)
    grid = grid[(grid/rate >= first) & (grid/rate <= last)]
    hit = np.array([on[max(0, g-3):g+4].max() for g in grid])
    ref = np.percentile(on, 90)
    supported = float((hit > ref).mean())
    ratio = lambda w: min(abs(np.log2(w['beat']/period*k)) for k in (1, 2, .5, 3, 1/3, 1.5, 2/3))
    agree = float(np.mean([ratio(w) < .06 for w in windows])) if windows else 0
    score = float(np.clip(.45*supported+.3*agree+.25*min(1, strength/.5), 0, 1))
    confidence = 'high' if score > .78 else 'medium' if score > .55 else 'low'

    pk, _ = find_peaks(on, height=np.percentile(on, 97), distance=int(rate*.2))
    strong = sorted(pk, key=lambda i: -on[i])[:60]
    accents = sorted((round(i/rate+LATE, 2), round(float(on[i]/on[strong[0]]), 2)) for i in strong)
    quiet, lab = [], nd.label(energy < max(.12, np.quantile(energy, .12)))
    for s in nd.find_objects(lab[0]):
        a, b = s[0].start/rate, s[0].stop/rate
        if b-a > .35 and first < a < last:
            quiet.append([round(a, 2), round(b, 2)])
    rises = [round(float(b['start']), 2) for a, b in zip(sections, sections[1:]) if b['energy']-a['energy'] > .08]
    drops = [round(float(b['start']), 2) for a, b in zip(sections, sections[1:]) if a['energy']-b['energy'] > .08]
    return dict(file=Path(p).name, seconds=round(len(x)/SR, 2), firstSound=round(float(first), 2), lastSound=round(float(last), 2), sections=sections, energyRises=rises, energyDrops=drops,
                beat=dict(seconds=round(period, 4), perMinute=round(60/period, 1), confidence=confidence, score=round(score, 2), supported=round(supported, 2), windowsAgree=round(agree, 2), windows=windows,
                          times=[round(float(g/rate+LATE), 3) for g in grid], advice='Plan cuts on sections and accents. Use beats only after checking each one.' if confidence != 'high' else 'Beats can guide cuts, before, on or after them as intended.'),
                bars=[round(float(g/rate+LATE), 3) for g in bars(grid, mel, chroma)], accents=accents, quiet=quiet, energy=dict(everySeconds=1, values=[round(float(v), 2) for v in E[:, 0]]),
                note='Measured from the waveform. Words, mood and instruments have not been heard.')


def run(song, out):
    song, out = Path(song), Path(out)
    key = dict(version=VERSION, sha256=intake.digest(song))
    if out.exists():
        saved = json.loads(out.read_text(encoding='utf8'))
        if saved.get('key') == key:
            return saved
    out.parent.mkdir(parents=True, exist_ok=True)
    data = dict(key=key, **analyse(song))
    intake.save(out, data)
    return data


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('song', type=Path)
    ap.add_argument('--out', type=Path, required=True)
    a = ap.parse_args()
    d = run(a.song, a.out)
    print(d['file'], d['seconds'], 's')
    for s in d['sections']:
        print(s)
    print({k: v for k, v in d['beat'].items() if k != 'times'})
    print('rises', d['energyRises'], 'drops', d['energyDrops'], 'quiet', d['quiet'])
