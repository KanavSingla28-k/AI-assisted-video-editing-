"""Small samples of the two or three joins where the story turns, always with the plain cut among them.

  python scripts/seams.py JOB                       the turn and the answers from the question map
  python scripts/seams.py JOB --cut s4-mural s13    these cuts instead, by the shot that begins there
  python scripts/seams.py JOB --at s4-mural 0.3 0.6     the place a circle opens from, across and down
  python scripts/seams.py JOB --choose s4-mural B "their words"      what the creator picked

Each cut becomes one short half-size video that shows A, B, C and D in turn, with the sound of the last preview.
Nothing in the film changes. A choice is written down, with the lines to put into stories.json.
"""
import argparse, copy, json, shutil, subprocess, sys, time, uuid
from pathlib import Path
import edit, effects, sections, story
from runtime_paths import chrome, ff, fonts, root

MOST, AROUND = 3, 1.2      # cuts for one film, and seconds shown on each side
NAMES = dict(visual='selects', image='layout', graphics='motion', text='type', audio='mix')
SAYS = dict(cut='a plain cut', now='as the film has it now', whip='the camera swings across', circle='the next shot opens in a circle', edge='an edge passes and it has changed',
            curtain='it opens from the middle', leak='warm light passes', flash='a flash')
TRIED = ('whip', 'circle', 'edge', 'leak', 'curtain', 'flash')


def turns(holds, scenes):
    """The scenes that begin where the story turns: the turn itself, then the answers to the questions, the biggest first."""
    order = [s['id'] for s in scenes]
    big = story.biggest(holds['questions']) if holds and holds.get('questions') else None
    places = [(holds or {}).get('turn'), *(q.get('paid') for q in sorted((holds or {}).get('questions', []), key=lambda q: q is not big))]
    out = []
    for p in places:
        if p and p.get('sceneId') in order[1:] and p['sceneId'] not in out: out.append(p['sceneId'])
    return out[:MOST]


def whole(t):
    """The film as it is, as decisions."""
    d = {v: [] for v in NAMES.values()}
    for tr in copy.deepcopy(t['tracks']): d[NAMES[tr['kind']]] += tr['layers']
    return dict(d, board=copy.deepcopy(t['scenes']), joins=[], groups=copy.deepcopy(t.get('groups', [])))


def bare(t, sid):
    """The same with a plain cut into this shot."""
    d = whole(t)
    d['layout'] = [l for l in d['layout'] if l['id'] != 'open-'+sid]
    next(s for s in d['board'] if s['id'] == sid).pop('cutEffect', None)
    return d


def variants(t, plan, sid, assets, folder, at=None, most=3):
    """[kind, decisions, what stories.json needs] for the plain cut and up to three others the footage supports, and why others were left out."""
    scene = next(s for s in t['scenes'] if s['id'] == sid)
    if scene.get('transitionIn') or (scene.get('cutEffect') or {}).get('type') == 'object': raise ValueError(f'{sid}: this join lies over both shots, so another one would move the film. Change it in stories.json')
    has = (scene.get('cutEffect') or {}).get('type') or next(('open' for tr in t['tracks'] for l in tr['layers'] if l['id'] == 'open-'+sid), None)
    out, no = [('cut', bare(t, sid), None)], []
    if has:
        out.append(('now', whole(t), 'keep'))
    for kind in TRIED:
        if len(out) > most: break
        if kind == has: continue
        if kind == 'circle' and not at:
            no.append('circle: name the thing it opens from with --at. Out of an empty middle it says nothing')
            continue
        d, how = bare(t, sid), dict(type=kind) if kind in effects.KINDS else dict(type='open', way=kind, **({'at': at} if at and kind == 'circle' else {}))
        ask = dict(how, sceneId=sid, reason='a sample')
        try:
            if how['type'] == 'open': d, _made = effects.opened(dict(d, joins=[ask]), assets, folder, t['project']); assets.update(_made)
            else:
                e = effects.resolve(dict(d, joins=[ask], treatment=plan['decisions'].get('treatment', [])), folder, t['project'])[0]['effect']
                next(s for s in d['board'] if s['id'] == sid)['cutEffect'] = e
        except ValueError as x:
            no.append(f'{kind}: {x}')
            continue
        out.append((kind, d, how))
    return out, no


