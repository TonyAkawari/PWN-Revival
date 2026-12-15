"""Where things live.

APP_DIR   the folder with the launcher (read-only as far as we care)
DATA_DIR  saves, settings, log and everything generated from the player's own game files.
          %LOCALAPPDATA%\\PWNDRevival, so unzipping a newer release never loses progress.
          Set PWND_REVIVAL_DATA to use another folder (the tests do).
"""
import os
import sys

FROZEN = getattr(sys, 'frozen', False)
BACKEND_DIR = os.path.dirname(os.path.abspath(sys.executable if FROZEN else __file__))
APP_DIR = os.path.dirname(BACKEND_DIR)
DATA_DIR = os.environ.get('PWND_REVIVAL_DATA') or os.path.join(
    os.environ.get('LOCALAPPDATA') or os.path.expanduser('~'), 'PWNDRevival')
CACHE_DIR = os.path.join(DATA_DIR, 'cache')          # generated from the game, safe to delete
BACKUP_DIR = os.path.join(DATA_DIR, 'backups')
TEXTURE_DIR = os.path.join(APP_DIR, 'textures')      # materials.json, our panel images, the player's own images

SETTINGS = os.path.join(DATA_DIR, 'pwnd_settings.json')
PROGRESS = os.path.join(DATA_DIR, 'pwnd_progress.json')
PROFILE = os.path.join(DATA_DIR, 'pwnd_profile.json')
LOG = os.path.join(DATA_DIR, 'pwnd_server.log')
GAMEDATA = os.path.join(CACHE_DIR, 'gamedata.json')


def ensure():
    for d in (DATA_DIR, CACHE_DIR, BACKUP_DIR):
        os.makedirs(d, exist_ok=True)
