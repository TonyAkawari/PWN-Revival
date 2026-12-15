"""Game modes: which ones can be played where, and two things the developers left unfinished.

- Capture the Flag, PwnBall and Pwn Zone never got a scoreboard (Tab): the setting ScoreboardWidgetClass is missing.
  The variants of Pwn Zone (Dominion, Siege, team versions) take it over from Pwn Zone Classic.
- Golden Gun scores only kills with the golden gun, but no map has one. Its maps are copies of the real ones in which the
  medium health pickups give the gun.
- The Custom Match lobby has a MODE dropdown that only shows for accounts with the developer role.
The files are changed copies of the player's own.
"""
import struct

from itemtable import FINISHED_MAPS, PROTOTYPE_MAPS
from uepkg import Package

FOLDER = 'PWND/Content/Blueprints/GameModes/'
WITHOUT_SCOREBOARD = ('CTF/GameMode_CTF', 'PwnBall/GameMode_PwnBall', 'PwnZoneClassic/GameMode_PwnZone_Classic')
SCOREBOARD = '/Game/UI/Widgets/BP_Scoreboard'
LOBBY = 'PWND/Content/UI/Widgets/LobbyWidgets/BP_LobbyScoreboard.uexp'
# script: visible = 0; hidden = 1 (Collapsed); then one of the two is picked by the role. The last byte is that 1.
LOBBY_MODE_ROW = bytes.fromhex('0feb00000000eb00000024000fea00000000ea0000002401')

CLASSIC = ('GameMode_Deathmatch_C', 'GameMode_TeamDeathmatch_C', 'GameMode_Pwn_C', 'GameMode_TeamPwn_C')
# maps whose main file has medium health pickups (Meatball has them too, but a copy would be 160 MB)
GOLD = {name: f'/Game/Levels/Release/{folder}/{name}' for folder, name in (
    ('Apollo', 'PM_Apollo_Master'), ('Bradford', 'PM_Bradford_Master'), ('Brice', 'PM_Brice_Master'),
    ('Ceidio', 'PM_Ceidio_Master'), ('Gemini', 'PM_Gemini_Master'), ('Golwin', 'PM_Golwin_Master'),
    ('GunStock', 'PM_GunStock_Master'), ('MiddleWood', 'PM_MiddleWood_Master'), ('Oregon', 'PM_Oregon_Master'),
    ('RA-OldSchool', 'PM_OldSchool_Master'), ('Watts', 'PM_Watts_Master'), ('WoodforkPrime', 'PM_WoodforkPrime'))}
HEALTH, GUN = '/Game/Blueprints/Pickups/PickupFactoryMediumHealth', '/Game/Blueprints/GameModes/GoldenGun/GoldenGun_PickupFactory'
HILL, ATM = ('PM_FlashPoint_Master', 'PM_GunStock_Master'), ('PM_NeoNY_Master',)
ZONES = tuple(m for m in FINISHED_MAPS + PROTOTYPE_MAPS if m not in HILL)         # a x2 zone, which counts as a Pwn Zone
POINTS, GOALS = ('PM_Oregon_Master',), ('PM_OldSchool_Master',)
FLAGS = '/Game/Levels/Release/OpposingWorlds/PM_RA_OpposingWorlds'      # finished enough, but not in the game's map list
# mode -> the only maps that have what it needs (None: every map)
PLAYABLE = {
    **dict.fromkeys(CLASSIC),
    'GameMode_GoldenGun_C': tuple(GOLD), 'GameMode_TeamGoldenGun_C': tuple(GOLD),
    'GameMode_TeamKOTH_C': HILL, 'GameMode_TeamGoldRush_C': ATM,         # nobody ever scores in the solo versions
    'GameMode_PwnZone_TeamClassic_C': ZONES, 'GameMode_PwnZone_TeamDominion_C': POINTS, 'GameMode_PwnBall_C': GOALS,
    'GameMode_CTF_C': ('PM_RA_OpposingWorlds',),
}
# only in Custom Match: the bots don't play for the objective, so nobody but you would score
CUSTOM_ONLY = ('GameMode_CTF_C',)


def map_for(mode, map_path):
    """The version of the map this mode is played on."""
    return map_path + '_Gold' if 'GoldenGun' in mode and map_path in GOLD.values() else map_path


def golden_files(pak):
    files, old, new = {}, HEALTH.rsplit('/', 1)[1], GUN.rsplit('/', 1)[1]
    for name, path in GOLD.items():
        source = path.replace('/Game/', 'PWND/Content/', 1)
        header, body = pak.read(source + '.umap'), pak.read(source + '.uexp')
        renames = {path: path + '_Gold', name: name + '_Gold', HEALTH: GUN, old + '_C': new + '_C',
                   f'Default__{old}_C': f'Default__{new}_C'}
        p = Package(header, body)
        if HEALTH not in p.names:
            raise ValueError(f'{name} has no medium health pickups')
        # the gun's spawn point has no template for the pickup's glow: that part uses the other mesh's template
        index = {(p.names[obj], outer): -1 - i for i, (_, _, outer, (obj, _)) in enumerate(p.imports)}
        spawner = index[old + '_C', index[HEALTH, 0]]
        glow, mesh = (index[n, spawner] for n in ('SM_PWNZone_Glow_01_GEN_VARIABLE', 'StaticMesh_GEN_VARIABLE'))
        p.replace_import(glow, mesh)
        p.names = [renames.get(n, n) for n in p.names]
        files.update({source + '_Gold.umap': p.build()[0], source + '_Gold.uexp': body})
    return files


def with_scoreboard(uasset, uexp):
    p = Package(uasset, uexp)
    if 'ScoreboardWidgetClass' in p.names:
        raise ValueError('this game mode already has a scoreboard')
    package = p.add_import('/Script/CoreUObject', 'Package', 0, SCOREBOARD)
    widget = p.add_import('/Script/UMG', 'WidgetBlueprintGeneratedClass', package, 'BP_Scoreboard_C')
    p.add_import(SCOREBOARD, 'BP_Scoreboard_C', package, 'Default__BP_Scoreboard_C')
    defaults = next(i for i in range(len(p.exports)) if p.export_name(i).startswith('Default__'))
    tag = struct.pack('<iiiiii?i', p.add_name('ScoreboardWidgetClass'), 0, p.add_name('ObjectProperty'), 0, 4, 0, False, widget)
    return p.insert_data(defaults, tag, needs=widget)


def mode_files(pak):
    files = {}
    for mode in WITHOUT_SCOREBOARD:
        header, body = with_scoreboard(*(pak.read(FOLDER + mode + x) for x in ('.uasset', '.uexp')))
        files.update({FOLDER + mode + '.uasset': header, FOLDER + mode + '.uexp': body})
    lobby = pak.read(LOBBY)
    if lobby.count(LOBBY_MODE_ROW) != 1:
        raise ValueError('the lobby screen is not the expected one')
    files[LOBBY] = lobby.replace(LOBBY_MODE_ROW, LOBBY_MODE_ROW[:-1] + b'\0')
    return files
