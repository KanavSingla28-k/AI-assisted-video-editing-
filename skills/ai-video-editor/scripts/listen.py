"""One listening report for each song, and everything in the film that is tied to it.

songmap.py and Earshot follow the beat in two different ways. A beat is sure only when both put it in the same place and
the music has a clear pulse. Where they disagree, or where only one of them could listen, it is unsure and the report says so.
Only then a third listener, Beat This!, is asked if it is there. Its beats count where they are steady and one of the first two hears them too.
The report is understanding/<file>.json, for songs and for clips with music in them.

  python scripts/listen.py JOB            make the reports that are missing, and list them
  python scripts/listen.py JOB --film     how the ties and the loudness came out in the preview

In stories.json a cut, words, a drawing, a sound or a camera step may carry a tie. It is then moved to the nearest one:
  shot      "tie": "beat"                      its first frame. The shot before gets a little longer or shorter
  overlay   "tie": {"to": "accent", "at": 42.1}   at is optional and means seconds in the song
  reveal    {"by": "words", "style": "pop", "tie": "beat"}     every word on the next one
  shot      "moveTie": {"step": 2, "to": "bar"}   the second step of its move
  sounds    "tie": "accent"
The kinds are beat, bar, accent, section, return (the music comes back stronger) and quiet.
"""
import argparse, json, os, subprocess, sys, tempfile
from pathlib import Path
import numpy as np
import intake, sfx, songmap
from runtime_paths import home

VERSION, FPS, HZ = 2, 30, 48000
SHORTEST = 5            # seconds. Earshot finds no beat in less
EARLY = .01             # Earshot puts a beat this much before songmap.py does. Measured on made clicks at three speeds
FRAME = 1/FPS
REACH = dict(beat=.4, bar=1.2, accent=.4, section=1.5, quiet=1.5, **{'return': 1.5})   # seconds a tie may move something by itself
KINDS = tuple(REACH)

SONGS = r"""
import json, sys
from earshot import api, audio, timeline
out = {}
for key, path, middle in json.load(open(sys.argv[1], encoding='utf8')):
    try:
        r = {}
        if middle:
            tags = api.describe(middle)['audioset']
            tags = {x['label']: float(x['p']) for x in tags} if tags and isinstance(tags[0], dict) else {k: float(v) for k, v in tags}
            r['music'] = round(tags.get('Music', 0), 2)
        if not middle or r['music'] >= float(sys.argv[3]):
            x = audio.load(path)
            r.update(timeline.music_grid(audio.to_mono(x)), events=[round(float(e['t']), 3) for e in timeline.detect_events(x)])
        out[key] = r
    except Exception as e: out[key] = dict(error=f'{type(e).__name__}: {e}'[:300])
json.dump(out, open(sys.argv[2], 'w', encoding='utf8'), default=float)
"""


# Beat This! by CPJKU (MIT). It keeps its own folder, because its packages are not wanted in the editor's Python.
# The model is read from the disk, so it never downloads anything by itself.
THIRD = r"""
import json, subprocess, sys
import numpy as np, torch
torch.set_num_threads(4)
from beat_this.inference import Audio2Beats
run, out = Audio2Beats(checkpoint_path=sys.argv[3], device='cpu'), {}
for name, path in json.load(open(sys.argv[1], encoding='utf8')):
    x = np.frombuffer(subprocess.run([sys.argv[4], '-v', 'error', '-i', path, '-vn', '-ac', '1', '-ar', '22050', '-f', 'f32le', '-'], capture_output=True, check=True).stdout, np.float32)
    out[name] = [round(float(t), 3) for t in run(x, 22050)[0]]
json.dump(out, open(sys.argv[2], 'w', encoding='utf8'))
"""


def third():
    """Its Python and its model, or None. Nothing depends on it."""
    d = Path(os.environ.get('REEL_BEATS') or home/'workspace/models/beat-this')
    p = next((p for p in (d/'env/Scripts/python.exe', d/'env/bin/python') if p.is_file()), None)
    return (p, d/'final0.ckpt') if p and (d/'final0.ckpt').is_file() else None


def ask(songs):
    """Beats of these songs, {name: path}, from the third listener."""
    python, model = third()
    with tempfile.TemporaryDirectory() as d:
        intake.save(Path(d)/'ask.json', [[n, str(p)] for n, p in songs.items()])
        r = subprocess.run([str(python), '-c', THIRD, str(Path(d)/'ask.json'), str(Path(d)/'back.json'), str(model), str(sfx.ff)], capture_output=True, text=True, encoding='utf8', errors='replace', timeout=600)
        if r.returncode: raise ValueError((r.stderr.strip().splitlines() or ['no reason given'])[-1][:200])
        return read(Path(d)/'back.json')


