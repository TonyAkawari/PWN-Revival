import atexit
import json
import os
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'backend'))
DATA = tempfile.mkdtemp(prefix='pwnd-tests-')
os.environ['PWND_REVIVAL_DATA'] = DATA            # before anything imports paths
atexit.register(shutil.rmtree, DATA, True)

HANK, VEX, SKIN = ('00000000-0000-0000-0000-0000000000%02d' % i for i in (1, 2, 3))
NEONY = '/Game/Levels/Release/NeoNY/PM_NeoNY_Master'
WATTS = '/Game/Levels/Release/Watts/PM_Watts_Master'
TEAM_PWN = '/Game/Blueprints/GameModes/GameMode_TeamPwn.GameMode_TeamPwn_C'
CTF = '/Game/Blueprints/GameModes/CTF/GameMode_CTF.GameMode_CTF_C'


def fresh_data(**settings):
    """Empty data folder with a tiny made-up item table."""
    import paths
    import routes
    for name in os.listdir(DATA):
        p = os.path.join(DATA, name)
        shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
    paths.ensure()
    loot = {f'loot-{i}': {'name': str(i), 'rarity': r, 'kind': 'Stamp'}
            for i, r in enumerate(['Common'] * 4 + ['Uncommon'] * 3 + ['Rare'] * 2 + ['Epic'])}
    with open(paths.GAMEDATA, 'w') as f:
        json.dump({'items': list(loot) + [HANK, VEX, routes.CRATE_ID, routes.CREDITS_ID, routes.GOLD_ID], 'loot': loot,
                   'maps': {'m1': NEONY, 'm2': WATTS}, 'modes': {'g1': TEAM_PWN, 'g2': CTF},
                   'characters': {HANK: {'name': 'HANK', 'skin': SKIN}, VEX: {'name': 'VEX', 'skin': SKIN}}}, f)
    if settings:
        with open(paths.SETTINGS, 'w') as f:
            json.dump(settings, f)
    routes._gamedata.clear()
    for v in routes.STATE.values():
        v.clear()
    return routes
