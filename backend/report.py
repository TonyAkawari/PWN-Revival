"""Problem report: one zip with everything useful for a bug report and nothing private."""
import glob
import os
import platform
import struct
import time
import zipfile

import setup_game
from paths import DATA_DIR, FROZEN, LOG, PROGRESS, SETTINGS
from redact import redact
from version import GAME_BUILD, VERSION

CRASHES = os.path.join(os.environ.get('LOCALAPPDATA', ''), 'PWND', 'Saved', 'Crashes')


def crash_summary(dump):
    """Exception code and address from a minidump. The dump itself holds memory contents, so it stays out."""
    with open(dump, 'rb') as f:
        d = f.read()
    if d[:4] != b'MDMP':
        return 'not a minidump'
    count, at = struct.unpack_from('<II', d, 8)
    streams = {}
    for i in range(count):
        kind, size, rva = struct.unpack_from('<III', d, at + 12 * i)
        streams[kind] = rva
    if 6 not in streams:
        return 'no exception recorded'
    code, _, _, addr = struct.unpack_from('<IIQQ', d, streams[6] + 8)
    for i in range(struct.unpack_from('<I', d, streams[4])[0] if 4 in streams else 0):
        base, size = struct.unpack_from('<QI', d, streams[4] + 4 + 108 * i)
        if base <= addr < base + size:
            name_at = struct.unpack_from('<I', d, streams[4] + 4 + 108 * i + 20)[0]
            n = struct.unpack_from('<I', d, name_at)[0]
            name = d[name_at + 4:name_at + 4 + n].decode('utf-16le', 'replace').rsplit('\\', 1)[-1]
            return f'exception {code:#x} at {name}+{addr - base:#x}'
    return f'exception {code:#x} at {addr:#x}'


def _about():
    lines = [f'PWND Offline Revival {VERSION} ({"release" if FROZEN else "source"})', f'Windows {platform.version()}',
             f'Made {time.strftime("%Y-%m-%d %H:%M")}', '']
    try:
        game = setup_game.find_game()
        size = os.path.getsize(os.path.join(game, setup_game.ORIG))
        lines.append(f'Game found; exe is {"build " + GAME_BUILD if size == setup_game.EXE_SIZE else f"UNEXPECTED ({size} bytes)"}')
        for rel in (setup_game.PATCHED, setup_game.APPID, setup_game.PANEL, setup_game.LISTS, setup_game.MATERIALS, setup_game.MODES, setup_game.GOLD):
            lines.append(f'  {os.path.basename(rel)}: {"yes" if os.path.exists(os.path.join(game, rel)) else "no"}')
    except Exception as e:
        lines.append(f'Game: {e}')
    lines += ['', 'Recent game crashes:']
    dumps = sorted(glob.glob(os.path.join(CRASHES, '*', '*.dmp')), key=os.path.getmtime)[-5:]
    for p in dumps:
        try:
            what = crash_summary(p)
        except Exception as e:
            what = f'unreadable ({e})'
        lines.append(f'  {time.strftime("%Y-%m-%d %H:%M", time.localtime(os.path.getmtime(p)))}  {what}')
    return '\n'.join(lines if dumps else lines + ['  none']) + '\n'


def make_report(folder=None):
    folder = folder or os.path.join(DATA_DIR, 'reports')
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, time.strftime('PWND-report-%Y%m%d-%H%M%S.zip'))
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('about.txt', redact(_about()))
        for p in (LOG + '.old', LOG, SETTINGS, PROGRESS):
            if os.path.exists(p):
                with open(p, encoding='utf-8', errors='replace') as f:
                    z.writestr(os.path.basename(p), redact(f.read()[-2_000_000:]))
    return path