def settle_beat(r, ours, theirs, beats):
    """The third listener on a song whose beat was unsure. Changes the report r only when it may be trusted."""
    b, h = np.array(beats, float), r['listening']
    if h['state'] != 'unsure' or len(b) < 9: return
    gaps = np.diff(b)
    usual = np.array([np.median(gaps[max(0, i-4):i+5]) for i in range(len(gaps))])
    if (np.abs(gaps-usual) < .12*usual).mean() < .85: return       # a song may get faster, but its beat does not jump about
    sure = np.zeros(len(b), bool)
    for other in (np.array(ours, float), np.array(theirs, float)+EARLY):
        if not len(other): continue
        same = np.array([np.abs(other-t).min() <= FRAME for t in b])
        sure |= np.array([s and same[max(0, i-2):i+3].mean() >= .6 for i, s in enumerate(same)])
    share = float(sure.mean())
    if share < .35: return
    # Never sure as a whole, and nothing about the bars: it heard those wrong too often in the test.
    h.update(state='partly', share=round(share, 2), third=True, beats=[dict(at=float(t), sure=bool(s)) for t, s in zip(b, sure)],
             why=f'The first two listeners were unsure. A third heard a steady beat, and one of them agrees on {share:.0%} of it')


def read(p): return json.loads(Path(p).read_text(encoding='utf-8-sig'))


# The report

def join(ours, theirs=None):
    """The song map with what the second listener says about it."""
    out, beat = json.loads(json.dumps(ours)), ours['beat']
    at = np.array(beat['times'], float)
    heard = np.array((theirs or {}).get('beats') or [], float)+EARLY
    near = lambda t, other, far=FRAME: bool(len(other)) and float(np.abs(other-t).min()) <= far
    agree = np.array([near(t, heard) for t in at], bool)
    # A single match may be luck. Its neighbours have to match too.
    sure = np.array([a and agree[max(0, i-2):i+3].mean() >= .6 for i, a in enumerate(agree)], bool)
    pulse = beat['confidence'] != 'low' and (theirs or {}).get('confidence') == 'clear'
    share = float(sure.mean()) if len(sure) and pulse else 0.
    if share < .35: sure[:] = False
    state = 'sure' if share >= .8 else 'partly' if share >= .35 else 'unsure'
    if not theirs or theirs.get('error'): why = 'Only one listener: Earshot did not hear this song'
    elif not pulse: why = 'The music has no clear pulse'
    elif state == 'unsure': why = 'The two listeners put the beat in different places'
    else: why = f'Both listeners agree on {share:.0%} of the beats'
    downs, mine = np.array((theirs or {}).get('downbeats') or [], float)+EARLY, set(ours.get('bars', []))
    bars = [dict(at=float(t), sure=bool(s and float(t) in mine)) for t, s in zip(at, sure) if near(t, downs)] if len(downs) else [dict(at=t, sure=False) for t in ours.get('bars', [])]
    if bars and np.mean([b['sure'] for b in bars]) < .35:
        for b in bars: b['sure'] = False
    events = np.array((theirs or {}).get('events') or [], float)
    out['listening'] = dict(state=state, share=round(share, 2), why=why, beats=[dict(at=float(t), sure=bool(s)) for t, s in zip(at, sure)], bars=bars,
                            accents=[dict(at=t, strength=v, sure=near(t, events, .04)) for t, v in ours['accents']],
                            tempo=dict(songmap=beat['perMinute'], earshot=(theirs or {}).get('tempo')))
    if state != 'sure' and beat['confidence'] == 'high':
        out['beat'].update(confidence='medium', advice='Plan cuts on sections and accents. Use only the beats marked sure.')
    return out


