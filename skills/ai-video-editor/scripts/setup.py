"""Check that this computer has what the editor needs. Installs nothing and uses no network.

  python scripts/setup.py --prepare    first make the private work folder
  python scripts/setup.py              then check
"""
from pathlib import Path
from importlib.metadata import version
import sys, os, json, subprocess, shutil
import runtime_paths as paths

def main():
    os.chdir(paths.root)
    if '--paths' in sys.argv:
        print(json.dumps(dict(modules=str(paths.modules),chrome=str(paths.chrome))))
        return
    if '--prepare' in sys.argv:
        for name in ['workspace/models','output','input/raw']:(paths.home/name).mkdir(parents=True,exist_ok=True)
        if paths.home!=paths.root:
            for name in ['package.json','package-lock.json']:shutil.copyfile(paths.root/name,paths.home/name)
        notes=paths.home/'ASSETS.md'
        if not notes.exists():notes.write_text('# Assets and permissions\n\nAdd a line before any song, sound, font or footage is used in a film that leaves this computer.\n\n| Asset | Source | Permission |\n|---|---|---|\n',encoding='utf8')
        print('Work folder ready:',paths.home)
    errors=[]
    def test(name,call):
        try:print('PASS',name,call())
        except Exception as e:errors.append(name);print('FAIL',name,str(e)[:350])
    def check(ok,value):
        if not ok:raise ValueError(value)
        return value
    def output(*cmd):
        return subprocess.check_output(cmd,text=True,errors='replace',stderr=subprocess.STDOUT,timeout=25)
    test('Windows x64 and Python 3.11+',lambda:check(os.name=='nt' and sys.maxsize>2**32 and sys.version_info>=(3,11),sys.version))
    for dep in [l.split('==')[0] for l in Path('requirements.txt').read_text(encoding='utf8').splitlines() if l.strip()]:test(dep,lambda:version(dep))
    test('Node',lambda:check(int(output('node','-p','process.versions.node.split(".")[0]'))>=18,output('node','-v').strip()))
    for name,pin in json.loads(Path('package.json').read_text(encoding='utf-8-sig'))['dependencies'].items():
        test(name,lambda:check(json.loads((paths.modules/name/'package.json').read_text(encoding='utf8'))['version']==pin,f'{name} needs {pin}'))
    test('Full FFmpeg',lambda:check('libx264' in output(paths.ff,'-hide_banner','-encoders') and 'framehash' in output(paths.ff,'-hide_banner','-formats'),paths.ff))
    test('FFprobe',lambda:output(paths.probe,'-version').splitlines()[0])
    test('Core',lambda:__import__('edit').check())
    print('Remotion directory',paths.modules)
    print('Browser',paths.chrome)
    print('Local fonts',paths.fonts)
    if errors:sys.exit('Unresolved prerequisites: '+', '.join(errors)+'. List what is missing with python scripts/install.py')
    import install
    names=dict(cutouts='titles behind people',speech='captions and talking clips',hearing='sound effects that were listened to, and new ones',words='captions exactly on the spoken word')
    left=[n for n in names if not install.PARTS[n][3]()]
    if not install.ffmpeg():left.append('shotcut');names['shotcut']='captions and talking clips (its speech program)'
    for n in names:print('MISSING' if n in left else 'PASS',n+':',names[n])
    office=Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts/SCRIPTBL.TTF'
    print('PASS calligraphy font' if office.is_file() else 'NOTE The calligraphy font comes only with Microsoft Office. Without it the serif font is used')
    if left:print('Films can be made, but not with everything. Missing: '+', '.join(left)+'. See python scripts/install.py')
    else:print('Ready, with every part.')
    print('Work folder:',paths.home)
if __name__=='__main__':main()
