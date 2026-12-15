"""Build the mod paks for the 11 unfinished maps out of the player's own game files.

The unfinished maps paint everything with a checkerboard. Two things replace it:
  panel_files      the checkerboard itself (two engine textures) becomes metal panels, drawn from the images in
                   textures/. Surfaces without their own material use it.
  material_files   the 8 coloured checker materials, WackyFactory01/Mat/Mat_Basic_Tile<Colour>, become small
                   instances of the environment material of the finished maps (Mat_Enviro_Master). What they look like
                   is in textures/materials.json: a texture that is already in the game, or the player's own image.
docs/RETEXTURING.md is the guide for players.
"""
import io
import json
import os
import re
import struct

from PIL import Image

from paths import TEXTURE_DIR
from uepkg import Package

GRID = 'Engine/Content/EngineMaterials/T_Default_Material_Grid_'
CONTENT, ENV = 'PWND/Content/', 'Environments/'
# A material instance with one colour texture, a tint and one number. The number is an unused parameter, which is
# renamed to UVTiling: how often the texture repeats on a block.
TEMPLATE = ENV + 'City01/Street_01/M/Cardboard_Mat_INST'
TEMPLATE_TEXTURE = ENV + 'City01/Street_01/TX/Cardboard_D'
UNUSED_PARAMETER = 'RefractionDepthBias'
TILING_AT, TINT_AT = 173, 639            # where the two values are in the template's .uexp
TILING_WAS, TINT_WAS = 0.0, (0.359, 0.26, 0.136, 1.0)

FACTORY = ENV + 'WackyFactory01/'
COLOURS = ('Gray', 'DarkGray', 'Red', 'Green', 'Blue', 'Orange', 'Purple', 'Yellow')
# map -> what replaces "Basic" in the material names of a map with a look of its own. Same length as "Basic", so
# nothing inside the map file moves.
MAPS = {'Apollo': 'Apoll', 'Bradford': 'Bradf', 'Brice': 'Brice', 'Ceidio': 'Ceidi', 'FlashPoint': 'Flash',
        'Gemini': 'Gemin', 'Golwin': 'Golwi', 'GunStock': 'GunSt', 'Meatball': 'Meatb', 'MiddleWood': 'Middl',
        'Watts': 'Watts'}
ALL_MAPS = 'all maps'
LOOKS = os.path.join(TEXTURE_DIR, 'materials.json')
OWN_TEXTURE = FACTORY + 'TX/Gray03'      # 512x512 DXT5; copied for every image of the player


class LookError(Exception):
    """Something in materials.json is wrong. The message is shown to the player."""


def image_path(name):
    for ext in ('png', 'jpg', 'jpeg'):
        p = os.path.join(TEXTURE_DIR, f'{name}.{ext}')
        if os.path.exists(p):
            return p
    return None


def source_images():
    """Every file that goes into the paks (used to notice when the player changed one)."""
    images = [f for f in os.listdir(TEXTURE_DIR) if f.lower().endswith(('.png', '.jpg', '.jpeg'))]
    return [os.path.join(TEXTURE_DIR, f) for f in sorted(images)] + [LOOKS] * os.path.exists(LOOKS)


def _encode(img, fmt):
    buf = io.BytesIO()
    img.save(buf, 'DDS', pixel_format=fmt)
    raw = buf.getvalue()
    return raw[148 if raw[84:88] == b'DX10' else 128:]


def dds_header(fourcc, width, height, size):
    return (b'DDS ' + struct.pack('<7I', 124, 0x81007, height, width, size, 0, 1) + b'\0' * 44
            + struct.pack('<2I4s5I', 32, 4, fourcc, 0, 0, 0, 0, 0) + struct.pack('<5I', 0x1000, 0, 0, 0, 0))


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
    top = dds_header(b'DXT5', 512, 512, 512 * 512) + raw['.ubulk'][:512 * 512]
    noise = Image.open(io.BytesIO(top)).convert('RGBA').getchannel('R')
    img = Image.merge('RGBA', (noise, green, green.point(lambda v: int(v * 0.92)), Image.new('L', (512, 512), 255)))
    raw['.uexp'], raw['.ubulk'] = replace_pixels(raw['.uexp'], raw['.ubulk'], img, 'DXT5')
    files.update({GRID + 'M' + x: d for x, d in raw.items()})
    raw = {x: pak.read(GRID + 'N' + x) for x in ('.uasset', '.uexp', '.ubulk')}
    img = Image.open(normal).convert('RGB').resize((256, 256))
    raw['.uexp'], raw['.ubulk'] = replace_pixels(raw['.uexp'], raw['.ubulk'], img, 'BC5')
    files.update({GRID + 'N' + x: d for x, d in raw.items()})
    return files


