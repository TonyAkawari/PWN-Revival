"""Save files that can't be lost to a crash, a half-finished write or a bad edit."""
import glob
import json
import os
import time

from paths import BACKUP_DIR

KEEP, EVERY = 12, 600        # backups kept per file, seconds between two backups


def write_json(path, obj):
    """Temp file + rename, so nobody ever reads a half-written file."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(obj, f, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def _load(path):
    with open(path, encoding='utf-8-sig') as f:
        obj = json.load(f)
    if not isinstance(obj, dict):
        raise ValueError('not a save file')
    return obj


def backups(path):
    stem = os.path.splitext(os.path.basename(path))[0]
    return sorted(glob.glob(os.path.join(BACKUP_DIR, stem + '-*.json')))


def read_save(path):
    """None for a new player. A damaged file is set aside and replaced by the newest good backup;
    it is never silently treated as a new player."""
    if not os.path.exists(path):
        return None
    for _ in range(5):
        try:
            return _load(path)
        except (ValueError, OSError):
            time.sleep(0.05)
    for b in reversed(backups(path)):
        try:
            good = _load(b)
        except (ValueError, OSError):
            continue
        os.replace(path, f'{path}.damaged-{int(time.time())}')
        write_json(path, good)
        return good
    raise RuntimeError(f'{os.path.basename(path)} is damaged and there is no backup')


def write_save(path, obj):
    """Write, keeping a copy of the previous state every few minutes."""
    old = backups(path)
    if os.path.exists(path) and (not old or time.time() - os.path.getmtime(old[-1]) > EVERY):
        try:
            stem = os.path.splitext(os.path.basename(path))[0]
            write_json(os.path.join(BACKUP_DIR, time.strftime(f'{stem}-%Y%m%d-%H%M%S.json')), _load(path))
            for b in backups(path)[:-KEEP]:
                os.remove(b)
        except (ValueError, OSError):
            pass                             # a failed backup must not block the save
    write_json(path, obj)
