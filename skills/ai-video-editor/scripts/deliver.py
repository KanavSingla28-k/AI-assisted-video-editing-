"""Gather everything about one finished film in a folder: the video, its timeline, its asset list and its history.

  python scripts/deliver.py "My film"        a film in output/, by name

Clips are listed, not copied. The folder is for the creator. Nothing is sent anywhere.
"""
import csv, json, re, shutil, sys, uuid
from datetime import datetime
from pathlib import Path
import overlays, sfx, typefaces
from edit import digest, home, jobs, load, notes, require, root

reviews = home/'workspace/reviews'


def day(t):
    return datetime.fromisoformat(t).astimezone().strftime('%Y-%m-%d')


def source(film):
    """The job and review version a finished film was exported from."""
    size, mark = film.stat().st_size, digest(film)
    for m in [*jobs.glob('*/v*/master-*.mp4'), *reviews.glob('*/masters/*/master.mp4')]:
        if m.stat().st_size == size and digest(m) == mark:
            if m.is_relative_to(jobs): return m.parent, None, None
            base, v = m.parents[2], m.parent.name
            first = load(base/'history.json')['versions']['v001']['preview']
            job = next((s.parent for s in jobs.glob('*/v*/state.json') if load(s).get('encoded') == first), None)
            require(job, 'The job this film came from is no longer here')
            return job, base, v
    raise ValueError('No job or review holds this film. Only full-size exports of approved films can be packed')


def permissions(paths):
    """The line in ASSETS.md about each folder or file."""
    rows = [[c.strip() for c in l.strip('|\n ').split('|')] for l in ((home/'ASSETS.md').read_text(encoding='utf8') if (home/'ASSETS.md').exists() else '').splitlines() if l.startswith('|') and '---' not in l][1:]
    out = {}
    for p in paths:
        near = '/'.join(Path(p).parts[-2:-1])
        if Path(p).is_relative_to(root/'samples'): near = 'samples/'
        if Path(p).parent == root/'public' and Path(p).name in overlays.SOUNDS.values():
            out[p] = 'Made by this project. Free to use'
            continue
        if Path(p).parent == sfx.LIBRARY:
            out[p] = sfx.allowed(p) or 'NOT RECORDED in the sound library'
            continue
        out[p] = next((r[2] for r in rows if near and f'{near}`' in ' '.join(r[:2])), 'NOT RECORDED in ASSETS.md')
    return out


def assets(t, job):
    """One row per file that is seen or heard in the film."""
    where, steadied = load(job/'sources.json'), load(job/'steady.json') if (job/'steady.json').exists() else {}
    plan = load(job/'plan.json') if (job/'plan.json').exists() else {}
    import steady
    made = {n: e['file'] for e in plan.get('steady', []) for n in (steady.name(e), steady.sound_name(e))}
    # A raised voice is the clip's own sound, so it is listed as that clip.
    if (job/'voice.json').exists(): made.update({n: m['source'] for n, m in load(job/'voice.json').items() if m.get('source')})
    origin = {}
    for r in (home/'workspace/intake').glob('*/intake.json'):
        for m in load(r)['media']: origin[str(r.parent/'media'/m['working'])] = (m['source'], m['sourceSha256'])
    rows, fps = {}, t['project']['fps']
    for tr in t['tracks']:
        for l in tr['layers']:
            if not l.get('file'): continue
            n = made.get(l['file'], l['file'])
            p = where.get(n, n)
            src, mark = origin.get(p, (p, None))
            r = rows.setdefault(n, dict(file=Path(src).name, folder=Path(src).parent.name, use=set(), at=set(), sha256=mark or digest(job/'assets'/n), path=src))
            r['use'].add('sound' if tr['kind'] == 'audio' else 'picture')
            r['at'].add((l['startFrame']/fps, (l['startFrame']+l['durationFrames'])/fps))
    fonts = {{'serif': 'Georgia', 'hindi': 'Nirmala UI', 'script': 'Script MT Bold', 'heavy': 'Impact', 'italic': 'Georgia Italic', **{k: x['name'] for k, x in typefaces.ALL.items()}}.get(l.get('font'), 'Arial Bold') for tr in t['tracks'] if tr['kind'] == 'text' for l in tr['layers']}
    allowed = permissions([r['path'] for r in rows.values()])
    out = [dict(file=r['file'], folder=r['folder'], used_for=' and '.join(sorted(r['use'])), in_film_at='; '.join(f'{a:.2f}-{b:.2f} s' for a, b in sorted(r['at'])), permission=allowed[r['path']], sha256=r['sha256']) for r in rows.values()]
    return out+[dict(file=f, folder='Windows fonts', used_for='text', in_film_at='', permission='Use on this computer only. Do not redistribute the font file', sha256='') for f in sorted(fonts)]


