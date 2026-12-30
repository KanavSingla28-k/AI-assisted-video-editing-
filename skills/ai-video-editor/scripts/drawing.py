"""A frozen frame of a clip, for a stop and zoom, or to paint onto the picture.

  python scripts/drawing.py JOB CLIP SECOND NAME [--middle 0.5]   one frame of a clip, cropped to the film, as NAME-still.png

Stories use it as an overlay of kind picture. Originals are only read. A picture that was changed afterwards is refused.
"""
import argparse, json, shutil, subprocess, sys
from pathlib import Path
import card, intake
from runtime_paths import ff


def read(p): return json.loads(Path(p).read_text(encoding='utf-8-sig'))


def still(job, clip, at, name, middle=.5):
    """One frame of a clip, cropped to the film, as a picture."""
    files = card.media(job)
    if clip not in files or not files[clip][0]: raise ValueError('The clips are: '+', '.join(files))
    out = job/'drawn/out'
    out.mkdir(parents=True, exist_ok=True)
    part = out/f'{name}-still.png'
    subprocess.run([str(ff), '-v', 'error', '-y', '-ss', str(at), '-i', str(files[clip][0]), '-frames:v', '1', '-vf', f"scale=1080:1920:force_original_aspect_ratio=increase:flags=lanczos,crop=1080:1920:(iw-1080)*{middle}:(ih-1920)/2", str(part)], check=True)
    if not part.exists(): raise ValueError(f'{clip} has no picture at {at} s')
    files = read(job/'drawn/files.json')['files'] if (job/'drawn/files.json').exists() else {}
    files[part.name] = dict(sha256=intake.digest(part))
    intake.save(job/'drawn/files.json', dict(files=files))
    return files



def bundled(plan, assets, folder, job):
    """Bring the frozen frames a plan uses into the film."""
    record = job/'drawn/files.json'
    used = {l.get('file') for l in plan['decisions'].get('layout', [])}
    if not record.exists() or not used: return {}
    data, out = read(record), {}
    for n in sorted(used & set(data['files'])-set(assets)):
        src, mark = job/'drawn/out'/n, data['files'][n]['sha256']
        if not src.exists() or intake.digest(src) != mark: raise ValueError(f'{n} changed after it was taken in. Run python scripts/drawing.py again')
        if not (folder/n).exists() or intake.digest(folder/n) != mark:
            part = folder/(n+'.part')
            shutil.copyfile(src, part)
            part.replace(folder/n)
        out[n] = dict(kind='still', role='still frame', file=str(src), sha256=mark, streams=[], format={})
    return out



if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'): sys.stdout.reconfigure(encoding='utf8')
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('job', type=Path); a.add_argument('clip'); a.add_argument('second', type=float); a.add_argument('name')
    a.add_argument('--middle', type=float, default=.5)
    a = a.parse_args()
    try: print('Taken in:', ', '.join(still(a.job.resolve(), a.clip, a.second, a.name, a.middle)))
    except (ValueError, OSError, KeyError, subprocess.SubprocessError) as e: sys.exit(str(e))
