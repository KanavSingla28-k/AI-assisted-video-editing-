"""The open typefaces that came with this editor, and what each suits: python scripts/typefaces.py

typefaces.json names them and the files lie in typefaces/, each with its licence. The renderer reads the same list.
"""
import json
from runtime_paths import root

ALL = json.loads((root/'typefaces.json').read_text(encoding='utf8'))
NAMES = {'serif', 'sans', 'hindi', 'script', 'heavy', 'italic', *ALL}


def path(name): return root/'typefaces'/ALL[name]['file']


def joined(font, text=''):
    """Letters that belong together: joined scripts, and any Hindi text."""
    return font in ('hindi', 'script') or any('\u0900' <= c <= '\u097f' for c in text)


def whole(font, text=''):
    """Lines the storyboard draws in one piece, because the letters change with their neighbours."""
    return joined(font, text) or bool(ALL.get(font, {}).get('hand'))


if __name__ == '__main__':
    for n, x in ALL.items(): print(f"{n}: {x['name']}. {x['suits']}{'. Also Hindi' if x.get('hindi') else ''}")