def history(job, base, v):
    """What the creator asked for and approved, oldest first. Only recorded words."""
    chain = [job]
    while (chain[0]/'revision.json').exists(): chain.insert(0, Path(load(chain[0]/'revision.json')['parent']))
    out = ['FIRST REQUEST', '  "'+load(chain[0]/'brief.json')['request'].strip()+'"', '']
    for j in chain:
        if not j.exists():
            out += ['(An earlier version is no longer on this computer)', '']
            continue
        if (j/'revision.json').exists():
            r = load(j/'revision.json')
            out += ['CHANGE', f'  Trial by Claude, not a request from the creator: {r["words"][4:].lstrip(" ,:")}' if r['words'].startswith('TEST') else f'  Asked: "{r["words"]}"', f"  Changed: {', '.join(r['report']['changed'])}", f"  Length: {r['report']['seconds'][0]:.1f} s to {r['report']['seconds'][1]:.1f} s"]
            if (j/'revision-proof.json').exists(): out.append(f"  Other shots compared with the version before: {'all the same' if load(j/'revision-proof.json')['allSame'] else 'NOT all the same'}")
        for n in notes(j): out.append(f"  Note on {'storyboard '+str(n['storyboard']) if 'storyboard' in n else 'the preview' if 'preview' in n else 'the plan'}: \"{n['words']}\"")
        ok = load(j/'approvals.json') if (j/'approvals.json').exists() else {}
        for kind in ('storyboard', 'preview'):
            if ok.get(kind): out.append(f"  {kind.capitalize()}{' '+str(ok[kind]['version']) if ok[kind].get('version') else ''} approved {day(ok[kind]['time'])}: \"{ok[kind]['words']}\"")
        if (j/'editorial-review.json').exists():
            for p in load(j/'editorial-review.json').get('points', []):
                if p['severity'] == 'serious': out.append(f"  Reviewer, at {p['time']:g} s: {p['what']}\n    Answer: {p.get('answer', 'none')}")
        out.append('')
    if base:
        versions, line, k = load(base/'history.json')['versions'], [], v
        while k:
            line.insert(0, k)
            k = versions[k]['parent']
        for k in line:
            x = versions[k]
            if x.get('feedback'): out += ['SMALL CHANGE IN REVIEW', f'  {x["feedback"]}', '']
            if x.get('accepted'): out += [f"  Final preview approved {day(x['accepted']['time'])}: \"{x['accepted']['words']}\"", '']
    return out


def main(name):
    require(re.fullmatch(r"[\w][\w ()'-]*", name), 'Give the film\'s name without .mp4')
    film = home/'output'/(name+'.mp4')
    require(film.exists(), f'{film.name} is not in output/')
    out = home/'output'/(name+' - package')
    known = {film.name, 'timeline.json', 'assets.csv', 'History.txt'}
    require(not out.exists() or {p.name for p in out.iterdir()} <= known, f'{out.name} holds other files. Choose another place for them first')
    job, base, v = source(film)
    t = load((base/v if base else job)/'timeline.json')
    qa = load((base/'masters'/v/'qa.json') if base else job/'master-qa.json')
    rows = assets(t, job)
    part = out.with_name('.'+uuid.uuid4().hex)
    part.mkdir()
    try:
        shutil.copyfile(film, part/film.name)
        require(digest(part/film.name) == digest(film), 'The copy does not match')
        (part/'timeline.json').write_text(json.dumps(t, indent=1, ensure_ascii=False), encoding='utf8')
        with (part/'assets.csv').open('w', newline='', encoding='utf-8-sig') as f:
            w = csv.DictWriter(f, rows[0])
            w.writeheader()
            w.writerows(rows)
        x, p = qa['technical'], t['project']
        text = [name, '='*len(name), '', f"{p['durationFrames']/p['fps']:.1f} seconds, {x['size'][0]}x{x['size'][1]}, {p['fps']} frames a second", f"File fingerprint (SHA-256): {digest(film)}", '',
                *history(job, base, v), 'BEFORE PUBLISHING', *(f'  - {q}' for q in sorted({f"{r['folder']}: {r['permission']}" for r in rows})), '  - Claude has not listened to the film or watched it at normal speed', '',
                'IN THIS FOLDER', f'  {film.name}: the film', '  timeline.json: every cut, layer and effect, for rebuilding the film', '  assets.csv: each clip, song and font, where it is used and what is allowed. Opens in Excel']
        (part/'History.txt').write_text('\n'.join(text)+'\n', encoding='utf8')
        if out.exists(): out.rename(part/'old')   # made by this program before, and made again now
        (part/'old').exists() and shutil.rmtree(part/'old')
        part.rename(out)
    finally:
        shutil.rmtree(part, ignore_errors=True)
    print(out)


if __name__ == '__main__':
    try: main(*sys.argv[1:2] or [''])
    except ValueError as e: sys.exit(str(e))
