"""Write down what is said in the clips, word by word with times. Runs on this computer only.

  python scripts/speech.py "<job>/assets" --out "<job>/understanding/speech.json"

Uses the whisper program that comes with Shotcut and a model file (MIT licence). It handles English, Hindi and a mix, and it
makes mistakes: names, noise and music are the usual causes. sure tells how certain it was, from 0 to 1. Nobody has listened.
start and end drift late before a pause. exact is a point inside the word and is dependable to about 0.2 s. onset, for English
when WhisperX is installed (scripts/align.py), is where the word begins, dependable to about 0.05 s.
"""
import argparse, json, re, subprocess, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import align, intake
from runtime_paths import ff, home, root

VERSION = 2
MODEL = home/'workspace/models/ggml-small.bin'
TOOL = ff.with_name('whisper-cli.exe')
SURE = .55
LEAST, SLOW = 60, 3      # seconds of patience for a clip: at least this many, and this many for each second of sound


def talking(file):
    """Clips in which speech fills a good part of the time. It cannot tell a person facing the camera from a voice behind it."""
    if not file.is_file(): return []
    out = []
    for name, c in json.loads(file.read_text(encoding='utf8'))['clips'].items():
        w = c.get('words') or []
        sure = [x for x in w if x.get('sure', 1) >= SURE]
        if len(sure) >= 6 and sum(x['end']-x['start'] for x in sure) >= .35*max(x['end'] for x in w): out.append(name)
    return out


def words(data):
    """Whole words from the program's pieces. Bracketed notes such as [Music] are not speech."""
    out = []
    for s in data['transcription']:
        text = s['text'].strip()
        if not text or re.fullmatch(r'[\[(*♪].*[\])*♪]', text): continue
        for t in s['tokens']:
            piece = t['text']
            if piece.startswith('[_') or not piece: continue
            a, b = t['offsets']['from']/1000, t['offsets']['to']/1000
            exact = t['t_dtw']/100 if t.get('t_dtw', -1) >= 0 else None
            if out and not piece.startswith(' ') and out[-1]['open']:
                w = out[-1]
                w['text'] += piece; w['end'] = max(w['end'], b); w['p'].append(t['p'])
            else: out.append(dict(text=piece, start=a, end=b, p=[t['p']], exact=exact, open=True))
        if out: out[-1]['open'] = False
    kept = []
    for w in out:
        t = w['text'].strip()
        if not t: continue
        if not re.search(r'\w', t) and kept: kept[-1]['text'] += t
        elif re.search(r'\w', t):
            if w['end']-w['start'] < .1 and kept: w['start'] = max(kept[-1]['end'], w['end']-.5)     # the program squeezes a word after a pause
            kept.append(dict(text=t, start=round(w['start'], 2), end=round(max(w['end'], w['start']+.04), 2), sure=round(sum(w['p'])/len(w['p']), 2), **({'exact': w['exact']} if w['exact'] is not None else {})))
    return kept


def hear(path, language='auto'):
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        subprocess.run([str(ff), '-v', 'error', '-i', str(path), '-vn', '-ac', '1', '-ar', '16000', '-c:a', 'pcm_s16le', str(t/'a.wav')], check=True)
        # Loud music makes the program repeat itself for many minutes. Such a clip counts as not read, and the film goes on.
        try: subprocess.run([str(TOOL), '-m', str(MODEL), '-f', str(t/'a.wav'), '-l', language, '-t', '4', '-dtw', 'small', '-nfa', '-ojf', '-of', str(t/'a'), '-np'], check=True, capture_output=True, timeout=max(LEAST, SLOW*(t/'a.wav').stat().st_size/32000))
        except subprocess.TimeoutExpired: return dict(language=None, sure=0, text='', words=[], unread='The program did not finish. Loud music is the usual cause. It does not mean that nobody speaks')
        d = json.loads((t/'a.json').read_text(encoding='utf8', errors='replace'))
    said = d.get('result', {}).get('language')
    # Spoken Hindi and Urdu sound alike. The program often picks the wrong one, and the creator's clips are Hindi.
    if language == 'auto' and said in ('ur', 'pa', 'ne', 'mr'): return hear(path, 'hi')
    w = words(d)
    return dict(language=said, sure=round(sum(x['sure'] for x in w)/len(w), 2) if w else 0, text=' '.join(x['text'] for x in w), words=w)


def run(folder, out):
    if not TOOL.is_file() or not MODEL.is_file(): return None   # speech is optional
    clips, todo = {}, []
    old = json.loads(out.read_text(encoding='utf8')) if out.exists() else {}
    for p in sorted(folder.iterdir()):
        if p.suffix.lower() not in ('.mp4', '.mov', '.m4v', '.mkv', '.webm'): continue
        info = json.loads(intake.ffprobe(p, '-show_streams', '-of', 'json'))
        if not any(s['codec_type'] == 'audio' for s in info['streams']): continue
        mark = intake.digest(p)
        was = old.get('clips', {}).get(p.name)
        if old.get('version') == VERSION and was and was['sha256'] == mark: clips[p.name] = was
        else: todo.append((p, mark))
    with ThreadPoolExecutor(2) as pool:
        for (p, mark), r in zip(todo, pool.map(lambda x: hear(x[0]), todo)): clips[p.name] = dict(r, sha256=mark)
    if todo and align.python():
        with tempfile.TemporaryDirectory() as t:
            sounds = []
            for i, (p, _) in enumerate(todo):
                if not align.fits(clips[p.name]): continue
                subprocess.run([str(ff), '-v', 'error', '-i', str(p), '-vn', '-ac', '1', '-ar', '16000', '-c:a', 'pcm_s16le', str(Path(t)/f'{i}.wav')], check=True)
                sounds.append((Path(t)/f'{i}.wav', clips[p.name]))
            align.add(sounds)
    d = dict(version=VERSION, note='Written by a program. It mishears names, noise and music. Nobody has listened.', clips=dict(sorted(clips.items())))
    intake.save(out, d)
    return d


def lines(clip, start, end, most=26):
    """Caption lines for the words said between two clip seconds."""
    out = []
    for w in clip['words']:
        if (w['start']+w['end'])/2 < start or (w['start']+w['end'])/2 > end: continue
        l = out[-1] if out else None
        if l and len(l['text'])+1+len(w['text']) <= most and w['start']-l['end'] < .6 and not re.search(r'[.?!।]$', l['text']):
            l['text'] += ' '+w['text']; l['end'] = w['end']; l['sure'] = min(l['sure'], w['sure'])
        else: out.append(dict(w, start=min(w.get('onset', w['start']), w['end']-.04)))
    return out


def cut_through(clip, at):
    """The word being said at this clip second, if a cut here would break it."""
    return next((w['text'] for w in clip['words'] if w['start']+.06 < at < w['end']-.06 and w['sure'] >= SURE), None)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('folder', type=Path)
    ap.add_argument('--out', type=Path, required=True)
    a = ap.parse_args()
    d = run(a.folder, a.out)
    print('No speech model on this computer' if d is None else '\n'.join(f"{n}: {c['language']}, sure {c['sure']}: {c['text'][:160]}" for n, c in d['clips'].items()) or 'No clip has sound')