def study(job, assets, ears=None):
    """Reports for every song, and for every clip that has music in it. Returns what the editor should know."""
    # Only plain names: a full path would put the report beside the footage.
    if any(Path(n).name != n for n in assets): raise ValueError('Give the files by their names in the job')
    out, kept, todo, said = job/'understanding', {}, {}, []
    out.mkdir(parents=True, exist_ok=True)
    known = read(out/'listening.json') if (out/'listening.json').exists() else {}
    able = ears is not None or bool(sfx.ears())
    for name, m in assets.items():
        sound = m['kind'] == 'audio' or m['kind'] == 'video' and any(s.get('codec_type') == 'audio' for s in m['streams'])
        if not sound or float(m['format']['duration']) < SHORTEST: continue
        key = dict(version=[VERSION, songmap.VERSION], sha256=m['sha256'], ears=able, third=bool(third()))
        was = known.get(name, {})
        if was.get('key') == key and (not was['song'] or (out/(name+'.json')).is_file()): kept[name] = was
        else: todo[name] = key
    if todo:
        back = {}
        if able:
            with tempfile.TemporaryDirectory() as d:
                rows = []
                for i, name in enumerate(todo):
                    m, middle = assets[name], ''
                    if m['kind'] == 'video':
                        middle = str(Path(d)/f'{i}.wav')
                        start = max(0, float(m['format']['duration'])/2-5)
                        r = subprocess.run([str(sfx.ff), '-v', 'error', '-ss', str(start), '-t', '10', '-i', str(job/'assets'/name), '-vn', '-ac', '1', '-ar', str(HZ), middle], capture_output=True)
                        if r.returncode: continue
                    rows.append([name, str(job/'assets'/name), middle])
                intake.save(Path(d)/'ask.json', rows)
                try:
                    (ears or (lambda a, b: sfx.earshot(SONGS, a, b, sfx.MUSIC)))(Path(d)/'ask.json', Path(d)/'back.json')
                    back = read(Path(d)/'back.json')
                except (ValueError, OSError, subprocess.SubprocessError) as e: said.append(f'Earshot could not listen to the songs: {str(e)[:200]}')
        lost = {}
        for name, key in todo.items():
            theirs, song = back.get(name), assets[name]['kind'] == 'audio'
            # A clip that nobody could hear is not called a song, and is tried again the next time.
            if not song and (not theirs or 'error' in theirs): continue
            if song or theirs['music'] >= sfx.MUSIC:
                song = True
                try:
                    r = dict(key=key, **join(songmap.analyse(job/'assets'/name), theirs))
                    intake.save(out/(name+'.json'), r)
                    if r['listening']['state'] == 'unsure': lost[name] = (r, r['beat']['times'], (theirs or {}).get('beats') or [])
                except (ValueError, IndexError) as e: said.append(f'{name} could not be mapped as a song: {e}'); continue
            if theirs and 'error' not in theirs or not able: kept[name] = dict(key=key, song=song, music=(theirs or {}).get('music'))
        if lost and third():
            try:
                for name, beats in ask({n: job/'assets'/n for n in lost}).items():
                    settle_beat(*lost[name], beats)
                    intake.save(out/(name+'.json'), lost[name][0])
            except (ValueError, OSError, subprocess.SubprocessError) as e: said.append(f'The third listener could not help with the beat: {str(e)[:200]}')
    intake.save(out/'listening.json', kept)
    for name, m in assets.items():
        if (out/(name+'.json')).is_file() and 'listening' in (r := read(out/(name+'.json'))):
            said.append(f"{name}: {r['listening']['why']}. "+dict(sure='Beats may guide cuts and words.', partly='Tie only to beats marked sure.', unsure='The beat is UNSURE: plan from sections, accents and quiet places.')[r['listening']['state']])
    return said


def reports(folder):
    """Every listening report of a job, by file."""
    return {p.name[:-5]: r for p in sorted(Path(folder).glob('*.json')) if isinstance(r := read(p), dict) and 'listening' in r and 'beat' in r}


# Ties

def cues(r, kind):
    """[(second, sure)] in the song."""
    h = r['listening']
    if kind == 'beat': return [(b['at'], b['sure']) for b in h['beats']]
    if kind == 'bar': return [(b['at'], b['sure']) for b in h['bars']]
    if kind == 'accent': return [(a['at'], a['sure']) for a in h['accents']]
    if kind == 'quiet': return [(a, True) for a, b in r['quiet']]
    # Sections are found to the second. The clear hit nearest to the change says where it begins.
    marks = [s['start'] for s in r['sections'][1:]] if kind == 'section' else r['energyRises']
    hits, out = [a['at'] for a in h['accents'] if a['sure']]+[b['at'] for b in h['bars'] if b['sure']], []
    for m in marks:
        near = min(hits, key=lambda t: abs(t-m), default=None)
        out.append((near, True) if near is not None and abs(near-m) <= 1 else (m, False))
    return out


def nearest(r, kind, at, reach):
    c = min(cues(r, kind), key=lambda c: abs(c[0]-at), default=None)
    return c if c and abs(c[0]-at) <= reach+1e-6 else None


