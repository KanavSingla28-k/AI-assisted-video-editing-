"""What the project keeps on this computer, and what could be cleared. Clearing needs the creator's own words.

  python scripts/storage.py                                   measure and list. Changes nothing
  python scripts/storage.py --clear 2 5 --words "..."         send those numbered items to the Recycle Bin

Original footage and finished films are never on the list. Neither is anything an approved film was made from, or a
version still waiting for the creator. Space comes back only when the creator empties the Recycle Bin.
"""
import argparse, ctypes, json, os, sys, time
from ctypes import wintypes
from pathlib import Path
from edit import digest, home, jobs, load, require, root, save

reviews, listed = home/'workspace/reviews', home/'workspace/storage.json'
WHY = dict(tests='Tests made with the bundled sample clips. Can be made again',
           parts='Finished sections kept to make changes faster. They are drawn again when needed',
           leftovers='Browser folders and unfinished pieces left by stopped or finished renders',
           doubles='Second copies of full-size films that are kept elsewhere',
           tries='Earlier versions and tests with your own footage that you did not approve as a film. Cannot be made again exactly')


def measure(p):
    files = [p] if p.is_file() else [f for f in p.rglob('*') if f.is_file()]
    return sum(f.stat().st_size for f in files), len(files)


def same(a, b):
    """A copy counts as a copy only when every byte matches."""
    return b.is_file() and a.stat().st_size == b.stat().st_size and digest(a) == digest(b)


def linked(p):
    return any(os.path.isjunction(q) or q.is_symlink() for q in [p, *(p.rglob('*') if p.is_dir() else [])])


def keepers():
    """Jobs behind an approved film, their earlier versions, and whatever the creator has yet to answer."""
    keep, state = set(), {s.parent: load(s) for s in jobs.glob('*/v*/state.json')}
    parent = {j: Path(load(j/'revision.json')['parent']) for j in state if (j/'revision.json').exists()}
    accepted = {load(h)['versions']['v001']['preview'] for h in reviews.glob('*/history.json') if any(v.get('accepted') for v in load(h)['versions'].values())}
    for j, s in state.items():
        ok = load(j/'approvals.json') if (j/'approvals.json').exists() else {}
        waiting = s.get('status') == 'awaiting_storyboard_approval' and not any((j/'plan.json').exists() and k != j and (k/'plan.json').exists() and state[k].get('planHash') == s.get('planHash') and k.stat().st_mtime > j.stat().st_mtime for k in state)
        if ok.get('preview') or s.get('encoded') in accepted or waiting or s.get('status') == 'running': keep.add(j)
    for j in list(keep):
        while j in parent:
            j = parent[j]
            keep.add(j)
    return keep, state


def items():
    keep, state = keepers()
    out = []
    add = lambda kind, p, note: out.append(dict(kind=kind, path=str(p), note=note))
    for j, s in sorted(state.items()):
        if j in keep: continue
        media = load(j/'media.json') if (j/'media.json').exists() else []
        own = [m for m in media if not {'video editing automation', root.name} & set(Path(m['file']).parts) or 'samples' not in Path(m['file']).parts]   # the project had another name before
        add('tries' if own or not media else 'tests', j.parent, load(j/'brief.json')['request'].strip().split('\n')[0][:70] if (j/'brief.json').exists() else 'unknown')
    gone = {x['path'] for x in out}
    for base in [*(j for j in state if str(j.parent) not in gone), *reviews.glob('*/v*'), *reviews.glob('*/masters/*'), home/'output']:
        for p in base.iterdir() if base.is_dir() else []:
            if p.is_dir() and p.name.startswith(('puppeteer_dev_chrome_profile', 'remotion-webpack-bundle', 'react-motion', 'parts-')): add('leftovers', p, p.name[:40])
            elif base.parent.name == 'masters' and p.suffix == '.mp4' and p.name != 'master.mp4' and same(p, base/'master.mp4'): add('doubles', p, 'copy of '+base.parents[1].name+' '+base.name)
    for p in reviews.glob('*/pending-*'): add('leftovers', p, 'unfinished change in '+p.parent.name)
    parts = home/'workspace/sections'
    if parts.is_dir(): add('parts', parts, 'all sections')
    return out


