"""Claude Code PreToolUse protection for source media, project media and job evidence.

Covers Write and Edit, plus common delete, move and overwrite commands in Bash and PowerShell.
This is a safeguard against mistakes, not a sandbox: a script can still change files.
"""
import json, os, re, sys
from pathlib import Path
from runtime_paths import home as root   # the private work folder is what needs protecting
MEDIA = '.mp4 .mov .webm .mkv .mp3 .wav .m4a .jpg .jpeg .png .webp .heic .heif .ttf'.split()
REMOVE = set('rm rmdir rd del erase unlink shred truncate mv move move-item mi ren rename rename-item rni remove-item ri '
             'set-content clear-content clc out-file add-content tee tee-object'.split())
COPY = set('cp copy copy-item cpi install robocopy xcopy'.split())
BREAK = {';', '&&', '||', '|', '&', '\n', '(', ')', '{', '}'}
TOKEN = re.compile(r'"[^"]*"|\'[^\']*\'|&&|\|\||\d?>>?&?|[;|&\n(){}]|[^\s;|&>"\'(){}]+')
FOLDERS = ('public', 'input', 'output', 'workspace/reviews', 'workspace/intake')


def sources():
    try:
        return [Path(p) for p in json.loads((root/'workspace/protected-sources.json').read_text(encoding='utf8'))]
    except (OSError, ValueError):
        return []


def owned(p):
    """Protected because of where it is."""
    if any(p.is_relative_to(z) for z in [*sources(), *[root/d for d in FOLDERS]]):
        return True
    if p == root/'workspace/preferences.json':
        return True
    if p.is_relative_to(root/'workspace/creators') and p.name != 'draft.json':
        return True     # a profile changes only through scripts/creator.py, which keeps the evidence and every version
    return p.is_relative_to(root/'workspace/jobs') and p.name not in ('plan.json', 'creative-review.json')


def contains(p):
    """True when removing p would take a protected folder with it."""
    return any(z.is_relative_to(p) for z in [*sources(), *[root/d for d in FOLDERS], root/'workspace/jobs', root/'workspace/creators'])


def locate(token, cwd):
    t = token.strip('"\'').rstrip(',')
    t = re.sub(r'\$env:(\w+)', lambda m: os.environ.get(m[1], m[0]), t, flags=re.I)
    t = os.path.expanduser(os.path.expandvars(t))
    t = re.sub(r'^/([a-zA-Z])(?=/|$)', lambda m: m[1]+':/', t)
    t = re.split(r'[*?\[]', t)[0] or '.'
    try:
        return (cwd/t).resolve()
    except (OSError, ValueError):
        return None


def shell(command, cwd):
    """The protected path a command would change, or None."""
    group, groups = [], []
    for t in TOKEN.findall(command)+['\n']:
        if t in BREAK:
            groups.append(group)
            group = []
        else:
            group.append(t)
    for g in groups:
        for i, t in enumerate(g[:-1]):
            if re.fullmatch(r'\d?>>?', t):
                p = locate(g[i+1], cwd)
                if p and owned(p):
                    return p
        names = [re.split(r'[\\/]', t.strip('"\'').lower())[-1].removesuffix('.exe') for t in g]
        if len(g) > 1 and names[0] in ('cd', 'set-location', 'sl', 'pushd'):
            cwd = locate(g[-1], cwd) or cwd
            continue
        hit = next((i for i, n in enumerate(names) if n in REMOVE), None)
        targets = g[hit+1:] if hit is not None else []
        if 'find' in names and ('-delete' in names or hit is not None):
            targets = g[names.index('find')+1:]
        for t in targets:
            if t.startswith('-') or re.fullmatch(r'/[a-zA-Z]', t):
                continue
            p = locate(t, cwd)
            if p and (owned(p) or contains(p)):
                return p
        copy = next((i for i, n in enumerate(names) if n in COPY), None)
        if copy is not None:
            args = [t for t in g[copy+1:] if not re.match(r'-|/[a-zA-Z]+(:|$)', t)]
            for t in (args[1:2] if names[copy] == 'robocopy' else args[-1:]):
                p = locate(t, cwd)
                if p and owned(p):
                    return p
        if 'ffmpeg' in names and len(g) > 1:
            p = locate(g[-1], cwd)
            if p and any(p.is_relative_to(s) for s in sources()):
                return p
    return None


def renders(command):
    """A render started by hand would skip the creator's storyboard and preview approvals."""
    for line in re.split(r'[;|&\n]+', command):
        t = [x.strip('"\'').lower() for x in TOKEN.findall(line)]
        runner = t and re.split(r'[\\/]', t[0])[-1].removesuffix('.exe').removesuffix('.cmd')
        if runner in ('node', 'npx', 'npm', 'remotion') and 'render' in t and any('remotion' in x for x in t):
            return True
        if any(x.endswith('render-timeline.ps1') for x in t) and (runner in ('powershell', 'pwsh') or runner.endswith('render-timeline.ps1')):
            return True
    return False


def protected(event):
    data = event.get('tool_input', {})
    cwd = Path(event.get('cwd') or root)
    if data.get('command'):
        return renders(data['command']) or shell(data['command'], cwd) is not None
    value = data.get('file_path')
    if not value:
        return False
    p = (cwd/value).resolve()
    return p.suffix.lower() in MEDIA or owned(p)


if __name__ == '__main__':
    if protected(json.load(sys.stdin)):
        print('Protected source media or controller-owned evidence, or a render outside the approval steps. Work on a copy, write decisions to plan.json and render through scripts/edit.py.', file=sys.stderr)
        sys.exit(2)
