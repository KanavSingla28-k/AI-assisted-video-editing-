"""Turn phone media into dependable working copies. Originals are only ever read.

Video becomes upright, constant frame rate, 8-bit BT.709 H.264. HEIC becomes JPEG.
Files that are already dependable are copied unchanged. Results are cached by content.
"""
import argparse, hashlib, json, shutil, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction
from pathlib import Path
from runtime_paths import home, root, ff, probe

VERSION = 1
STILLS = {'.jpg', '.jpeg', '.png', '.webp'}
HEIC = {'.heic', '.heif'}
VIDEO = {'.mp4', '.mov', '.webm', '.mkv'}
AUDIO = {'.mp3', '.wav', '.m4a'}
HDR = {'arib-std-b67', 'smpte2084'}
store = home/'workspace/intake'
registry = home/'workspace/protected-sources.json'


class NoMedia(ValueError):
    pass


def digest(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def save(p, data):
    temp = p.with_suffix('.tmp')
    temp.write_text(json.dumps(data, indent=2), encoding='utf8')
    temp.replace(p)


def ffprobe(p, *args):
    return subprocess.run([str(probe), '-v', 'error', *args, str(p)], capture_output=True, text=True, check=True).stdout


def describe(p):
    """Facts that decide whether a video needs converting."""
    d = json.loads(ffprobe(p, '-show_streams', '-show_format', '-of', 'json'))
    v = next((s for s in d['streams'] if s['codec_type'] == 'video' and not s.get('disposition', {}).get('attached_pic')), None)
    if not v:
        raise ValueError('No video stream: '+p.name)
    rows = ffprobe(p, '-select_streams', str(v['index']), '-show_entries', 'packet=pts_time', '-of', 'csv=p=0').split()
    times = sorted(float(x.split(',')[0]) for x in rows if x[0].isdigit())
    if not times:
        raise ValueError('No video frames: '+p.name)
    gaps = [b-a for a, b in zip(times, times[1:])] or [1/30]
    mid = sorted(gaps)[len(gaps)//2]
    rotation = next((int(s['rotation']) for s in v.get('side_data_list', []) if 'rotation' in s), 0)
    # Phones may hold the last frame longer than the others, so prefer the stated stream length.
    seconds = max(float(v.get('duration') or 0), times[-1]-times[0]+mid)
    return dict(codec=v['codec_name'], size=[v['width'], v['height']], rotation=rotation, pixels=v['pix_fmt'],
                transfer=v.get('color_transfer'), nominalFps=round(float(Fraction(v['r_frame_rate'])), 3),
                realFps=round(len(times)/seconds, 2), longestGap=round(max(gaps), 4),
                uneven=any(abs(g-mid) > mid*.25 for g in gaps), seconds=round(seconds, 3),
                audio=any(s['codec_type'] == 'audio' for s in d['streams']))


def reasons(m):
    out = []
    if m['codec'] != 'h264': out.append('codec '+m['codec'])
    if m['rotation'] % 360: out.append(f"rotated {m['rotation']}")
    if m['uneven']: out.append('uneven frame rate')
    if m['transfer'] in HDR: out.append('HDR colour')
    if m['pixels'] not in ('yuv420p', 'yuvj420p'): out.append('pixel format '+m['pixels'])
    return out


def encoder():
    test = [str(ff), '-v', 'error', '-f', 'lavfi', '-i', 'color=size=256x256:rate=30:duration=0.1', '-c:v', 'h264_nvenc', '-f', 'null', '-']
    if subprocess.run(test, capture_output=True).returncode == 0:
        return ['-c:v', 'h264_nvenc', '-preset', 'p5', '-rc', 'vbr', '-cq', '19', '-b:v', '0']
    return ['-c:v', 'libx264', '-preset', 'veryfast', '-crf', '17']


def convert(src, out, m, codec):
    fps = 60 if m['nominalFps'] >= 50 else 30
    chain = []
    if m['transfer'] in HDR:
        chain += ['zscale=t=linear:npl=203', 'format=gbrpf32le', 'zscale=p=bt709', 'tonemap=hable:desat=0', 'zscale=t=bt709:m=bt709:r=tv']
    chain += ['scale=trunc(iw/2)*2:trunc(ih/2)*2', 'format=yuv420p']
    cmd = [str(ff), '-v', 'error', '-n', '-i', str(src), '-map', '0:v:0', '-map', '0:a:0?', '-map_metadata', '-1',
           '-vf', ','.join(chain), '-fps_mode', 'cfr', '-r', str(fps), *codec, '-g', '15', '-pix_fmt', 'yuv420p',
           '-color_primaries', 'bt709', '-color_trc', 'bt709', '-colorspace', 'bt709',
           '-af', 'aresample=48000:async=1:first_pts=0', '-ac', '2', '-c:a', 'aac', '-b:a', '192k', '-movflags', '+faststart', str(out)]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
    if r.returncode:
        raise ValueError(f'Cannot convert {src.name}: {r.stderr[-300:]}')
    after = describe(out)
    if reasons(after):
        raise ValueError(f'Working copy still needs work: {src.name} {reasons(after)}')
    if abs(after['seconds']-m['seconds']) > 2/fps+.001:
        raise ValueError(f"Length changed: {src.name} {m['seconds']} to {after['seconds']}")
    return after


def protect(source):
    """Remember source folders so the media guard can refuse shell changes to them."""
    registry.parent.mkdir(parents=True, exist_ok=True)
    known = json.loads(registry.read_text(encoding='utf8')) if registry.exists() else []
    if str(source) not in known:
        save(registry, sorted(known+[str(source)]))


def prepare(raw, jobs=3):
    """Return (folder to edit from, report). The folder is raw itself when nothing needs converting."""
    raw = Path(raw).resolve()
    every = sorted(p for p in (raw.rglob('*') if raw.is_dir() else [raw]) if p.is_file())
    files = [p for p in every if p.suffix.lower() in STILLS | HEIC | VIDEO | AUDIO]
    if not files:
        raise NoMedia('No supported media in '+str(raw))
    if not raw.is_relative_to(root):
        protect(raw)

    def look(p):
        try:
            return describe(p) if p.suffix.lower() in VIDEO else None
        except (subprocess.CalledProcessError, ValueError) as e:
            return dict(error=str(e)[:200])
    with ThreadPoolExecutor(4) as pool:
        hashes = dict(zip(files, pool.map(digest, files)))
        facts = dict(zip(files, pool.map(look, files)))
    bad = [p.name for p in files if facts[p] and 'error' in facts[p]]
    if bad:
        raise ValueError('Unreadable video: '+', '.join(bad))
    todo = {p: ['HEIC photo'] if p.suffix.lower() in HEIC else reasons(facts[p]) if facts[p] else [] for p in files}
    skipped = [p.name for p in every if p not in hashes]
    if not any(todo.values()):
        return raw, dict(converted=0, files=len(files), skipped=skipped)

    key = hashlib.sha256(json.dumps([VERSION, [(p.relative_to(raw).as_posix(), hashes[p]) for p in files]]).encode()).hexdigest()[:16]
    home = store/key
    media, report, part = home/'media', home/'intake.json', home/'partial'
    if report.exists():
        saved = json.loads(report.read_text(encoding='utf8'))
        if all((media/f['working']).is_file() and digest(media/f['working']) == f['workingSha256'] for f in saved['media']):
            return media, saved
    if part.exists():
        shutil.rmtree(part)  # only ever this tool's own unfinished output
    part.mkdir(parents=True)
    names, used = {}, set()
    for p in files:
        end = p.suffix
        if todo[p]:
            end = '.jpg' if p.suffix.lower() in HEIC else '.mp4'
        name = p.stem+end
        if name.lower() in used:
            name = f'{p.stem}-{hashes[p][:8]}{end}'
        used.add(name.lower())
        names[p] = name
    codec = encoder() if any(todo[p] and p.suffix.lower() in VIDEO for p in files) else []

    def work(p):
        out, m, after = part/names[p], facts[p], None
        if not todo[p]:
            shutil.copyfile(p, out)
        elif p.suffix.lower() in HEIC:
            from PIL import Image
            tmp = part/(names[p]+'.tmp.png')
            r = subprocess.run([str(ff), '-v', 'error', '-n', '-i', str(p), '-frames:v', '1', str(tmp)], capture_output=True, text=True)
            if r.returncode:
                raise ValueError(f'Cannot read {p.name}: {r.stderr[-200:]}')
            with Image.open(tmp) as im:
                im.convert('RGB').save(out, quality=95, subsampling=0)
            tmp.unlink()
        else:
            after = convert(p, out, m, codec)
        if digest(p) != hashes[p]:
            raise ValueError('Source changed while reading: '+p.name)
        return dict(source=str(p), sourceSha256=hashes[p], working=names[p], workingSha256=digest(out), changes=todo[p], before=m, after=after)
    with ThreadPoolExecutor(jobs) as pool:
        done = list(pool.map(work, files))
    if media.exists():
        shutil.rmtree(media)  # damaged copies, regenerated above
    part.replace(media)
    data = dict(version=VERSION, raw=str(raw), converted=sum(bool(t) for t in todo.values()), files=len(files), skipped=skipped, encoder=codec, media=done)
    save(report, data)
    return media, data


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('raw', type=Path)
    try:
        folder, info = prepare(ap.parse_args().raw)
    except (ValueError, subprocess.SubprocessError, OSError) as e:
        sys.exit(str(e))
    print(folder)
    print(info['converted'], 'of', info['files'], 'converted. Not media:', info['skipped'] or 'none')
