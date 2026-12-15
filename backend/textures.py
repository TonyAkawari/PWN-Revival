"""Build the mod paks for the 11 unfinished maps out of the player's own game files and the images in textures/.

The unfinished maps paint everything with a checkerboard. Two things replace it:
  panel_pak   the checkerboard itself (two engine textures) becomes metal panels. Surfaces without their own
              material use it.
  real_pak    the 8 coloured checker materials, WackyFactory01/Mat/Mat_Basic_Tile<Colour>, become instances of
              the game's textured master material, each with its own new colour + normal texture.
Textures keep the size and format of the files they are cloned from, so every offset inside stays valid.
"""
import io
import os
import struct

from PIL import Image

from paths import TEXTURE_DIR
from uepkg import Package

GRID = 'Engine/Content/EngineMaterials/T_Default_Material_Grid_'
FACTORY = 'PWND/Content/Environments/WackyFactory01/'
GAME_FACTORY = '/Game/Environments/WackyFactory01/'
TEMPLATE = 'MI/Mat_Basic_TileDarkGrey'
TINT_OFFSET = 774                        # Tint value inside the template material's .uexp

# colour -> (5-letter code for the new texture names, tint multiplied over the texture)
COLOURS = {
    'Gray': ('PRgry', (0.78, 0.78, 0.80)),
    'DarkGray': ('PRdgy', (0.55, 0.55, 0.58)),
    'Red': ('PRred', (1.00, 0.80, 0.78)),
    'Green': ('PRgrn', (0.72, 1.00, 0.72)),
    'Blue': ('PRblu', (0.72, 0.82, 1.00)),
    'Orange': ('PRorn', (1.00, 0.88, 0.70)),
    'Purple': ('PRprp', (0.88, 0.72, 1.00)),
    'Yellow': ('PRylw', (1.00, 0.95, 0.62)),
}


def image_path(name):
    for ext in ('png', 'jpg', 'jpeg'):
        p = os.path.join(TEXTURE_DIR, f'{name}.{ext}')
        if os.path.exists(p):
            return p
    return None


def source_images():
    """Every image that goes into the paks (used to notice when the player swapped one)."""
    names = ['Panel_Pattern', 'Panel_Normal'] + [f'{c}_{k}' for c in COLOURS for k in ('Color', 'Normal')]
    return [p for p in map(image_path, names) if p]


def _encode(img, fmt):
    buf = io.BytesIO()
    img.save(buf, 'DDS', pixel_format=fmt)
    raw = buf.getvalue()
    return raw[148 if raw[84:88] == b'DX10' else 128:]


def _decode_dxt5(data, size):
    header = b'DDS ' + struct.pack('<7I', 124, 0x81007, size, size, len(data), 0, 1) + b'\0' * 44
    header += struct.pack('<2I4s5I', 32, 4, b'DXT5', 0, 0, 0, 0, 0) + struct.pack('<5I', 0x1000, 0, 0, 0, 0)
    return Image.open(io.BytesIO(header + data)).convert('RGBA')


def _mips(img, fmt):
    out, size = [], img.size[0]
    while size:
        m = img if size == img.size[0] else img.resize((size, size), Image.LANCZOS)
        out.append(_encode(m if size >= 4 else m.resize((4, 4), Image.NEAREST), fmt))
        size //= 2
    return out


def replace_pixels(uexp, ubulk, img, fmt):
    """Same texture, new pixels: the big mips fill .ubulk, the small ones sit inline in .uexp."""
    mips, bulk = _mips(img, fmt), b''
    while len(bulk) < len(ubulk):
        bulk += mips.pop(0)
    if len(bulk) != len(ubulk):
        raise ValueError('texture size does not match the original')
    uexp = bytearray(uexp)
    tag = {'DXT5': b'PF_DXT5\0', 'BC5': b'PF_BC5\0'}[fmt]
    o = uexp.index(tag) + len(tag)
    for mip in mips:
        # bulk header: flags (0x48 = inline), element count, size on disk, offset; then the data
        o = uexp.index(struct.pack('<IiI', 0x48, len(mip), len(mip)), o) + 20
        uexp[o:o + len(mip)] = mip
        o += len(mip)
    return bytes(uexp), bulk


def panel_files(pak):
    pattern, normal = image_path('Panel_Pattern'), image_path('Panel_Normal')
    if not pattern or not normal:
        return {}
    files = {}
    # _M: R = noise (kept from the original), G = the visible pattern, A = where G applies (everywhere)
    raw = {x: pak.read(GRID + 'M' + x) for x in ('.uasset', '.uexp', '.ubulk')}
    green = Image.open(pattern).convert('L').resize((512, 512))
    noise = _decode_dxt5(raw['.ubulk'][:512 * 512], 512).getchannel('R')
    img = Image.merge('RGBA', (noise, green, green.point(lambda v: int(v * 0.92)), Image.new('L', (512, 512), 255)))
    raw['.uexp'], raw['.ubulk'] = replace_pixels(raw['.uexp'], raw['.ubulk'], img, 'DXT5')
    files.update({GRID + 'M' + x: d for x, d in raw.items()})
    raw = {x: pak.read(GRID + 'N' + x) for x in ('.uasset', '.uexp', '.ubulk')}
    img = Image.open(normal).convert('RGB').resize((256, 256))
    raw['.uexp'], raw['.ubulk'] = replace_pixels(raw['.uexp'], raw['.ubulk'], img, 'BC5')
    files.update({GRID + 'N' + x: d for x, d in raw.items()})
    return files


def _renamed(uasset, uexp, names):
    pkg = Package(uasset, uexp)
    pkg.names = [names.get(n, n) for n in pkg.names]
    return pkg.build()[0]


def real_files(pak):
    tex = {t: [pak.read(f'{FACTORY}TX/{t}{x}') for x in ('.uasset', '.uexp', '.ubulk')] for t in ('Gray03', 'GrayNM')}
    mat = [pak.read(FACTORY + TEMPLATE + x) for x in ('.uasset', '.uexp')]
    files = {}
    for colour, (code, tint) in COLOURS.items():
        colour_img, normal_img = image_path(colour + '_Color'), image_path(colour + '_Normal')
        if not colour_img:
            continue
        images = (('Gray03', code + 'D', 'DXT5', Image.open(colour_img).convert('RGBA')),
                  ('GrayNM', code + 'N', 'BC5', Image.open(normal_img).convert('RGB') if normal_img
                   else Image.new('RGB', (512, 512), (128, 128, 255))))
        names = {GAME_FACTORY + TEMPLATE: f'{GAME_FACTORY}Mat/Mat_Basic_Tile{colour}',
                 TEMPLATE.split('/')[1]: f'Mat_Basic_Tile{colour}'}
        for old, new, fmt, img in images:
            assert len(old) == len(new)          # same length -> no offset inside the texture moves
            renames = {GAME_FACTORY + 'TX/' + old: GAME_FACTORY + 'TX/' + new, old: new}
            names.update(renames)
            uasset, uexp, ubulk = tex[old]
            body, bulk = replace_pixels(uexp, ubulk, img.resize((512, 512), Image.LANCZOS), fmt)
            dst = f'{FACTORY}TX/{new}'
            files.update({dst + '.uasset': _renamed(uasset, uexp, renames), dst + '.uexp': body, dst + '.ubulk': bulk})
        body = bytearray(mat[1])
        struct.pack_into('<4f', body, TINT_OFFSET, *tint, 1.0)
        dst = f'{FACTORY}Mat/Mat_Basic_Tile{colour}'
        files.update({dst + '.uasset': _renamed(*mat, names), dst + '.uexp': bytes(body)})
    return files
