"""Bring everything the editor needs onto this computer, in the versions it was tested with.

  python scripts/install.py                    list every part: what it is for, size, source, and whether it is here. Downloads nothing
  python scripts/install.py --yes              get every part that is missing. Only after the person agreed to that list
  python scripts/install.py --yes speech       get only the named parts

Safe to run again: what is here is left alone, and an interrupted run goes on with what is still missing. One part that fails
does not stop the others. Windows may ask for permission when a program is installed, and only the person can answer that.
"""
import importlib.metadata, json, os, shutil, subprocess, sys, zipfile
from pathlib import Path
import runtime_paths as paths
from get_models import MODELS, download

CACHE = Path.home()/'.cache'
EAR, WORD = CACHE/'earshot', CACHE/'whisperx'
VOICE = 'wav2vec2_fairseq_base_ls960_asr_ls960.pth'
PUNKT = 'https://raw.githubusercontent.com/nltk/nltk_data/4f15a3d89eefe9748ec1c05be495d91289197155/packages/tokenizers/punkt_tab.zip'
PUNKT_MARK = 'e57f64187974277726a3417ca6f181ec5403676c717672eef6a748a7b20e0106'
SNAP = 'hf/models--{}/snapshots/{}/model.safetensors'
HEARING = [SNAP.format('laion--larger_clap_general', '16c8cc3159a3c8a31e8ff5ef1f66b0d9ab3667db'), SNAP.format('MIT--ast-finetuned-audioset-10-10-0.4593', 'f826b80d28226b62986cc218e5cec390b1096902')]


def run(*cmd, **k):
    print('>', ' '.join(map(str, cmd)), flush=True)
    if subprocess.run([str(c) for c in cmd], **k).returncode: raise ValueError(f'{Path(str(cmd[0])).name} stopped with an error, shown above')


def said(*cmd):
    try: return subprocess.run([str(c) for c in cmd], capture_output=True, text=True, errors='replace', timeout=60).stdout.strip()
    except (OSError, subprocess.SubprocessError): return ''


def winget(id):
    if not shutil.which('winget'): raise ValueError('winget is not on this computer. Get "App Installer" from the Microsoft Store, or install the program by hand from the address in the list')
    run('winget', 'install', '--id', id, '-e', '--source', 'winget', '--accept-package-agreements', '--accept-source-agreements', '--disable-interactivity')


def node():
    """node.exe. A program installed a moment ago is not on this window's PATH yet."""
    return next((p for p in (shutil.which('node'), paths.programs/'nodejs/node.exe') if p and Path(p).is_file()), None)


def python313():
    """The separate tools were tested with Python 3.13, and some of their packages do not exist for others."""
    if sys.version_info[:2] == (3, 13): return Path(sys.executable)
    p = said('py', '-3.13', '-c', 'import sys; print(sys.executable)')
    return next((q for q in (Path(p) if p else None, paths.user/'AppData/Local/Programs/Python/Python313/python.exe', paths.programs/'Python313/python.exe') if q and q.is_file()), None)


def ffmpeg():
    return next((p for p in (paths.ff, paths.programs/'Shotcut/ffmpeg.exe') if p and p.with_name('whisper-cli.exe').is_file()), None)


def packages():
    for line in (paths.root/'requirements.txt').read_text(encoding='utf8').split():
        name, pin = line.split('==')
        try:
            if importlib.metadata.version(name) != pin: return False
        except importlib.metadata.PackageNotFoundError: return False
    return True


def remotion():
    for name, pin in json.loads((paths.root/'package.json').read_text(encoding='utf-8-sig'))['dependencies'].items():
        p = paths.modules/name/'package.json'
        if not p.is_file() or json.loads(p.read_text(encoding='utf8'))['version'] != pin: return False
    return paths.cli.is_file()


def get_remotion():
    if not node(): raise ValueError('Node has to be installed first')
    if paths.modules != paths.home/'node_modules': raise ValueError('REEL_MODULES names a folder without the right Remotion. Correct it or remove the setting')
    paths.home.mkdir(parents=True, exist_ok=True)
    if paths.home != paths.root:
        for n in ('package.json', 'package-lock.json'): shutil.copyfile(paths.root/n, paths.home/n)
    run(Path(node()).with_name('npm.cmd'), 'ci', '--prefix', paths.home, '--no-audit', '--no-fund', env=dict(os.environ, PATH=str(Path(node()).parent)+os.pathsep+os.environ.get('PATH', '')))


def own_python(folder, listed):
    """A Python of its own for a tool with large packages, so that it cannot disturb the editor's."""
    base = python313()
    if not base: raise ValueError('Python 3.13 has to be installed first')
    py = folder/'venv/Scripts/python.exe'
    if not py.is_file(): run(base, '-m', 'venv', folder/'venv')
    run(py, '-m', 'pip', 'install', '--disable-pip-version-check', '-r', paths.root/'requirements'/listed)
    return py


def hearing():
    if os.environ.get('REEL_EARSHOT'): return Path(os.environ['REEL_EARSHOT']).is_file()
    return (EAR/'venv/Scripts/python.exe').is_file() and (EAR/'venv/Lib/site-packages/earshot').is_dir() and all((EAR/m).is_file() for m in HEARING)


def get_hearing():
    py = own_python(EAR, 'hearing.txt')
    run(py, '-I', '-c', "import sys; from earshot.doctor import fetch; r = fetch(); print(r); sys.exit(any('failed' in str(v) for v in r.values()))",
        env={k: v for k, v in os.environ.items() if k not in ('EARSHOT_OFFLINE', 'HF_HUB_OFFLINE', 'TRANSFORMERS_OFFLINE')})