def _linear(tint):
    if not re.fullmatch('#[0-9a-fA-F]{6}', str(tint)):
        raise LookError(f'"tint" must look like "#B1AEA6", not "{tint}"')
    srgb = [int(tint[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in srgb]


def load_looks(pak):
    """materials.json, checked -> {map or 'all maps': {colour: {'texture', 'size', 'tint'}}}"""
    try:
        with open(LOOKS, encoding='utf-8-sig') as f:
            looks = json.load(f)
    except ValueError as e:
        raise LookError(f'line {getattr(e, "lineno", "?")} is not valid (a missing comma or quote?)') from None
    except OSError:
        raise LookError('the file is missing') from None
    if not isinstance(looks, dict):
        raise LookError('it must start with { and end with }')
    for where, colours in looks.items():
        if where != ALL_MAPS and where not in MAPS:
            raise LookError(f'unknown map "{where}"')
        if not isinstance(colours, dict):
            raise LookError(f'"{where}" needs a list of colours in {{ }}')
        for colour, look in colours.items():
            if colour not in COLOURS:
                raise LookError(f'unknown colour "{colour}" in "{where}"')
            base = looks.get(ALL_MAPS, {}).get(colour, {}) if where != ALL_MAPS else {}
            if not isinstance(look, dict) or not (look.get('texture') or base.get('texture')):
                raise LookError(f'{colour} in "{where}" needs a "texture"')
            look = colours[colour] = {'size': 4, 'tint': '#FFFFFF', **base, **look}
            if not isinstance(look['size'], (int, float)) or not 0.1 <= look['size'] <= 100:
                raise LookError(f'"size" of {colour} must be a number from 0.1 to 100')
            _linear(look['tint'])
            if _own_image(look['texture']):
                if not os.path.exists(os.path.join(TEXTURE_DIR, look['texture'])):
                    raise LookError(f'the image "{look["texture"]}" is not in the textures folder')
            elif CONTENT + ENV + look['texture'] + '.ubulk' not in pak.entries:
                raise LookError(f'the game has no texture "{look["texture"]}"')
    return looks


def _own_image(texture):
    return str(texture).lower().endswith(('.png', '.jpg', '.jpeg'))


def _own_texture(pak, image, name):
    """A new game texture from the player's image. `name` is as long as the original's: no offset moves."""
    old = OWN_TEXTURE.rsplit('/', 1)[1]
    assert len(name) == len(old)
    uasset, uexp, ubulk = (pak.read(CONTENT + OWN_TEXTURE + x) for x in ('.uasset', '.uexp', '.ubulk'))
    try:
        img = Image.open(os.path.join(TEXTURE_DIR, image)).convert('RGBA').resize((512, 512), Image.LANCZOS)
    except OSError:
        raise LookError(f'"{image}" is not an image that can be read') from None
    img.putalpha(255)
    uexp, ubulk = replace_pixels(uexp, ubulk, img, 'DXT5')
    pkg = Package(uasset, uexp)
    pkg.names = [n[:-len(old)] + name if n == old or n == '/Game/' + OWN_TEXTURE else n for n in pkg.names]
    path = CONTENT + FACTORY + 'TX/' + name
    return {path + '.uasset': pkg.build()[0], path + '.uexp': uexp, path + '.ubulk': ubulk}


def _material(template, target, texture, look):
    header, body = template
    renames = {UNUSED_PARAMETER: 'UVTiling'}
    for old, new in ((TEMPLATE, target), (TEMPLATE_TEXTURE, texture)):
        renames['/Game/' + old] = '/Game/' + new
        renames[old.rsplit('/', 1)[1]] = new.rsplit('/', 1)[1]
    pkg = Package(header, body)
    pkg.names = [renames.get(n, n) for n in pkg.names]
    body = bytearray(body)
    struct.pack_into('<f', body, TILING_AT, 1 / look['size'])
    struct.pack_into('<4f', body, TINT_AT, *_linear(look['tint']), 1.0)
    return {CONTENT + target + '.uasset': pkg.build()[0], CONTENT + target + '.uexp': bytes(body)}


def material_files(pak):
    looks, files, own = load_looks(pak), {}, {}
    template = [pak.read(CONTENT + TEMPLATE + x) for x in ('.uasset', '.uexp')]
    found = struct.unpack_from('<f', template[1], TILING_AT) + struct.unpack_from('<4f', template[1], TINT_AT)
    if any(abs(a - b) > 0.001 for a, b in zip(found, (TILING_WAS,) + TINT_WAS)):
        raise LookError('the game material it builds on is not the expected one')
    for where, colours in looks.items():
        tag = MAPS.get(where, 'Basic')
        for colour, look in colours.items():
            texture = ENV + look['texture']
            if _own_image(look['texture']):
                if look['texture'] not in own:
                    own[look['texture']] = f'PR{len(own):04d}'
                    files.update(_own_texture(pak, look['texture'], own[look['texture']]))
                texture = FACTORY + 'TX/' + own[look['texture']]
            files.update(_material(template, f'{FACTORY}Mat/Mat_{tag}_Tile{colour}', texture, look))
            if tag == 'Basic' and colour == 'DarkGray':       # GunStock uses a second one
                files.update(_material(template, FACTORY + 'MI/Mat_Basic_TileDarkGrey', texture, look))
        if where in MAPS and colours:
            # a look for one map: that map's header asks for its own materials. Its other files stay the game's.
            path = f'{CONTENT}Levels/Release/{where}/PM_{where}_Master'
            header = pak.read(path + '.umap')
            pkg = Package(header, b'')
            pkg.names = [re.sub('Mat_Basic_Tile(%s)$' % '|'.join(colours), rf'Mat_{tag}_Tile\1', n) for n in pkg.names]
            files[path + '.umap'] = pkg.build()[0]
            assert len(files[path + '.umap']) == len(header)
    return files