def tie(concept, found, song, file_of, edges_of):
    """Move everything that carries a tie. Changes the concept in place, and returns questions about unsure ones."""
    shots, music, record, ask = concept['shots'], concept.get('music'), [], []

    def spec(t, name):
        t = dict(to=t) if isinstance(t, str) else dict(t or {})
        if t.get('to') not in KINDS or set(t)-{'to', 'at', 'step'}: raise ValueError(f'{name}: a tie needs to: {", ".join(KINDS)}, and may have at (seconds in the song)')
        return t

    def source(n):
        """The music under shot n, and the song second at film frame 0."""
        if music: file, zero = song, round(music.get('start', 0)*FPS)/FPS
        else:
            s = shots[n-1]
            if not s.get('sound') or s.get('speed'): raise ValueError(f'shot {n}: there is no music here to tie to')
            file, zero = file_of(s), round(s['in']*FPS)/FPS-edges_of(concept)[n-1]/FPS
        if file not in found: raise ValueError(f'{file} has no listening report. Run python scripts/listen.py on the job')
        return file, zero

    def find(t, frame, n, name, after=None):
        """The film frame of the cue nearest to a frame."""
        file, zero = source(n)
        r, want = found[file], t.get('at', zero+frame/FPS)
        if after is not None: c = next((c for c in cues(r, t['to']) if c[0]-zero > (after-.5)/FPS), None)
        else: c = nearest(r, t['to'], want, .1 if 'at' in t else REACH[t['to']])
        if not c:
            c = nearest(r, t['to'], want, 1e9)
            raise ValueError(f"{name}: no {t['to']} near {want:.2f} s of {file}"+(f'. The nearest is at {c[0]:.2f} s' if c else ', and none in the whole song'))
        f = round((c[0]-zero)*FPS)
        if not c[1]: ask.append(f"{name} is tied to a {t['to']} at {c[0]:.2f} s of {file} that is unsure. {r['listening']['why']}. Tie it to an accent, or check it by ear?")
        return f, dict(file=file, to=t['to'], cue=round(c[0], 3), sure=c[1])

    for i, s in enumerate(shots):
        if 'tie' not in s: continue
        name, t = f'shot {i+1}', spec(s.pop('tie'), f'shot {i+1}')
        if not i: raise ValueError(f'{name}: the first shot has no cut to tie. Choose where the song starts')
        if shots[i-1].get('speed'): raise ValueError(f'{name}: the shot before changes speed, so its end cannot be moved')
        at = edges_of(concept)
        f, row = find(t, at[i], i if not music else i+1, name)
        if f-at[i-1] < 6: raise ValueError(f'{name}: the shot before would be shorter than a fifth of a second')
        # The exact sum, so that the cut lies on its frame however the shots before were rounded.
        shots[i-1]['out'] = round(shots[i-1]['out']+f/FPS-length(shots[:i]), 6)
        if t['to'] in ('beat', 'bar') and row['sure']: s['cut'] = 'on'
        record.append(dict(what='cut', shot=i+1, moment=s['moment'], offset=0, **row))
    edges = edges_of(concept)

    def moved(e, name, what, id):
        n = e.get('shot')
        if not isinstance(n, int) or not 1 <= n <= len(shots): return
        reveal = e.get('reveal') if isinstance(e.get('reveal'), dict) else {}
        if ('tie' in e or 'tie' in reveal) and 'at' not in e: raise ValueError(f'{name}: something tied to the music needs at, not clipAt')
        if 'tie' in e:
            f, row = find(spec(e.pop('tie'), name), edges[n-1]+round(e['at']*FPS), n, name)
            if not edges[n-1] <= f < edges[n]: raise ValueError(f"{name}: that {row['to']} is outside shot {n}")
            e['at'] = (f-edges[n-1])/FPS
            record.append(dict(what=what, id=id, offset=0, **row))
        if 'tie' in reveal:
            t, first = spec(reveal.pop('tie'), name+' words'), edges[n-1]+round(e['at']*FPS)
            reveal['at'], after = [], first
            for k, w in enumerate(e.get('text', '').split(), 1):
                f, row = find(t, first, n, f'{name}, "{w}"', after)
                reveal['at'].append((f-first)/FPS)
                record.append(dict(what=f'word {k}', id=id, offset=f-first, **row))
                after = f+1

    for e in concept.get('overlays', []): moved(e, f"overlay {e.get('id', '?')}", 'words' if e.get('kind') == 'text' else e.get('kind', 'drawing'), e.get('id'))
    for i, e in enumerate(concept.get('sounds', []), 1): moved(e, f'sound {i}', 'sound', f'sound-{i}')
    for i, s in enumerate(shots):
        if 'moveTie' not in s: continue
        name, t = f'shot {i+1} move', spec(s.pop('moveTie'), f'shot {i+1} move')
        k = t.get('step')
        if not isinstance(k, int) or not 1 <= k <= len(s.get('move') or []): raise ValueError(f'{name}: step counts the steps of move, from 1')
        f, row = find(t, edges[i]+round(s['move'][k-1][0]*FPS), i+1, name)
        if not edges[i] <= f < edges[i+1]: raise ValueError(f"{name}: that {row['to']} is outside the shot")
        s['move'][k-1] = [(f-edges[i])/FPS, *s['move'][k-1][1:]]
        record.append(dict(what=f'move step {k}', shot=i+1, moment=s['moment'], offset=f-edges[i], **row))
    if record: concept['ties'] = record
    return ask


