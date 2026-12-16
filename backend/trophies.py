"""Trophies: 50 of them, and a platinum for all. Saved in pwnd_progress.json:

  trophies: {stats: {name: number or list of things done}, unlocked: {id: date}}

Everything is counted from what the server already sees: the result the game reports after each match
(GPE_MatchEnded_Player), crates, missions, levels. A trophy is (id, tier, title, what to do, stat, goal).
Never change an id or reuse one: players would lose the trophy.
"""
import time

from itemtable import FINISHED_MAPS, PROTOTYPE_MAPS
from modes import CUSTOM_ONLY, PLAYABLE

B, S, G, P = 'bronze', 'silver', 'gold', 'platinum'
HARD = 2
QUICK_MODES = [m for m in PLAYABLE if m not in CUSTOM_ONLY]

TROPHIES = [
    # getting started
    ('first_match', B, 'Still Alive', 'Finish a match', 'matches', 1),
    ('first_win', B, 'Beginner\'s Luck', 'Win a match', 'wins', 1),
    ('first_loss', B, 'Good Sport', 'Lose a match', 'losses', 1),
    ('first_kill', B, 'First Blood', 'Kill an enemy', 'kills', 1),
    ('first_pwn', B, 'Get PWND', 'Pwn an enemy who is down', 'pwns', 1),
    ('first_save', B, 'Guardian Angel', 'Save a teammate', 'saves', 1),
    ('first_assist', B, 'Helping Hand', 'Get a kill assist', 'assists', 1),
    ('quick', B, 'No Time to Waste', 'Finish a Quick Play match', 'quick', 1),
    ('custom', B, 'My House, My Rules', 'Finish a Custom Match', 'custom', 1),
    ('name', B, 'Call Me...', 'Choose your own name in the launcher', 'named', 1),
    ('crate_1', B, 'What\'s in the Box?', 'Open a loot crate', 'crates', 1),
    ('mission_1', B, 'On a Mission', 'Complete a daily mission', 'missions', 1),
    ('xp_2', B, 'Moving Up', 'Reach level 2', 'level', 2),
    # fighting
    ('kills_10', B, 'Warmed Up', 'Kill 10 enemies in total', 'kills', 10),
    ('kills_50', S, 'Rocket Science', 'Kill 50 enemies in total', 'kills', 50),
    ('kills_150', G, 'One-Person Army', 'Kill 150 enemies in total', 'kills', 150),
    ('streak_5', B, 'On Fire', 'Kill 5 enemies in one match', 'best_kills', 5),
    ('streak_10', S, 'Unstoppable', 'Kill 10 enemies in one match', 'best_kills', 10),
    ('pwns_10', S, 'Serial Pwner', 'Pwn 10 enemies in total', 'pwns', 10),
    ('pwns_25', G, 'Pwnage Professional', 'Pwn 25 enemies in total', 'pwns', 25),
    ('saves_5', S, 'Field Medic', 'Save teammates 5 times', 'saves', 5),
    ('match_level', B, 'Power Up', 'Reach level 3 within a match', 'best_level', 3),
    ('careful', S, 'Hard to Kill', 'Win a match and die 3 times at most', 'careful_wins', 1),
    ('hard', S, 'Steel Nerves', 'Win a match against Hard bots', 'hard_wins', 1),
    # characters
    ('hank', B, 'The Humiliator', 'Finish a match as Hank', 'as_HANK', 1),
    ('law', B, 'Long Arm of the Law', 'Finish a match as Law', 'as_LAW', 1),
    ('splice', B, 'Gene Pool', 'Finish a match as Splice', 'as_SPLICE', 1),
    ('vex', B, 'Heavy Metal', 'Finish a match as Vex', 'as_VEX', 1),
    ('ito', B, 'Silent Entrance', 'Finish a match as Ito', 'as_ITO', 1),
    ('won_as_3', S, 'Versatile', 'Win with 3 different characters', 'won_as', 3),
    ('won_as_5', G, 'Full Roster', 'Win with all 5 characters', 'won_as', 5),
    # modes
    ('solo_win', S, 'Lone Wolf', 'Win Deathmatch, Free-for-all Pwn or solo Golden Gun', 'solo_wins', 1),
    ('golden', S, 'Midas Touch', 'Win Golden Gun or Team Golden Gun', 'golden_wins', 1),
    ('zone', S, 'In the Zone', 'Win Pwn Zone, Dominion or King of the Hill', 'zone_wins', 1),
    ('coins', S, 'Cash Out', 'Finish a match of Team Gold Rush', 'coin_matches', 1),
    ('ball', S, 'Team Player', 'Finish a match of PwnBall', 'ball_matches', 1),
    ('modes_4', S, 'Variety Show', 'Finish matches in 4 different modes', 'modes', 4),
    ('modes_all', G, 'Jack of All Trades', f'Finish a match in all {len(QUICK_MODES)} Quick Play modes', 'modes', len(QUICK_MODES)),
    # maps
    ('prototype', B, 'Under Construction', 'Finish a match on an unfinished map', 'prototype', 1),
    ('maps_finished', S, 'Sightseeing', 'Finish a match on each of the 5 finished maps', 'finished_maps', 5),
    ('maps_8', S, 'Frequent Flyer', 'Finish matches on 8 different maps', 'maps', 8),
    ('maps_all', G, 'World Tour', 'Finish a match on all 16 maps', 'maps', 16),
    # in the long run
    ('matches_10', S, 'Regular', 'Finish 10 matches', 'matches', 10),
    ('matches_25', G, 'Veteran', 'Finish 25 matches', 'matches', 25),
    ('wins_5', S, 'Winning Habit', 'Win 5 matches', 'wins', 5),
    ('crates_5', S, 'Treasure Hunter', 'Open 5 loot crates', 'crates', 5),
    ('buy_crate', S, 'Big Spender', 'Buy a loot crate in the launcher', 'bought', 1),
    ('missions_5', S, 'Reliable', 'Complete 5 daily missions', 'missions', 5),
    ('xp_5', S, 'Rising Star', 'Reach level 5', 'level', 5),
    ('xp_7', G, 'PWND Legend', 'Reach level 7', 'level', 7),
    # all of the above
    ('platinum', P, 'PWND!', 'Earn all other trophies', 'trophies', 50),
]