def sentences():
    """Where words are lined up, the text is first split into sentences with this file. NLTK looks in both places."""
    return any((p/'tokenizers/punkt_tab/english').is_dir() for p in (WORD/'nltk', Path.home()/'nltk_data'))


def words():
    own = Path(os.environ['REEL_WHISPERX']) if os.environ.get('REEL_WHISPERX') else WORD/'venv/Scripts/python.exe'
    return own.is_file() and (os.environ.get('REEL_WHISPERX') or (WORD/'venv/Lib/site-packages/whisperx').is_dir()) and (WORD/VOICE).is_file() and sentences()


def get_words():
    own_python(WORD, 'words.txt')
    if not (WORD/VOICE).is_file(): download('https://download.pytorch.org/torchaudio/models/'+VOICE, WORD/VOICE, '488fd4f16de84438ffc945334278c1b9fb9b7159a806c1080b16111a958c945d')
    to = WORD/'nltk/tokenizers'
    if not sentences():
        to.mkdir(parents=True, exist_ok=True)
        download(PUNKT, to/'punkt_tab.zip', PUNKT_MARK)
        with zipfile.ZipFile(to/'punkt_tab.zip') as z: z.extractall(to)
        (to/'punkt_tab.zip').unlink()


def model(name):
    file, _, url, mark = MODELS[name]
    return (lambda: (paths.home/'workspace/models'/file).is_file()), (lambda: download(url, paths.home/'workspace/models'/file, mark))


# name: what for, MB on disk, where from and licence, is it here, get it. In the order they depend on each other
PARTS = dict(
    node=('runs the renderer', 100, 'nodejs.org, MIT', lambda: bool(node()) and int((said(node(), '-p', 'process.versions.node.split(".")[0]') or '0')) >= 18, lambda: winget('OpenJS.NodeJS.LTS')),
    browser=('draws the film. Chrome, only when there is no Chrome or Edge', 700, 'google.com, free', lambda: paths.chrome.is_file(), lambda: winget('Google.Chrome')),
    shotcut=('video tools (FFmpeg) and the program that writes down speech', 700, 'shotcut.org, GPL 3', lambda: bool(ffmpeg()), lambda: winget('Meltytech.Shotcut')),
    packages=('measuring pictures and sound', 300, 'pypi.org, open licences', packages, lambda: run(sys.executable, '-m', 'pip', 'install', '--disable-pip-version-check', '-r', paths.root/'requirements.txt')),
    remotion=('renders the film', 300, 'npmjs.com, free for companies of up to 3 people', remotion, get_remotion),
    cutouts=('titles and drawings behind people', 26, 'huggingface.co/Xenova/modnet, Apache 2.0', *model('cutouts')),
    speech=('captions, talking clips', 488, 'huggingface.co/ggerganov/whisper.cpp, MIT', *model('speech')),
    python313=('runs the next two', 150, 'python.org, PSF licence', lambda: bool(python313()), lambda: winget('Python.Python.3.13')),
    hearing=('Earshot: listens to sound effects and makes new ones', 2500, 'github.com/Leonxlnx/earshot, MIT, with two models from huggingface.co', hearing, get_hearing),
    words=('WhisperX: captions land exactly on the spoken word, English', 2900, 'github.com/m-bain/whisperX, BSD 2, with a model from pytorch.org', words, get_words))
CORE = ('node', 'browser', 'shotcut', 'packages', 'remotion')


def missing(): return [n for n, p in PARTS.items() if not p[3]()]


def main():
    if os.name != 'nt' or sys.maxsize < 2**32 or sys.version_info < (3, 11): sys.exit('The editor needs 64-bit Windows and Python 3.11 or newer')
    asked = [a for a in sys.argv[1:] if a != '--yes']
    if set(asked)-set(PARTS): sys.exit('Unknown part. Choose from: '+', '.join(PARTS))
    left = missing()
    if '--yes' not in sys.argv:
        for n, (what, mb, source, *_) in PARTS.items(): print(f"{'missing' if n in left else 'here   '}  {n:10} {mb:5} MB  {what}. From {source}")
        print(f"\nMissing: {len(left)} parts, about {sum(PARTS[n][1] for n in left)/1000:.1f} GB on disk. Work folder: {paths.home}" if left else '\nEverything is here.')
        if left: print('Show the person this list. After a clear yes: python scripts/install.py --yes')
        return
    todo = [n for n in PARTS if n in left and (not asked or n in asked)]
    need, free = 1.6*sum(PARTS[n][1] for n in todo)/1000, shutil.disk_usage(Path.home()).free/1e9       # downloads are unpacked beside themselves
    if need > free: sys.exit(f'About {need:.0f} GB must be free for this and {free:.0f} GB is. Make room, or name the parts to get')
    failed = {}
    for i, n in enumerate(todo, 1):
        print(f'\n[{i}/{len(todo)}] {n}: {PARTS[n][0]}, about {PARTS[n][1]} MB', flush=True)
        try:
            PARTS[n][4]()
            importlib.invalidate_caches()
            # In a new process, because programs were looked for when this one started.
            if n not in ('python313',) and subprocess.run([sys.executable, __file__, '--has', n]).returncode: raise ValueError('It was installed but cannot be found. Open a new window and run this again')
        except (ValueError, OSError, zipfile.BadZipFile) as e: failed[n] = str(e)
        print('FAILED '+failed[n] if n in failed else 'ready', flush=True)
    if failed: sys.exit('\nNot installed: '+', '.join(failed)+'. Run this again to go on with what is missing')
    print('\nDone. Now check with python scripts/setup.py, and use each tool once with python scripts/check_install.py. After a first installation of Node, start a new Claude Code session before making a film')


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'): sys.stdout.reconfigure(encoding='utf8')
    if '--has' in sys.argv: sys.exit(not PARTS[sys.argv[-1]][3]())
    main()
