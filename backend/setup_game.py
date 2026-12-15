"""Prepare a PWND install for offline play, or undo it. Only ever adds files; the game's own are not modified.

install  (every launch; quick when nothing changed)
  PWNDClient-Offline.exe       patched copy of the game exe
  steam_appid.txt              lets the exe get a login ticket from Steam when started directly
  PWND-WindowsClient_1_P.pak   panel texture instead of the checkerboard      \\
  PWND-WindowsClient_2_P.pak   more modes and maps in the Custom Match lists   > built here, from the
  PWND-WindowsClient_3_P.pak   game materials on the unfinished maps           |  player's own game files
  PWND-WindowsClient_4_P.pak   scoreboards for unfinished modes, MODE dropdown |
  PWND-WindowsClient_5_P.pak   maps with golden guns                          /
uninstall removes exactly these.
"""
import hashlib
import json
import os
import re
import struct

import itemtable
import modes
import textures
from names import DEFAULT_NAME, clean_name
from pakfile import PakReader, write_pak
from paths import CACHE_DIR, DATA_DIR, GAMEDATA, SETTINGS, ensure
from storage import write_json
from version import GAME_BUILD

BIN = os.path.join('PWND', 'Binaries', 'Win64')
PAKS = os.path.join('PWND', 'Content', 'Paks')
ORIG = os.path.join(BIN, 'PWNDClient-Win64-Shipping.exe')
PATCHED = os.path.join(BIN, 'PWNDClient-Offline.exe')
APPID = os.path.join(BIN, 'steam_appid.txt')
GAME_PAK = os.path.join(PAKS, 'PWND-WindowsClient.pak')
PANEL, LISTS, MATERIALS, MODES, GOLD = (os.path.join(PAKS, f'PWND-WindowsClient_{n}_P.pak') for n in (1, 2, 3, 4, 5))
GAME_DIR_FILE = os.path.join(DATA_DIR, 'game_dir.txt')
STEAM_APPID = '553660'
EXE_SIZE = 63350272
BUILDER = 3                  # raise when the generated files change, so existing caches are rebuilt

_URL_OLD = '73003a002f002f006100700069002e00700077006e0064002e0063006f006d0000'
_URL_NEW = '3a002f002f003100320037002e0030002e0030002e0031003a0038003000390039'
PATCHES = [  # (file offset, original bytes, new bytes); see docs/CLIENT_PATCHES.md
    (0x2d0, '2b67', '0068'),
    (0x2391c0, '488bc448895818', 'e96bdb9c029090'),
    (0x2c06d30, '00' * 20, '4885d2750331c0c3488bc448895818e9832463fd'),
    (0x2c55ca0, _URL_OLD, _URL_NEW),
    (0x2c750a0, _URL_OLD, _URL_NEW),
    (0x373c968, '44', '58'),
    (0x3bc75f, '48637b088b', 'e9aa010000'),
    (0x4af1d7, '488d05cad6', 'e9fe000000'),
    (0x2586af, '83f801', '83f800'),
]


# When a map starts, the engine sets the player's name with Printf("Name=%s", nickname), overriding any name in the
# URL. A name chosen in the launcher goes into the unused end of .rdata, and both calls use that text instead.
NAME_CAVE, NAME_CAVE_SIZE = 0x3902e90, 0x170
NAME_CALLS = (0x1b4fdec, 0x1b511e3)          # lea reg, [rip+x]  (7 bytes, x in the last 4)
TEXT_SHIFT, RDATA_SHIFT = 0x1000 - 0x600, 0x2c08000 - 0x2c06e00      # memory address minus file offset


class SetupError(Exception):
    pass


class NotFound(SetupError):
    pass


def load_settings():
    try:
        with open(SETTINGS, encoding='utf-8-sig') as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