SOLO = ('GameMode_Deathmatch_C', 'GameMode_Pwn_C', 'GameMode_GoldenGun_C')
ZONE = ('GameMode_PwnZone_TeamClassic_C', 'GameMode_PwnZone_TeamDominion_C', 'GameMode_TeamKOTH_C')


def _state(pr):
    t = pr.setdefault('trophies', {})
    return t.setdefault('stats', {}), t.setdefault('unlocked', {})


def add(pr, stat, n=1):
    stats, _ = _state(pr)
    stats[stat] = stats.get(stat, 0) + n


def add_to(pr, stat, what):
    done = _state(pr)[0].setdefault(stat, [])
    if what not in done:
        done.append(what)


def best(pr, stat, n):
    stats, _ = _state(pr)
    stats[stat] = max(stats.get(stat, 0), n)


def _int(e, key):
    try:
        return int(float(e.get(key) or 0))
    except (TypeError, ValueError):
        return 0


def count_match(pr, e, won, characters, match=None):
    """e: the game's result for the player. match: what the server knows about it, {bots, difficulty}."""
    match = match or {}
    if match.get('bots') == 0:
        return                                        # nobody to play against: would give most trophies for free
    mode, map_name = str(e.get('GameMode')), str(e.get('MapName')).removesuffix('_Gold')
    character = characters.get(str(e.get('LoadoutCharacter')).lower(), {}).get('name')
    add(pr, 'matches')
    add(pr, 'wins' if won else 'losses')
    add(pr, 'custom' if e.get('bIsCustomMatch') == 'true' or match.get('custom') else 'quick')
    for stat, key in (('kills', 'Kills'), ('pwns', 'Pwns'), ('assists', 'KillAssists')):
        add(pr, stat, _int(e, key))
    add(pr, 'saves', max(_int(e, 'Saves'), _int(e, 'Revives')))
    best(pr, 'best_kills', _int(e, 'Kills'))
    best(pr, 'best_level', _int(e, 'Level'))
    if mode in QUICK_MODES:
        add_to(pr, 'modes', mode)
    if map_name in FINISHED_MAPS + PROTOTYPE_MAPS:
        add_to(pr, 'maps', map_name)
        if map_name in FINISHED_MAPS:
            add_to(pr, 'finished_maps', map_name)
        else:
            add(pr, 'prototype')
    if character:
        add(pr, 'as_' + character)
    if mode == 'GameMode_TeamGoldRush_C':
        add(pr, 'coin_matches')
    if mode == 'GameMode_PwnBall_C':
        add(pr, 'ball_matches')
    if won:
        if character:
            add_to(pr, 'won_as', character)
        for stat, earned in (('careful_wins', _int(e, 'Deaths') <= 3), ('hard_wins', match.get('difficulty') == HARD),
                             ('solo_wins', mode in SOLO), ('golden_wins', 'GoldenGun' in mode), ('zone_wins', mode in ZONE)):
            if earned:
                add(pr, stat)


def unlock(pr, level, named):
    """Unlock what has been reached. Called before every save."""
    stats, unlocked = _state(pr)
    best(pr, 'level', level)
    if named:
        best(pr, 'named', 1)
    for id_, _, _, _, stat, goal in TROPHIES:
        if id_ not in unlocked and _value(stats, unlocked, stat) >= goal:
            unlocked[id_] = time.strftime('%Y-%m-%d')


def _value(stats, unlocked, stat):
    if stat == 'trophies':
        return len([i for i in unlocked if i != 'platinum'])
    v = stats.get(stat, 0)
    return len(v) if isinstance(v, list) else v


def listing(pr):
    """What the launcher shows."""
    stats, unlocked = _state(pr)
    return [{'id': id_, 'tier': tier, 'title': title, 'text': text, 'goal': goal, 'date': unlocked.get(id_, ''),
             'have': goal if id_ in unlocked else min(goal, _value(stats, unlocked, stat))}
            for id_, tier, title, text, stat, goal in TROPHIES]


def summary(pr):
    _, unlocked = _state(pr)
    titles = {t[0]: t[2] for t in TROPHIES}
    return {'trophies': len(unlocked), 'trophiesTotal': len(TROPHIES),
            'lastTrophy': titles.get(next(reversed(unlocked), None), '')}