def length(shots):
    import steady
    return sum(float(steady.clock(s['speed'], s['in'], s['out'])[1][-1]) if s.get('speed') else s['out']-s['in'] for s in shots)


def tied(plan): return next((x['ties'] for x in plan['decisions'].get('treatment', []) if 'ties' in x), [])


def place(plan, t):
    """The film frame of something tied, and the film frame of a second in its song. None when either is gone."""
    d = plan['decisions']
    if 'sceneId' in t: here = next((s['startFrame'] for s in d['board'] if s['id'] == t['sceneId']), None)
    else: here = next((l['startFrame'] for k in ('type', 'motion', 'layout', 'mix') for l in d[k] if l['id'] == t['id']), None)
    if here is None: return None, None
    here += t['offset']
    fps = plan['project']['fps']
    under = [l for l in d['mix'] if l['file'] == t['file'] and l['startFrame']-1 <= here <= l['startFrame']+l['durationFrames']]
    if not under: return here, None
    l = under[0]
    return here, lambda second: l['startFrame']+second*fps-l.get('sourceStartFrame', 0)


def drift(plan, found):
    """[(tie, frames from its beat)]. After a change another beat of the same kind may be the right one, so the nearest counts."""
    out = []
    for t in tied(plan):
        here, film = place(plan, t)
        if here is None: continue
        options = [c for c, _ in cues(found[t['file']], t['to'])] if t['file'] in found else [t['cue']]
        best = min(options, key=lambda c: abs(film(c)-here), default=None) if film else None
        out.append((t, best, None if best is None else here-film(best)))
    return out


def missed(rows): return [r for r in rows if r[2] is None or abs(r[2]) > 1]


def label(t): return f"{t.get('sceneId') or t['id']} {t['what']}"


def settle(plan, found):
    """Point every tie at the beat it lies on now, drop what is gone, and say what is no longer on one."""
    rows, notes = drift(plan, found), []
    for t, cue, off in rows:
        if off is not None and abs(off) <= 1:
            t['cue'] = round(cue, 3)
            t['sure'] = dict(cues(found[t['file']], t['to'])).get(cue, t['sure']) if t['file'] in found else t['sure']
        else: notes.append(f"{label(t)} was on a {t['to']} and is now "+(f'{off:+.0f} frames from the nearest one' if off is not None else 'without its music')+'. Move it, or leave it free?')
    for x in plan['decisions']['treatment']:
        if 'ties' in x: x['ties'] = [t for t, _, _ in rows]
    return notes


def meet(rows, turn, r, start, total):
    """Where the questions of the film and the music could meet. They ask, and never stop a film."""
    out, values = [], r['energy']['values']
    level = lambda t: values[min(len(values)-1, max(0, int(t)))]
    back = [c for c, _ in cues(r, 'return')]
    ends = r['lastSound']
    if level(start) > .75*max(values) and min(values) < .5*max(values):
        out.append(f"The film opens in a loud place of the song ({start:.1f} s). A quiet opening leaves room to rise"+(f", such as {r['quiet'][0][0]:.1f} s" if r['quiet'] and r['quiet'][0][0]+total <= ends else '')+'. Is loud meant?')
    if turn is not None:
        c = nearest(r, 'accent', start+turn, 1.5)
        if not c: out.append(f'The film turns at {turn:.1f} s, and the song does nothing there. Can the turn sit on an accent?')
        elif abs(c[0]-start-turn) > .1: out.append(f'The film turns at {turn:.1f} s, and an accent comes at {c[0]-start:.1f} s. Tie the cut or the words there to it?')
    big = next((q for q in rows if q['big'] and q['paid'] is not None), None)
    if big and back:
        c = min(back, key=lambda c: abs(c-start-big['paid']))
        off = c-start-big['paid']
        if abs(off) > .5:
            able = start+off >= 0 and start+off+total <= ends
            out.append(f"The answer comes at {big['paid']:.1f} s, and the song comes back at {c-start:.1f} s. "+(f'With the song starting at {start+off:.1f} s they meet. Try it?' if able else 'Can they meet?'))
    return out


