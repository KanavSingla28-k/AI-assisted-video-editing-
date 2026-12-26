"""Use each installed tool once for real, instead of only looking whether its files are there. Takes about a minute.

  python scripts/check_install.py

Makes its own sound, and speech with the voice that comes with Windows, in a temporary folder. Uses no network.
"""
import json, os, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
import align, cutouts, sfx, speech
from runtime_paths import ff

SAID = 'Good morning everybody. Today we walk along the river and look at the old bridge.'
SPEAK = 'Add-Type -AssemblyName System.Speech; $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; $s.SetOutputToWaveFile($env:OUT_WAV); $s.Speak($env:SAY); $s.Dispose()'


def hearing(t):
    out, asked, heard = t/'made.wav', t/'ask.json', t/'heard.json'
    sfx.earshot(sfx.MAKE, 'a bubble pop', out, 1, seconds=300)
    asked.write_text(json.dumps([['a', str(out), 'a bubble pop']]), encoding='utf8')
    sfx.earshot(sfx.HEAR, asked, heard, seconds=300)
    got = sfx.read(heard)['a']
    if got.get('error'): raise ValueError(got['error'])
    return f"made a pop, listened to it and answered \"{got['verdict']}\""


def words(t):
    """Speech and word timing together, because the second needs the first."""
    if not speech.TOOL.is_file() or not speech.MODEL.is_file(): raise ValueError('speech is not installed')
    raw, clip = t/'voice.wav', t/'clip.wav'
    subprocess.run(['powershell', '-NoProfile', '-Command', SPEAK], env=dict(os.environ, OUT_WAV=str(raw), SAY=SAID), check=True, capture_output=True, timeout=90)
    subprocess.run([str(ff), '-v', 'error', '-i', str(raw), '-ac', '1', '-ar', '16000', '-c:a', 'pcm_s16le', str(clip)], check=True)
    c = speech.hear(clip, 'en')
    if 'bridge' not in c['text'].lower(): raise ValueError('speech wrote down something else: '+c['text'][:120])
    print('PASS speech: wrote down', len(c['words']), 'words', flush=True)
    if not align.python(): raise ValueError('word timing is not installed')
    align.add([(clip, c)])
    n = sum('onset' in w for w in c['words'])
    if n < .8*len(c['words']): raise ValueError(f"only {n} of {len(c['words'])} words were timed")
    return f"timed {n} of {len(c['words'])} words"


def people(t):
    a = cutouts.alpha(cutouts.session(), np.full((640, 360, 3), 128, np.uint8))
    if a.shape != (640, 360): raise ValueError('the answer has the wrong size')
    return 'the model runs'


def main():
    bad = []
    with tempfile.TemporaryDirectory() as t, ThreadPoolExecutor(3) as pool:
        jobs = {n: pool.submit(f, Path(t)) for n, f in (('cutouts', people), ('hearing', hearing), ('words', words))}
        for n, j in jobs.items():
            try: print('PASS', n+':', j.result(), flush=True)
            except Exception as e: bad.append(n); print('FAIL', n+':', str(e)[:400], flush=True)
    if bad: sys.exit('Did not work: '+', '.join(bad)+'. See python scripts/install.py')
    print('Every tool was used and works.')


if __name__ == '__main__': main()
