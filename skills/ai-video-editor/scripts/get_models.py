"""Download the two small models by themselves. install.py gets these and everything else. Only after the person at the computer agreed.

  python scripts/get_models.py                      show what there is, and what is already here
  python scripts/get_models.py cutouts --yes        person cut-outs, 26 MB, Apache 2.0
  python scripts/get_models.py speech --yes         speech to text, 488 MB, MIT

Each file must match its published fingerprint or it is thrown away.
"""
import hashlib, sys, urllib.request
from runtime_paths import home

MODELS = dict(
    cutouts=('modnet.onnx', 25888640, 'https://huggingface.co/Xenova/modnet/resolve/main/onnx/model.onnx', '07c308cf0fc7e6e8b2065a12ed7fc07e1de8febb7dc7839d7b7f15dd66584df9'),
    speech=('ggml-small.bin', 487601967, 'https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-small.bin', '1be3a9b2063867b937e64e2ec7483364a79917e157fa98c5d94b5c1fffea987b'))


def download(url, out, mark):
    """One file, kept only when it matches its fingerprint."""
    out.parent.mkdir(parents=True, exist_ok=True)
    part, seen = out.with_name(out.name+'.part'), hashlib.sha256()
    with urllib.request.urlopen(url, timeout=60) as r, part.open('wb') as f:
        while b := r.read(1 << 20): f.write(b); seen.update(b)
    if seen.hexdigest() != mark:
        part.unlink()
        raise ValueError(f'{out.name} does not match its published fingerprint, so it was not kept')
    part.replace(out)
    print('Ready:', out)


def get(name):
    file, size, url, mark = MODELS[name]
    out = home/'workspace/models'/file
    if out.exists(): return print(file, 'is already here')
    try: download(url, out, mark)
    except (ValueError, OSError) as e: sys.exit(str(e))


if __name__ == '__main__':
    asked = [a for a in sys.argv[1:] if a in MODELS]
    if not asked or '--yes' not in sys.argv:
        for n, (file, size, url, _) in MODELS.items(): print(f"{n}: {file}, {size/1e6:.0f} MB, {'here' if (home/'workspace/models'/file).exists() else 'not here'}, from {url}")
    else:
        for n in asked: get(n)