def groups():
    """One number for each kind, so the creator can answer in a few words. Their own footage is listed job by job."""
    found, out = items(), []
    for kind in WHY:
        same = [x for x in found if x['kind'] == kind and not linked(Path(x['path']))]
        for pack in ([[x] for x in same] if kind == 'tries' else [same] if same else []):
            sizes = [measure(Path(x['path'])) for x in pack]
            out.append(dict(kind=kind, note=pack[0]['note'] if kind == 'tries' else WHY[kind], paths=[dict(path=x['path'], bytes=b, files=n) for x, (b, n) in zip(pack, sizes)], bytes=sum(b for b, _ in sizes)))
    return [dict(number=i, **g) for i, g in enumerate(out, 1)]


def safe(p):
    """Only things this project made, below the folders where it works."""
    p = Path(p).resolve()
    inside = [jobs.resolve(), reviews.resolve(), (home/'workspace/sections').resolve(), (home/'output').resolve()]
    guarded = [Path(x).resolve() for x in load(home/'workspace/protected-sources.json')] if (home/'workspace/protected-sources.json').exists() else []
    return any(p.is_relative_to(q) and (p != q or q.name == 'sections') for q in inside) and not any(p.is_relative_to(g) or g.is_relative_to(p) for g in guarded) and not linked(p)


def recycle(paths):
    class Op(ctypes.Structure):
        _fields_ = [('hwnd', wintypes.HWND), ('func', wintypes.UINT), ('source', wintypes.LPCWSTR), ('target', wintypes.LPCWSTR), ('flags', ctypes.c_ushort), ('aborted', wintypes.BOOL), ('names', ctypes.c_void_p), ('title', wintypes.LPCWSTR)]
    # Undo allowed, no questions, no progress window, but do ask if Windows would delete for good.
    names = ctypes.create_unicode_buffer('\0'.join(map(str, paths))+'\0')
    op = Op(None, 3, ctypes.cast(names, wintypes.LPCWSTR), None, 0x40 | 0x10 | 0x4 | 0x400 | 0x4000, False, None, None)
    code = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    require(not code and not op.aborted, f'Windows could not move everything to the Recycle Bin (code {code})')


def clear(numbers, words):
    require(words.strip(), 'Quote the creator\'s words with --words')
    require(listed.exists() and time.time()-listed.stat().st_mtime < 7*86400, 'Show the creator a fresh list first')
    seen = {g['number']: g for g in load(listed)['groups']}
    require(set(numbers) <= set(seen), 'That number is not on the list the creator saw')
    now = {x['path'] for x in items()}
    todo = [x for n in numbers for x in seen[n]['paths']]
    for x in todo:
        p = Path(x['path'])
        require(p.exists() and x['path'] in now, f'{p.name} is no longer clearable. Make a new list')
        require(safe(p), f'{p.name} is protected')
        require(measure(p) == (x['bytes'], x['files']), f'{p.name} changed since the list was shown. Make a new list')
    left = []
    for x in todo:
        # One at a time, so one refusal by Windows neither stops nor hides the rest.
        why = ''
        try: recycle([x['path']])
        except ValueError as e: why = str(e)
        if Path(x['path']).exists(): left.append(f"{x['path']}: {why or 'still there'}")
        else:
            with (home/'workspace/storage-log.jsonl').open('a', encoding='utf8') as f: f.write(json.dumps(dict(time=time.strftime('%Y-%m-%d %H:%M'), words=words, **x))+'\n')
    listed.unlink()
    require(not left, f'{len(todo)-len(left)} of {len(todo)} moved. Not moved:\n'+'\n'.join(left))
    return sum(x['bytes'] for x in todo)


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('--clear', nargs='+', type=int)
    a.add_argument('--words', default='')
    a = a.parse_args()
    mb = lambda n: f'{n/1e6:7,.0f} MB'
    if a.clear: return print('In the Recycle Bin:', mb(clear(a.clear, a.words)).strip())
    found = groups()
    save(listed, dict(made=time.strftime('%Y-%m-%d %H:%M'), groups=found))
    for name, p in (('Working copies of your footage', 'workspace/intake'), ('Films in progress and tests', 'workspace/jobs'), ('Reviews and full-size masters', 'workspace/reviews'), ('Finished sections', 'workspace/sections'), ('Finished films and samples', 'output')):
        print(mb(measure(home/p)[0]) if (home/p).exists() else mb(0), name)
    print('\nCould be cleared, if the creator agrees:')
    for g in found: print(f"{g['number']:3} {mb(g['bytes'])}  {len(g['paths'])} item(s)  {'Yours, not approved: ' if g['kind'] == 'tries' else ''}{g['note']}")
    print(mb(sum(g['bytes'] for g in found)), 'in all')


if __name__ == '__main__':
    try: main()
    except ValueError as e: sys.exit(str(e))
