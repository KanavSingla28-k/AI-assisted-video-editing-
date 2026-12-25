"""Resolve existing dependencies without network access or changes to PATH."""
from pathlib import Path
import os, shutil
root=Path(__file__).resolve().parents[1]
# Everything private lives in home: clips, jobs, films, models. In a development folder that is the folder itself.
# As an installed skill it is a separate folder, so an update of the skill never touches anybody's work.
home=Path(os.environ['REEL_HOME']).expanduser().resolve() if os.environ.get('REEL_HOME') else root if (root/'workspace').is_dir() else Path.home()/'AI Video Editor'
if home!=root:(home/'workspace').mkdir(parents=True,exist_ok=True)
def choose(key,paths,marker=''):
    if os.environ.get(key):return Path(os.environ[key]).expanduser().resolve()
    return next((p for p in paths if p and (p/marker).is_file()),paths[-1] if marker.startswith('@') else paths[0])
programs=Path(os.getenv('ProgramFiles','C:/Program Files'))
user=Path.home()
modules=choose('REEL_MODULES',[root/'node_modules',home/'node_modules'],'@remotion/cli/remotion-cli.js')
cli=modules/'@remotion/cli/remotion-cli.js'
chrome=choose('REEL_BROWSER',[programs/'Google/Chrome/Application/chrome.exe',user/'AppData/Local/Google/Chrome/Application/chrome.exe',Path(os.getenv('ProgramFiles(x86)','C:/Program Files (x86)'))/'Microsoft/Edge/Application/msedge.exe'])
ff=choose('REEL_FFMPEG',[programs/'Shotcut/ffmpeg.exe',Path(shutil.which('ffmpeg.exe')) if shutil.which('ffmpeg.exe') else None])
probe=ff.with_name('ffprobe.exe')
bin_dir=modules/'@remotion/compositor-win32-x64-msvc'
fonts=choose('REEL_FONTS',[root/'public/fonts',Path(os.getenv('WINDIR','C:/Windows'))/'Fonts'],'georgia.ttf')
