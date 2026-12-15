"""A web page on the player's PC with every environment texture of the game, to pick from for materials.json."""
import html
import io
import os
import re
import struct

from PIL import Image

import setup_game
import textures
from pakfile import PakReader
from paths import DATA_DIR

# colour textures only: the others are masks, relief and gloss maps
_NOT_COLOUR = re.compile(r'_(N|NM|NRM|Normal|SGMH|M|S|G|E|R|H|RH|SPEC|AO|PBR|\w*[Mm]ask\w*|[Cc]olorma\w*)$')

_PAGE = '''<!doctype html><meta charset="utf-8"><title>PWND textures</title>
<style>body{background:#161220;color:#ddd;font:14px "Segoe UI",sans-serif;margin:20px}
input{font-size:16px;padding:6px 10px;width:320px;background:#2a2140;color:#fff;border:1px solid #2bd9c5}
#g{display:grid;grid-template-columns:repeat(auto-fill,minmax(200px,1fr));gap:14px;margin-top:16px}
figure{margin:0;cursor:pointer}img{width:100%;aspect-ratio:1;object-fit:cover;display:block}
figcaption{font-size:12px;overflow-wrap:anywhere;padding-top:4px}</style>
<h1>PWND textures</h1><p>Click a texture to copy its name, then paste it into <code>textures/materials.json</code>.
Grey ones are meant to be tinted.</p><input id="q" placeholder="Search: concrete, panel, rock..."> <span id="m"></span>
<div id="g">%s</div><script>
q.oninput=()=>{for(const f of g.children)f.hidden=!f.title.toLowerCase().includes(q.value.toLowerCase())};
g.onclick=e=>{const f=e.target.closest("figure");if(!f)return;const t=document.createElement("textarea");t.value=f.title;
document.body.append(t);t.select();document.execCommand("copy");t.remove();m.textContent="Copied "+f.title}</script>'''


def _largest_mip(pak, name):
    """PIL image of a texture whose large mips are in .ubulk, or None for formats we don't read."""
    uexp = pak.read(name + '.uexp')
    m = re.search(rb'PF_(DXT1|DXT5)\0', uexp)
    if not m:
        return None
    w, h = struct.unpack_from('<ii', uexp, m.start() - 16)
    size = (w // 4) * (h // 4) * (8 if m[1] == b'DXT1' else 16)
    data = pak.read(name + '.ubulk')[:size]
    if not 64 <= w <= 8192 or not 64 <= h <= 8192 or len(data) < size:
        return None
    return Image.open(io.BytesIO(textures.dds_header(m[1], w, h, size) + data)).convert('RGB')


def make_catalogue():
    pak = PakReader(os.path.join(setup_game.find_game(), setup_game.GAME_PAK))
    folder = os.path.join(DATA_DIR, 'game-textures')
    os.makedirs(folder, exist_ok=True)
    items, start = [], textures.CONTENT + textures.ENV
    for entry in sorted(pak.entries):
        name = entry[:-6]
        if not (entry.startswith(start) and entry.endswith('.ubulk') and '/TX/' in entry) or _NOT_COLOUR.search(name):
            continue
        img = _largest_mip(pak, name)
        if img is None:
            continue
        short, file = name[len(start):], f'{len(items):04d}.jpg'
        img.resize((256, 256), Image.LANCZOS).save(os.path.join(folder, file), quality=85)
        items.append(f'<figure title="{html.escape(short)}"><img loading="lazy" src="{file}">'
                     f'<figcaption>{html.escape(short)}</figcaption></figure>')
    path = os.path.join(folder, 'index.html')
    with open(path, 'w', encoding='utf-8') as f:
        f.write(_PAGE.replace('%s', ''.join(items)))
    return path, len(items)