# The finished film

def film(path, plan, media, found, facts=None):
    """How the ties came out in the encoded film. The song is looked for in the sound of the film itself."""
    x, rows, where = sfx.pcm(path).mean(1), [], {}
    for t, cue, off in drift(plan, found):
        row = dict(what=label(t), to=t['to'], sure=t['sure'], frames=None)
        l = next((l for l in plan['decisions']['mix'] if l['file'] == t['file']), None)
        if off is not None and l:
            if l['id'] not in where:
                # Six seconds of it are enough to know whether the renderer set the song down early or late.
                n = min(l['durationFrames'], 6*FPS)
                part = sfx.played(dict(l, durationFrames=l['durationFrames']), media)
                a = max(0, (len(part)-n*HZ//FPS)//2)
                where[l['id']] = sfx.where(x, part[a:a+n*HZ//FPS], l['startFrame']/FPS+a/HZ)
            late, sure = where[l['id']]
            row['frames'] = round(float(off-(late or 0)*FPS if sure >= .5 else off), 2)
            row['heard'] = sure >= .5
        rows.append(row)
    good = sum(r['frames'] is not None and abs(r['frames']) <= 1 for r in rows)
    out = dict(sha256=intake.digest(path), ties=rows, onTime=good, truePeak=(facts or {}).get('truePeak'), loudness=(facts or {}).get('loudness'))
    out['said'] = statement(out)
    return out


def statement(r):
    """What was measured, and no more than that."""
    parts = []
    if r.get('loudness') is not None: parts.append(f"loudness {r['loudness']:.1f} LUFS")
    if r.get('truePeak') is not None: parts.append(f"true peak {r['truePeak']:+.1f} dB")
    rows = r['ties']
    if rows:
        parts.append(f"{r['onTime']} of {len(rows)} tied things within one frame of the music")
        doubt = sum(not x['sure'] for x in rows)
        if doubt: parts.append(f'{doubt} of them on a beat that is unsure')
    return ('Measured by a program: '+', '.join(parts)+'. ' if parts else '')+'No person has listened'


def after(job, plan, state, gates):
    """Run after a preview passed. Returns lines for the editor, and keeps the result for the director and the reviewer."""
    if not plan['decisions'].get('mix'): return []
    r = film(job/state['preview'], plan, job/'assets', reports(job/'understanding'), gates['gate1']['facts'])
    intake.save(job/'understanding/listening-film.json', r)
    return [r['said']+'.']+[f"Look at this: {x['what']} is "+(f"{x['frames']:+.1f} frames from its {x['to']}" if x['frames'] is not None else 'without its music') for x in r['ties'] if x['frames'] is None or abs(x['frames']) > 1]


def told(job, encoded):
    """The measured result of exactly this preview, for whoever judges the film."""
    p = job/'understanding/listening-film.json'
    r = read(p) if p.is_file() else {}
    return {k: r[k] for k in ('said', 'ties')} if r.get('sha256') == encoded else dict(said='No person has listened, and nothing was measured', ties=[])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('job', type=Path)
    ap.add_argument('--film', action='store_true')
    a = ap.parse_args()
    job = a.job.resolve()
    if a.film:
        state = read(job/'state.json')
        if not state.get('preview') or not (job/'qa.json').is_file(): raise ValueError('There is no checked preview yet')
        lines = after(job, read(job/'plan.json'), state, read(job/'qa.json')['gates'])
    else:
        items = {m['file']: m for m in read(job/'media.json')}
        lines = study(job, {n: items[p] for n, p in read(job/'sources.json').items()})
    print('\n'.join(lines) or 'There is no music in this job')


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'): sys.stdout.reconfigure(encoding='utf8')
    try: main()
    except (ValueError, OSError, subprocess.SubprocessError) as e: sys.exit(str(e))