# ---- finding the game
def _steam_dirs():
    import winreg
    for root, key, value in ((winreg.HKEY_CURRENT_USER, r'Software\Valve\Steam', 'SteamPath'),
                             (winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\WOW6432Node\Valve\Steam', 'InstallPath')):
        try:
            with winreg.OpenKey(root, key) as k:
                yield os.path.normpath(winreg.QueryValueEx(k, value)[0])
        except OSError:
            pass


def libraries(vdf_text):
    return [p.replace('\\\\', '\\') for p in re.findall(r'"path"\s+"([^"]+)"', vdf_text)]


def candidates():
    try:
        with open(GAME_DIR_FILE, encoding='utf-8') as f:
            yield f.read().strip()
    except OSError:
        pass
    for steam in _steam_dirs():
        libs = [steam]
        try:
            with open(os.path.join(steam, 'steamapps', 'libraryfolders.vdf'), encoding='utf-8', errors='replace') as f:
                libs += libraries(f.read())
        except OSError:
            pass
        for lib in libs:
            yield os.path.join(lib, 'steamapps', 'common', 'PWND')


def find_game(chosen=None):
    if chosen:
        d = os.path.normpath(chosen)
        # accept the PWND folder itself or a folder inside it
        for _ in range(5):
            if os.path.exists(os.path.join(d, ORIG)):
                ensure()
                with open(GAME_DIR_FILE, 'w', encoding='utf-8') as f:
                    f.write(d)
                return d
            d = os.path.dirname(d)
        raise NotFound('That folder does not contain PWND.')
    for d in candidates():
        if d and os.path.exists(os.path.join(d, ORIG)):
            return d
    raise NotFound('PWND was not found in your Steam libraries.')


# ---- the patched client
def apply_patches(data, patches=PATCHES):
    data = bytearray(data)
    for off, old, new in patches:
        old, new = bytes.fromhex(old), bytes.fromhex(new)
        if data[off:off + len(old)] != old:
            raise SetupError(f'The game exe is not the expected one (at {off:#x}). Only build {GAME_BUILD} works; '
                             'try "Verify integrity of game files" in Steam.')
        data[off:off + len(new)] = new
    return bytes(data)


def set_name(data, name):
    """Make the patched exe use `name` (already cleaned) in every match."""
    data, text = bytearray(data), f'Name={name}\0'.encode('utf-16le')
    if len(text) > NAME_CAVE_SIZE or any(data[NAME_CAVE:NAME_CAVE + NAME_CAVE_SIZE]):
        raise SetupError('The player name could not be set.')
    data[NAME_CAVE:NAME_CAVE + len(text)] = text
    for at in NAME_CALLS:
        struct.pack_into('<i', data, at + 3, NAME_CAVE + RDATA_SHIFT - (at + TEXT_SHIFT + 7))
    return bytes(data)


def _read(path):
    with open(path, 'rb') as f:
        return f.read()


def _install(path, data):
    """Write `data` to `path` unless it's already there. Returns True if something changed."""
    if os.path.exists(path) and os.path.getsize(path) == len(data) and _read(path) == data:
        return False
    tmp = path + '.tmp'
    try:
        with open(tmp, 'wb') as f:
            f.write(data)
        os.replace(tmp, path)
    except PermissionError:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise SetupError(f'Could not write {os.path.basename(path)}. Close the game and try again '
                         '(and check that your antivirus did not block it).') from None
    return True


def install_exe(game, steam=True):
    src = _read(os.path.join(game, ORIG))
    if len(src) != EXE_SIZE:
        raise SetupError(f'This is a different version of PWND. Only build {GAME_BUILD} works.')
    data = apply_patches(src)
    # without Steam the engine would show <computer name>-<id>
    name = clean_name(load_settings().get('player_name')) or ('' if steam else DEFAULT_NAME)
    if name:
        data = set_name(data, name)
    changed = _install(os.path.join(game, PATCHED), data)
    return 'Created the offline copy of the game exe' if changed else 'Offline exe is ready'


def install_appid(game):
    _install(os.path.join(game, APPID), STEAM_APPID.encode())
    return 'Steam app id is ready'


# ---- data and paks generated from the player's game
def _cache_key(game):
    st = os.stat(os.path.join(game, GAME_PAK))
    parts = [BUILDER, st.st_size, int(st.st_mtime)]
    for p in textures.source_images():
        s = os.stat(p)
        parts.append((os.path.basename(p), s.st_size, int(s.st_mtime)))
    return hashlib.sha1(repr(parts).encode()).hexdigest()


# made from the game -> where it goes; the two lists are alternatives
CACHED = {'panel.pak': PANEL, 'lists.pak': LISTS, 'lists16.pak': LISTS, 'materials.pak': MATERIALS, 'modes.pak': MODES, 'gold.pak': GOLD}


def build_cache(game):
    """Read the player's game files once and generate everything we need from them."""
    key, keyfile = _cache_key(game), os.path.join(CACHE_DIR, 'key.txt')
    try:
        with open(keyfile) as f:
            fresh = f.read() == key
    except OSError:
        fresh = False
    if fresh and os.path.exists(GAMEDATA) and all(os.path.exists(os.path.join(CACHE_DIR, n)) for n in CACHED):
        return 'Game data is ready'
    pak = PakReader(os.path.join(game, GAME_PAK))
    table = itemtable.ItemTable(pak.read(itemtable.REL + '.uasset'), pak.read(itemtable.REL + '.uexp'))
    for name, all_maps in (('lists.pak', False), ('lists16.pak', True)):
        uasset, uexp, _ = table.patched(modes.PLAYABLE, all_maps)
        write_pak(os.path.join(CACHE_DIR, name), {itemtable.REL + '.uasset': uasset, itemtable.REL + '.uexp': uexp})
    write_pak(os.path.join(CACHE_DIR, 'panel.pak'), textures.panel_files(pak))
    try:
        write_pak(os.path.join(CACHE_DIR, 'materials.pak'), textures.material_files(pak))
    except textures.LookError as e:
        raise SetupError(f'textures/materials.json: {e}.') from None
    write_pak(os.path.join(CACHE_DIR, 'modes.pak'), modes.mode_files(pak))
    write_pak(os.path.join(CACHE_DIR, 'gold.pak'), modes.golden_files(pak))
    write_json(GAMEDATA, table.backend_data())
    with open(keyfile, 'w') as f:
        f.write(key)
    return 'Built maps, items and textures from your game files'


def install_paks(game):
    st = load_settings()
    want = {'panel.pak': st.get('new_textures', True), 'materials.pak': st.get('new_textures', True),
            'lists16.pak': st.get('quick_maps') == 'all', 'lists.pak': st.get('quick_maps') != 'all', 'modes.pak': True,
            'gold.pak': True}
    for name, rel in CACHED.items():
        dst = os.path.join(game, rel)
        if want[name]:
            _install(dst, _read(os.path.join(CACHE_DIR, name)))
        elif os.path.exists(dst) and not any(want[n] for n, r in CACHED.items() if r == rel):
            try:
                os.remove(dst)
            except PermissionError:
                raise SetupError('Could not change the installed maps/textures. Close the game and try again.') from None
    return 'Maps and textures are installed'


def install(chosen=None, steam=True):
    """Generator: yields ('GAME', dir) and then ('OK', message) per step. Raises SetupError."""
    ensure()
    game = find_game(chosen)
    yield 'GAME', game
    yield 'OK', install_exe(game, steam)
    for step in (install_appid, build_cache, install_paks):
        yield 'OK', step(game)


# ---- undo
def _drop_sections(path, pattern):
    try:
        with open(path, encoding='utf-8-sig', errors='surrogateescape', newline='') as f:
            text = f.read()
    except OSError:
        return False
    new = re.sub(r'(?ms)^\[' + pattern + r'\][ \t]*\r?\n.*?(?=^\[|\Z)', '', text)
    if new == text:
        return False
    with open(path, 'w', encoding='utf-8', errors='surrogateescape', newline='') as f:
        f.write(new.rstrip() + '\r\n' if new.strip() else '')
    return True


def clean_config(config_dir=None):
    """Remove the settings tools/quick-boot.ps1 writes: 'boot straight into a map' and 'bots in every mode'.
    The menus don't load with the first, and Challenges break with the second."""
    d = config_dir or os.path.join(os.environ.get('LOCALAPPDATA', ''), 'PWND', 'Saved', 'Config', 'WindowsClient')
    a = _drop_sections(os.path.join(d, 'Engine.ini'), r'/Script/EngineSettings\.GameMapsSettings')
    b = _drop_sections(os.path.join(d, 'Game.ini'), r'[^\]\r\n]*GameMode[^\]\r\n]*')
    return a or b


def uninstall(chosen=None):
    game = find_game(chosen)
    yield 'GAME', game
    for rel in (PATCHED, PANEL, LISTS, MATERIALS, MODES, GOLD, APPID):
        p = os.path.join(game, rel)
        if not os.path.exists(p):
            continue
        if rel == APPID and _read(p).strip() != STEAM_APPID.encode():
            continue                                   # not ours
        try:
            os.remove(p)
        except PermissionError:
            raise SetupError('PWND is still running. Close it and try again.') from None
        yield 'OK', 'Removed ' + os.path.basename(p)
    if clean_config():
        yield 'OK', 'Removed our settings from the PWND config'
    yield 'OK', 'PWND is back to the way Steam installed it'
