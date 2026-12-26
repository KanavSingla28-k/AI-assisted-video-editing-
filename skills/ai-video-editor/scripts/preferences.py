"""Local opt-in defaults. Never infer them from a revision. Each client has their own, and never sees the creator's."""
import json,msvcrt,re
from pathlib import Path
from runtime_paths import home
file=home/'workspace/preferences.json'
KEYS=('font','fontSize','musicVolume','flavour')
def everything():
    return json.loads(file.read_text(encoding='utf8')) if file.exists() else {}
def preferences(client=None):
    d=everything()
    others=d.pop('clients',{})
    return others.get(named(client),{}) if client else d
def named(client):
    n=' '.join(client.split()).lower()
    if not re.fullmatch(r'[\w][\w .&-]{0,59}',n):raise ValueError('Use a plain client name')
    return n
def remember(key,value,approved,client=None):
    # value None forgets one choice. key None with value None forgets everything for that client, or for the creator.
    if not approved:raise ValueError('Explicit approval required')
    if key is None and value is not None:raise ValueError('Name a preference')
    if key is None:key=''
    elif key not in KEYS:raise ValueError('Unknown preference. Choose from '+', '.join(KEYS))
    if value is not None:
        if key=='font':
            if value not in ('serif','sans','hindi','script','heavy','italic'):raise ValueError('Unknown font')
        elif key=='flavour':
            # A look agreed on for one film: colour, pace, words and joins, with the words that asked for it.
            if not isinstance(value,dict) or not value.get('source',{}).get('said') or not set(value)-{'source'} or set(value)-{'source','colour','pace','words','joins'}:raise ValueError('Invalid look')
        elif type(value) not in (int,float) or not (0<=value<=1 if key=='musicVolume' else 1<=value<=500):
            raise ValueError('Invalid preference')
    file.parent.mkdir(exist_ok=True,parents=True)
    with file.with_suffix('.lock').open('a+b') as lock:
        msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        d=everything()
        mine=d.setdefault('clients',{}).setdefault(named(client),{}) if client else d
        if value is None:
            for k in [key] if key else [k for k in mine if k!='clients']:mine.pop(k,None)
        else:mine[key]=value
        d['clients']={n:v for n,v in d.get('clients',{}).items() if v}
        if not d['clients']:del d['clients']
        temp=file.with_suffix('.tmp')
        temp.write_text(json.dumps(d,indent=2),encoding='utf8')
        temp.replace(file)
        return preferences(client)
def apply_defaults(decisions,prefs):
    for l in decisions['type']:
        for key in ('font','fontSize'):
            if key in prefs:l.setdefault(key,prefs[key])
    for l in decisions['mix']:
        if 'musicVolume' in prefs and l['file'].lower().endswith('.mp3') and 'volume' not in l.get('keyframes',{}):
            l.setdefault('volume',prefs['musicVolume'])
