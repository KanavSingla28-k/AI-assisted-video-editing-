"""Find when each word that was heard really begins, by lining the words up with the sound. Optional, English only.

speech.py calls this. It adds onset to each word and changes nothing else, so without it the editor works as before.
The words still come from speech.py: a word that was misheard is lined up as misheard.

Uses the alignment part of WhisperX (BSD 2, github.com/m-bain/whisperX) in its own Python, in ~/.cache/whisperx/venv or where
REEL_WHISPERX points, because it needs large packages (2.5 GB) this editor does not. Runs on this computer and never uses the network.

To install, after the person agreed: python scripts/install.py --yes words
"""
import json, os, re, subprocess, sys, tempfile
from pathlib import Path

HOME = Path.home()/'.cache/whisperx'
MODEL = 'wav2vec2_fairseq_base_ls960_asr_ls960.pth'
EARLY = .045       # seconds. The method marks a word this much after its sound begins, measured on speech with known times
LONGEST = 25       # seconds lined up at once
CODE = r'''
import json, sys, wave
import numpy as np
from whisperx import alignment
d = json.load(open(sys.argv[1], encoding='utf8'))
model, meta = alignment.load_align_model('en', 'cpu', model_dir=sys.argv[3])
out = []
for c in d:
    with wave.open(c['file']) as f: a = np.frombuffer(f.readframes(f.getnframes()), np.int16).astype(np.float32)/32768
    got = []
    for p in c['parts']:
        r = alignment.align([dict(start=p['start'], end=min(p['end'], len(a)/16000), text=' '.join(p['words']))], model, meta, a, 'cpu')
        got.append([w.get('start') for w in r['word_segments']])
    out.append(got)
json.dump(out, open(sys.argv[2], 'w', encoding='utf8'))
'''


def python():
    """The Python that has WhisperX, or None when it or its model is not here."""
    own = Path(os.environ['REEL_WHISPERX']) if os.environ.get('REEL_WHISPERX') else HOME/'venv/Scripts/python.exe'
    return own if own.is_file() and (HOME/MODEL).is_file() else None


def parts(words, seconds):
    """Groups of words with the stretch of sound they lie in, split at the widest gaps."""
    at = [w.get('exact', (w['start']+w['end'])/2) for w in words]
    def split(a, b, start, end):
        if end-start <= LONGEST or b-a < 4: return [dict(start=round(start, 2), end=round(end, 2), words=[w['text'].replace(' ', '') for w in words[a:b]], first=a)]
        k = max(range(a+1, b), key=lambda i: (at[i]-at[i-1])*(1-abs((at[i]-start)/(end-start)-.5)))
        cut = (at[k-1]+at[k])/2
        return split(a, k, start, cut)+split(k, b, cut, end)
    return split(0, len(words), 0., seconds) if words else []


def apply(words, plan, got):
    """Put onset on the words. A part whose words do not come back one for one, or out of order, is left as it was."""
    for p, starts in zip(plan, got):
        ws = words[p['first']:p['first']+len(p['words'])]
        if len(starts) != len(ws) or any(s is None for s in starts) or any(b < a for a, b in zip(starts, starts[1:])): continue
        for w, s in zip(ws, starts):
            # Far from where the word was heard, one of the two is wrong, and nobody can tell which.
            if abs(s-w.get('exact', s)) <= 1.5: w['onset'] = round(max(0, s-EARLY), 3)


def fits(clip):
    return clip.get('language') == 'en' and clip['words'] and not any(re.search(r'[^\x00-\u024f\u2010-\u2027]', w['text']) for w in clip['words'])


def add(clips):
    """clips is a list of (16 kHz mono wav, clip). Adds onset where it can."""
    import wave
    todo = [(f, c) for f, c in clips if fits(c)]
    p = python()
    if not todo or not p: return
    plans = []
    for f, c in todo:
        with wave.open(str(f)) as w: plans.append(parts(c['words'], w.getnframes()/16000))
    with tempfile.TemporaryDirectory() as t:
        a, b = Path(t)/'in.json', Path(t)/'out.json'
        a.write_text(json.dumps([dict(file=str(f), parts=q) for (f, _), q in zip(todo, plans)]), encoding='utf8')
        r = subprocess.run([str(p), '-I', '-c', CODE, str(a), str(b), str(HOME)], capture_output=True, text=True, encoding='utf8', errors='replace', timeout=1800,
                           env=dict(os.environ, NLTK_DATA=str(HOME/'nltk'), HF_HUB_OFFLINE='1', PYTHONUTF8='1'))
        if r.returncode or not b.exists():
            print('The words could not be lined up with the sound, so their times are less exact:', (r.stderr.strip().splitlines() or ['no reason given'])[-1][:200], file=sys.stderr)
            return
        got = json.loads(b.read_text(encoding='utf8'))
    for (_, c), q, g in zip(todo, plans, got): apply(c['words'], q, g)