def badge(letter, words, size, out):
    from PIL import Image, ImageDraw, ImageFont
    im = Image.new('RGBA', size, (0, 0, 0, 0))
    d, big, small = ImageDraw.Draw(im), ImageFont.truetype(str(fonts/'arialbd.ttf'), 40), ImageFont.truetype(str(fonts/'arial.ttf'), 20)
    d.rounded_rectangle((16, 16, 16+48+12+d.textlength(words, small)+14, 68), 10, fill=(0, 0, 0, 190))
    d.text((28, 19), letter, font=big, fill='white')
    d.text((76, 31), words, font=small, fill='white')
    im.save(out)


def show(job, sids, places=None):
    job = job.resolve()
    t, plan = edit.load(job/'timeline.json'), edit.load(job/'plan.json')
    items, folder, fps, W, H = edit.catalogue(job), job/'assets', t['project']['fps'], t['project']['width'], t['project']['height']
    assets = {n: items[p] for n, p in edit.load(job/'sources.json').items() if p in items}
    order = [s['id'] for s in t['scenes']]
    sids = [next((o for o in order if o == s), None) or next((o for o in order if o.split('-')[0] == s), s) for s in sids]
    if bad := [s for s in sids if s not in order[1:]]: raise ValueError(f"{', '.join(bad)}: name the shot after the cut, one of {', '.join(order[1:])}")
    if len(sids) > MOST: raise ValueError(f'At most {MOST} joins for one film. The others stay plain cuts')
    out, record = job/'seams', []
    out.mkdir(exist_ok=True)
    preview = next(iter(sorted(job.glob('preview-[0-9]*.mp4'), key=lambda p: -int(p.stem.split('-')[1]) if p.stem.split('-')[1].isdigit() else 1)), None)
    work = job/('seams-'+uuid.uuid4().hex[:8])
    work.mkdir()
    try:
        pieces, made = [], []
        for sid in sids:
            s = next(s for s in t['scenes'] if s['id'] == sid)
            a, b = max(0, s['startFrame']-round(AROUND*fps)), min(t['project']['durationFrames'], s['startFrame']+round(AROUND*fps))
            ways, no = variants(t, plan, sid, assets, folder, (places or {}).get(sid))
            for n, (kind, d, how) in enumerate(ways):
                check = work/f'{sid}-{n}'
                check.mkdir()
                film, _ = edit.compile_edit(d, t['project'], assets, check, folder)
                film = dict(film, tracks=[tr for tr in film['tracks'] if tr['kind'] != 'audio'])
                f = work/f'{sid}-{n}.mp4'
                pieces.append(dict(name=f'{sid} {kind}', timeline=film, out=str(f), range=[a, b-1]))
                made.append((sid, 'ABCD'[n], kind, how, f, a, b))
            record.append(dict(cut=sid, options=[dict(letter='ABCD'[n], kind=k, says=SAYS[k], effect=h) for n, (k, _, h) in enumerate(ways)], left=no))
        import parts
        (work/'work.json').write_text(json.dumps(dict(assets=str(folder.resolve()), chrome=str(chrome), scale=.5, pieces=pieces, parts={n: str(f) for n, f in parts.code(t, folder).items()})), encoding='utf8')
        env = parts.tools(job.resolve())
        r = subprocess.run(['node', 'scripts/sections.cjs', str((work/'work.json').resolve())], cwd=root, env=env, capture_output=True, text=True, encoding='utf8', errors='replace', timeout=900)
        if r.returncode: raise ValueError('The samples could not be drawn: '+r.stderr.strip()[:600])
        for x in record:
            mine = [m for m in made if m[0] == x['cut']]
            cmd, mix = [str(ff), '-y', '-v', 'error'], []
            for _, letter, kind, _, f, a, b in mine:
                badge(letter, SAYS[kind], (W//2, H//2), work/f'{letter}.png')
                cmd += ['-i', str(f), '-i', str(work/f'{letter}.png')]
            if preview: cmd += ['-i', str(preview)]
            for n, m in enumerate(mine):
                mix.append(f'[{2*n}:v][{2*n+1}:v]overlay,setsar=1[v{n}]')
                if preview: mix.append(f'[{2*len(mine)}:a]atrim={m[5]/fps:.4f}:{m[6]/fps:.4f},asetpts=PTS-STARTPTS,afade=t=out:st={(m[6]-m[5])/fps-.05:.3f}:d=0.05[a{n}]')
            mix.append(''.join(f'[v{n}]'+(f'[a{n}]' if preview else '') for n in range(len(mine)))+f'concat=n={len(mine)}:v=1:a={int(bool(preview))}[v]'+('[a]' if preview else ''))
            x['file'] = f"{x['cut']}.mp4"
            subprocess.run([*cmd, '-filter_complex', ';'.join(mix), '-map', '[v]', *(['-map', '[a]', '-c:a', 'aac', '-b:a', '192k'] if preview else []), '-c:v', 'libx264', '-crf', '18', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', str(out/x['file'])], check=True)
    finally: shutil.rmtree(work, ignore_errors=True)
    old = [x for x in edit.load(out/'seams.json')['cuts'] if x['cut'] not in sids] if (out/'seams.json').exists() else []
    edit.save(out/'seams.json', dict(cuts=old+record))
    return record


def choose(job, sid, letter, words):
    f = job/'seams'/'seams.json'
    if not f.exists(): raise ValueError('Make the samples first')
    data = edit.load(f)
    x = next((x for x in data['cuts'] if x['cut'] == sid), None)
    pick = x and next((o for o in x['options'] if o['letter'] == letter.upper()), None)
    if not pick: raise ValueError('No such sample was made')
    if not words.strip(): raise ValueError('Write their own words')
    x['chosen'] = dict(letter=pick['letter'], kind=pick['kind'], words=words, on=time.strftime('%Y-%m-%d'))
    edit.save(f, data)
    if pick['kind'] == 'cut': return 'A plain cut: leave effect out of this shot in stories.json'
    if pick['kind'] == 'now': return 'The film stays as it is'
    return 'For this shot in stories.json: '+json.dumps(dict(effect=dict(pick['effect'], reason='WHY THE STORY TURNS HERE', fallback='a plain cut')))


def main():
    sys.stdout.reconfigure(encoding='utf8')
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('job', type=Path); p.add_argument('--cut', nargs='+')
    p.add_argument('--at', nargs=3, action='append', default=[], metavar=('SHOT', 'ACROSS', 'DOWN')); p.add_argument('--choose', nargs=3, metavar=('SHOT', 'LETTER', 'WORDS'))
    a = p.parse_args()
    try:
        if a.choose: print(choose(a.job, *a.choose)); return
        cuts = a.cut or turns(story.mapped(edit.load(a.job/'plan.json')), edit.load(a.job/'timeline.json')['scenes'])
        if not cuts: sys.exit('This film has no question map, so name the cuts with --cut. Joins that do not carry the story stay plain cuts')
        for x in show(a.job, cuts, {s: [float(u), float(v)] for s, u, v in a.at}):
            print(f"{x['cut']}: {a.job/'seams'/x['file']}")
            for o in x['options']: print(f"  {o['letter']} {o['says']}")
            for n in x['left']: print(f'  left out, {n}')
    except (ValueError, FileNotFoundError) as e: sys.exit(str(e))


if __name__ == '__main__': main()
