"""Answers of the PWND backend, for one offline player.

handle(method, path, query, body) -> (status, payload). The response shapes were worked out from how the
client parses them; docs/BACKEND_API.md describes them. Player data is kept in pwnd_profile.json (name,
loadouts) and pwnd_progress.json (XP, crates, credits, earned items, daily missions).
"""
import json
import random
import time
import uuid

import trophies
from itemtable import FINISHED_MAPS
from modes import CLASSIC, CUSTOM_ONLY, FLAGS, PLAYABLE, map_for
from names import DEFAULT_NAME, clean_name, shown_name
from paths import GAMEDATA, PROFILE, PROGRESS, SETTINGS
from storage import read_save, write_save
from version import VERSION

USER_ID = '6f1f6c2e-0000-4000-8000-00000000beef'
PLAYER_ID = '6f1f6c2e-0000-4000-8000-00000000cafe'
PRODUCT_ID = '52c36c2d-bfb9-49e5-9488-34865bc3205e'
NOW = time.strftime('%Y-%m-%dT%H:%M:%S', time.gmtime())

USER = {
    'uid': USER_ID,
    'email': 'offline@localhost',
    'firstName': 'Offline',
    'lastName': 'Player',
    'dateOfBirth': '1990-01-01T00:00:00',
    'created': NOW,
    'country': 'US',
    'linkedAccounts': [{'providerType': 'STEAM', 'providerId': '0'}],
    'roles': [],
    'name': DEFAULT_NAME,
    'version': 1,
}

DEFAULT_PLAYER = {
    'uid': PLAYER_ID,
    'userID': USER_ID,
    'productID': PRODUCT_ID,
    'providerId': '0',
    'name': DEFAULT_NAME,
    'version': 1,
    'dateModified': NOW,
    'skillRating': {'rating': 1500.0, 'deviation': 350.0, 'volatility': 0.06},
    'loadouts': [],
}


def load_player():
    p = {**DEFAULT_PLAYER, **(read_save(PROFILE) or {})}
    p['name'] = shown_name(settings().get('player_name'), p.get('name'))
    return p


def save_player(p):
    write_save(PROFILE, p)


_gamedata = {}


def gamedata():
    """Item, loot, map, mode and character ids, generated from the player's game files by setup."""
    if not _gamedata:
        with open(GAMEDATA, encoding='utf-8') as f:
            _gamedata.update(json.load(f))
    return _gamedata


CRATE_ID = 'f2f17e5d-49d0-503a-da3a-35a608dc6601'      # Common Loot Crate (CommonLockBox)
CREDITS_ID = '8c6d521d-41d6-2d39-8f93-3dbab606a02c'    # CreditsCurrency: the coin on the player plate (confirmed in game)
GOLD_ID = 'd1cb12b2-4529-55de-9d59-acb9811eca4c'       # GoldCurrency: premium currency, unused offline
CRATE_PRICE = 500                                     # credits per loot crate (launcher shop / store request)
DUPE_CREDITS = {'Common': 10, 'Uncommon': 25, 'Rare': 60, 'Epic': 150}   # for a crate item you already earned
RARITY_WEIGHT = {'Common': 60, 'Uncommon': 26, 'Rare': 10, 'Epic': 4}


def loot_table():
    return gamedata()['loot']


def inventory():
    """All items, or (unlock_all off) the defaults plus what you've earned from crates.
    Crates and credits are real counts from pwnd_progress.json."""
    ids = gamedata()['items']
    pr = load_progress()
    owned = pr.get('owned', {})
    loot = loot_table()
    unlock_all = settings().get('unlock_all', True)
    out = []
    for i in ids:
        if i in (CRATE_ID, CREDITS_ID, GOLD_ID):
            continue
        if unlock_all or i not in loot:
            out.append({'itemID': i, 'quantity': 1 + int(owned.get(i, 0))})
        elif owned.get(i):
            out.append({'itemID': i, 'quantity': int(owned[i])})
    if int(pr.get('crates', 0)) > 0:
        out.append({'itemID': CRATE_ID, 'quantity': int(pr['crates'])})
    out.append({'itemID': CREDITS_ID, 'quantity': int(pr.get('credits', 0))})
    out.append({'itemID': GOLD_ID, 'quantity': 0})
    return out


def roll_loot(n=3):
    loot = loot_table()
    counts = {}
    for v in loot.values():
        counts[v['rarity']] = counts.get(v['rarity'], 0) + 1
    keys = list(loot)
    return random.choices(keys, weights=[RARITY_WEIGHT[loot[k]['rarity']] / counts[loot[k]['rarity']] for k in keys], k=n)


def buy_crate():
    """-> True if the player could afford it."""
    pr = load_progress()
    if int(pr.get('credits', 0)) < CRATE_PRICE:
        return False
    pr['credits'] = int(pr['credits']) - CRATE_PRICE
    pr['crates'] = int(pr.get('crates', 0)) + 1
    trophies.add(pr, 'bought')
    save_progress(pr)
    return True


def open_crate(crate_id):
    pr = load_progress()
    if crate_id != CRATE_ID or int(pr.get('crates', 0)) <= 0:
        return 400, {'httpStatusCode': 400, 'errorCode': 'NO_CRATES', 'message': 'no crates left'}
    pr['crates'] = int(pr['crates']) - 1
    owned = pr.setdefault('owned', {})
    awarded = roll_loot(3)
    loot = loot_table()
    for i in awarded:
        if int(owned.get(i, 0)) > 0:                       # duplicate of something already earned
            # the reveal shows "DUPLICATE +coins"; pay them for real so they don't vanish on the next refresh
            pr['credits'] = int(pr.get('credits', 0)) + DUPE_CREDITS.get(loot.get(i, {}).get('rarity'), 10)
        owned[i] = int(owned.get(i, 0)) + 1
    trophies.add(pr, 'crates')
    save_progress(pr)
    # the reveal screen builds its cards from "opened" (not "awarded"), so list the loot in both
    items = [{'itemID': i, 'quantity': 1} for i in awarded]
    return 200, {'opened': items, 'awarded': items}


# ---- daily missions -----------------------------------------------------------------
# Tracked by this server (the game reports nothing): matches finished, minutes played,
# Quick Play / Custom matches. A fresh set of 3 is picked every day (UTC).
MISSION_POOL = [
    # name, displayName, description, stat, total, credits
    ('warmup',     'WARM UP',        'Finish 1 match.',                    'matches', 1,  50),
    ('regular',    'REGULAR',        'Finish 3 matches.',                  'matches', 3,  100),
    ('veteran',    'VETERAN',        'Finish 5 matches.',                  'matches', 5,  200),
    ('timeserved', 'TIME SERVED',    'Play 10 minutes of matches.',        'minutes', 10, 100),
    ('marathon',   'MARATHON',       'Play 25 minutes of matches.',        'minutes', 25, 250),
    ('quick',      'QUICK DRAW',     'Finish 2 Quick Play matches.',       'quick',   2,  100),
    ('custom',     'HOUSE RULES',    'Finish a Custom Match.',             'custom',  1,  100),
    ('customs',    'GAME MASTER',    'Finish 3 Custom Matches.',           'custom',  3,  200),
]


def _today():
    return time.strftime('%Y-%m-%d', time.gmtime())


def daily_state(pr):
    d = pr.get('daily')
    if not d or d.get('date') != _today():
        rnd = random.Random(_today())
        picks = rnd.sample(MISSION_POOL, 3)
        d = {'date': _today(), 'missions': [m[0] for m in picks], 'stats': {}, 'claimed': [], 'dismissed': []}
        pr['daily'] = d
    return d


def _mission_uid(name):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, 'pwnd-mission/' + _today() + '/' + name))


def missions_payload():
    pr = load_progress()
    d = daily_state(pr)
    out = []
    pool = {m[0]: m for m in MISSION_POOL}
    for name in d['missions']:
        if name in d['dismissed']:
            continue
        _, disp, desc, stat, total, credits = pool[name]
        desc = desc + ' +Loot crate'
        out.append({'uid': _mission_uid(name), 'player': {'uid': PLAYER_ID},
                    'progress': float(min(total, d['stats'].get(stat, 0))),
                    'mission': {'uid': _mission_uid(name), 'name': name, 'displayName': disp, 'description': desc,
                                'progressTotal': float(total), 'progressType': 'COUNT', 'recurrence': 'DAILY',
                                'missionType': 'DAILY',
                                # the UI sums reward quantities into one coin figure, so only credits are listed;
                                # the bonus loot crate and 250 XP are paid out silently in record_match()
                                'rewards': [{'itemID': CREDITS_ID, 'quantity': credits}]}})
    return out


def record_match(pr, minutes, custom):
    """Add a finished match to today's mission stats; pay out missions that just completed."""
    d = daily_state(pr)
    st = d['stats']
    st['matches'] = st.get('matches', 0) + 1
    st['minutes'] = round(st.get('minutes', 0) + minutes, 2)
    st['custom' if custom else 'quick'] = st.get('custom' if custom else 'quick', 0) + 1
    pool = {m[0]: m for m in MISSION_POOL}
    for name in d['missions']:
        _, disp, desc, stat, total, credits = pool[name]
        if name not in d['claimed'] and st.get(stat, 0) >= total:
            d['claimed'].append(name)
            trophies.add(pr, 'missions')
            pr['credits'] = int(pr.get('credits', 0)) + credits
            pr['crates'] = int(pr.get('crates', 0)) + 1
            pr['experience'] = int(pr.get('experience', 0)) + 250


DEFAULT_SETTINGS = {
    'bot_difficulty': 1,          # game enum: 0 Easy, 1 Medium, 2 Hard, 3 Dynamic, 4 Random, 5 Random per spawn
    'quick_maps': 'finished',     # 'finished' (5 art-complete maps) or 'all' (16, most are grey prototypes)
    'quick_modes': 'classic',     # 'classic' (DM, TDM, Pwn, Team Pwn) or 'all' (11 modes)
    'unlock_all': True,           # False: start with the default cosmetics and earn the rest from loot crates
}
# cumulative XP needed for levels 1..21 (DT_XP_Curve in the game files); +10000 per level after that
XP_CURVE = [0, 1000, 2000, 4000, 7000, 11000, 16000, 22000, 30000, 40000, 50000,
            60000, 70000, 80000, 90000, 100000, 110000, 120000, 130000, 140000, 150000]
WIN_CREDITS, LOSS_CREDITS = 50, 10      # for every match played to the end, in any mode (a draw counts as a loss)
XP_PER_MATCH = 300            # finishing a match
XP_PER_MINUTE = 50            # plus this per minute played (up to 15 minutes)


def settings():
    try:
        with open(SETTINGS, encoding='utf-8-sig') as f:
            return {**DEFAULT_SETTINGS, **json.load(f)}
    except (OSError, ValueError):
        return dict(DEFAULT_SETTINGS)


def load_progress():
    pr = read_save(PROGRESS) or {'experience': 0, 'matches': 0}
    pr.setdefault('crates', 3)        # 3 starter crates
    pr.setdefault('credits', 0)
    pr.setdefault('owned', {})
    return pr


def save_progress(pr):
    trophies.unlock(pr, level_for(int(pr.get('experience', 0))), named=bool(clean_name(settings().get('player_name'))))
    write_save(PROGRESS, pr)


def level_for(xp):
    lvl = 1
    for i, need in enumerate(XP_CURVE):
        if xp >= need:
            lvl = i + 1
    if xp > XP_CURVE[-1]:
        lvl = len(XP_CURVE) + (xp - XP_CURVE[-1]) // 10000
    return int(lvl)


def pay_match_results(events):
    """The patched client reports every finished match through telemetry, one GPE_MatchEnded_Player per player."""
    for e in events if isinstance(events, list) else []:
        if not isinstance(e, dict) or e.get('type') != 'GPE_MatchEnded_Player' or e.get('PlayerID') != PLAYER_ID:
            continue
        if 'true' in (e.get('bIsPlayerBot'), e.get('bIsReplacementPlayerBot')):
            continue
        key = (e.get('MatchGUID'), e.get('timestamp'))
        if key in STATE['paid']:                        # sent again after a lost answer
            continue
        STATE['paid'].add(key)
        won = e.get('bWinningTeam') == 'true'            # in free-for-all everyone is a team of their own
        pr = load_progress()
        pr['credits'] = int(pr['credits']) + (WIN_CREDITS if won else LOSS_CREDITS)
        pr['wins' if won else 'losses'] = int(pr.get('wins' if won else 'losses', 0)) + 1
        match = STATE['match']
        same = match.get('mode') == e.get('GameMode') and match.get('map') == e.get('MapName')       # not Practice
        trophies.count_match(pr, e, won, gamedata()['characters'], match if same else None)
        save_progress(pr)


def credit_finished_matches():
    """Award XP for matches the client joined and has now come back from.
    The game reports no results itself; on returning to the menus it fetches inventory + progression,
    so the first such call 20s+ after joining a match credits it."""
    pr = None
    for gid, joined_at in list(STATE['joined'].items()):
        if gid in STATE['credited'] or time.time() - joined_at < 20:
            continue
        STATE['credited'].add(gid)
        minutes = min(15.0, max(0.0, (time.time() - joined_at - 10) / 60.0))
        pr = pr or load_progress()
        before = level_for(int(pr.get('experience', 0)))
        gain = XP_PER_MATCH + int(XP_PER_MINUTE * minutes)
        pr['experience'] = int(pr.get('experience', 0)) + gain
        pr['matches'] = int(pr.get('matches', 0)) + 1
        pr['last_gain'] = gain
        srv = STATE['servers'].get(gid, {})
        custom = bool(STATE['lobbies'].get(srv.get('lobbyId'), {}).get('isCustomMatch'))
        record_match(pr, minutes, custom)
        # a loot crate for every level gained
        pr['crates'] = int(pr.get('crates', 0)) + max(0, level_for(int(pr['experience'])) - before)
    if pr:
        save_progress(pr)


def handle(method, path, q, body):
    parts = [p for p in path.split('/') if p]
    # Load checks before login. Client errors with "high loads" when
    #   players.total >= players.loadMax  or  players.total >= 6 * servers.serverStatistics.total
    if path == '/players/stats':
        return 200, {'total': 0, 'loadMax': 100000}
    if path == '/servermanagers/stats':
        return 200, {'gameServerStatistics': {'total': 100},
                     'serverStatistics': {'total': 100, 'maxOnline': 1000}}
    if path in ('/lobby/stats', '/matchmaking/stats'):
        return 200, {'total': 0}
    if path == '/login':
        return 200, {'user': USER, 'pingUrls': []}
    if path == '/time':
        return 200, time.strftime('%Y-%m-%dT%H:%M:%S', time.gmtime()).encode()
    if path.startswith('/users/'):
        return 200, USER
    if path == '/players' and method == 'GET':
        if 'providerID' in q:          # Steam friend lookups: nobody else plays
            return 200, []
        return 200, [load_player()]
    if len(parts) >= 2 and parts[0] == 'players':
        sub = parts[2] if len(parts) > 2 else ''
        if sub == '':
            p = load_player()
            if method in ('PUT', 'POST') and isinstance(body, dict):
                p.update(body)
                p['name'] = shown_name(settings().get('player_name'), p.get('name'))
                p['version'] = int(p.get('version', 1)) + 1
                p['dateModified'] = time.strftime('%Y-%m-%dT%H:%M:%S', time.gmtime())
                save_player(p)
            return 200, p
        if sub in ('progression', 'inventory') and method == 'GET':
            credit_finished_matches()
        if sub == 'progression':
            xp = int(load_progress().get('experience', 0))
            return 200, {'experience': xp, 'level': level_for(xp)}
        if sub == 'inventory' and len(parts) >= 5 and parts[4] == 'consume':
            # loot crate: {"opened":[{itemID,quantity}], "awarded":[{itemID,quantity} x3]}
            return open_crate(parts[3])
        if sub == 'inventory':
            return 200, inventory()
        if sub == 'missions':
            if method == 'DELETE' and len(parts) > 3:      # Dismiss button
                pr = load_progress()
                d = daily_state(pr)
                for name in d['missions']:
                    if _mission_uid(name) == parts[3] and name not in d['dismissed']:
                        d['dismissed'].append(name)
                save_progress(pr)
                return 200, {}
            pr = load_progress()
            daily_state(pr)
            save_progress(pr)
            return 200, missions_payload()
        if sub == 'notifications':
            return 200, []
        if sub == 'heartbeat':
            return 200, {}
    if parts[:1] == ['pwnd']:                          # our own: used by the launcher, not by the game
        if parts[1:] == ['version']:
            return 200, {'app': 'pwnd-revival', 'version': VERSION}
        if parts[1:] == ['trophies']:
            return 200, trophies.listing(load_progress())
        ok = buy_crate() if parts[1:] == ['buycrate'] and method == 'POST' else True
        pr = load_progress()
        return 200 if ok else 400, {'ok': ok, 'credits': int(pr['credits']), 'crates': int(pr['crates']),
                                    'price': CRATE_PRICE, 'level': level_for(int(pr.get('experience', 0))), **trophies.summary(pr)}
    if parts[:2] == ['market', 'purchases']:          # crate store: /market/purchases/<player>?itemID=&costItemID=
        if (q.get('itemID') or [''])[0].lower() != CRATE_ID or not buy_crate():
            return 400, {'httpStatusCode': 400, 'errorCode': 'INSUFFICIENT_FUNDS', 'message': 'not enough credits'}
        return 200, {}
    if path == '/telemetry/events':
        pay_match_results(body)
        return 200, {}
    r = match_routes(method, parts, q, body)
    if r is not None:
        return r
    if parts and parts[0] == 'parties':
        # solo party: remember it, with ourselves as the only member
        parties = STATE['parties']
        if len(parts) == 1 and method == 'GET':          # /parties?playerId=
            return 200, list(parties.values())[-1:]
        pid = parts[1] if len(parts) > 1 else (body or {}).get('uid') or str(uuid.uuid4())
        party = parties.get(pid) or {'uid': pid, 'version': 1, 'leaderId': PLAYER_ID, 'state': 'IDLE',
                                     'data': '{}', 'invitedPlayerIds': [], 'chatChannels': []}
        if method in ('POST', 'PUT') and isinstance(body, dict) and len(parts) <= 2:
            party.update({k: v for k, v in body.items() if v is not None})
            party['version'] = int(party.get('version') or 1) + (1 if pid in parties else 0)
        party['members'] = [{'uid': PLAYER_ID, 'playerId': PLAYER_ID, 'state': party.get('state', 'IDLE'),
                             'name': load_player()['name'], 'voice': False}]
        if method == 'DELETE' and len(parts) == 2:
            parties.pop(pid, None)
            return 200, {}
        parties[pid] = party
        return 200, party
    return 200, {}                                     # telemetry and anything we don't know


# ---------------------------------------------------------------------------
# Matchmaking / lobbies / game servers, faked so Quick, Ranked and Custom matches
# become local bot matches.
# The client joins a match with the console command  "open <netAddress>:<port>?playerId=..."
# once the lobby is IN_MATCH and the game server is AWAITING_PLAYERS or later. We hand it a
# local map URL as netAddress, so "open" loads the map here with bots filling the empty slots.
DEFAULT_PLAYERS = 8     # you + 7 bots
MATCHMAKER_ID = '66a60ce7-ebdc-41a5-acd1-175b39ce2cd6'
QUICK_LOBBY_SECONDS = 30   # Quick Play: time in the lobby to pick a character (readying up starts sooner)


def quick_matches():
    """-> {game mode class: [maps it can be played on]} for Quick Play."""
    st, data = settings(), gamedata()
    maps = [p for p in data['maps'].values() if st.get('quick_maps') == 'all' or _asset(p) in FINISHED_MAPS]
    out = {}
    for mode in data['modes'].values():
        name = _class(mode)
        if name in (PLAYABLE if st.get('quick_modes') == 'all' else CLASSIC) and name not in CUSTOM_ONLY:
            out[mode] = [m for m in maps if fits(mode, m)]
    return {mode: where for mode, where in out.items() if where}


def _asset(path):
    return path.rsplit('/', 1)[-1]


def _class(mode):
    return mode.rsplit('.', 1)[-1]


def _about(server):
    """What the match result doesn't say, taken from the map URL."""
    path, *options = server['netAddress'].split('?')
    opts = dict(o.split('=', 1) for o in options if '=' in o)
    return {'map': _asset(path), 'mode': _class(opts.get('game', '')), 'bots': int(opts.get('PlayerBotAutoFillSize', 0)),
            'difficulty': int(opts.get('PlayerBotDifficulty', 0)),
            'custom': bool(STATE['lobbies'].get(server.get('lobbyId'), {}).get('isCustomMatch'))}


def fits(mode, map_path):
    """Does the map have what the mode needs (a hill, a cash machine...)?"""
    only = PLAYABLE.get(_class(mode))
    return not only or _asset(map_path) in only


def pick_match(mode=None, map_path=None):
    """Fill in a random mode and map. If both were chosen but don't go together, the mode wins: without its
    objective it could never be won."""
    matches, every_map = quick_matches(), [*gamedata()['maps'].values(), FLAGS]
    if not mode:
        mode = random.choice([m for m, where in matches.items() if not map_path or map_path in where]
                             or [m for m in matches if _class(m) in CLASSIC])
    if map_path and fits(mode, map_path):
        return mode, map_path
    return mode, random.choice(matches.get(mode) or [m for m in every_map if fits(mode, m)] or every_map)


# matches in progress; a restart forgets them, which is fine
STATE = {'tickets': {}, 'lobbies': {}, 'servers': {}, 'created': {}, 'joined': {}, 'credited': set(), 'paid': set(), 'match': {},
         'start_at': {}, 'ready_at': {}, 'parties': {}}

NOTES = []                # lines for the server log


def _now():
    return time.strftime('%Y-%m-%dT%H:%M:%S', time.gmtime())


def _resolve(value, table):
    """GUID, bare asset name (PM_Holtz_Master) or full /Game/ path -> full path."""
    v = str(value or '').strip()
    if not v:
        return None
    if v.lower() in table:
        return table[v.lower()]
    if v.startswith('/Game/'):
        return v
    for path in table.values():
        tail = path.rsplit('/', 1)[-1]
        if tail.split('.')[0].lower() == v.lower():
            return path
    return None


SP_FIELDS = [('characterId', 'SPCharacter'), ('characterSkinId', 'SPCharacterSkin'), ('weaponId', 'SPWeapon'),
             ('weaponSkinId', 'SPWeaponSkin'), ('primaryAbilityId', 'SPPrimaryAbility'),
             ('secondaryAbilityId', 'SPSecondaryAbility'), ('perkId', 'SPPerk'), ('pwnId', 'SPPwn'),
             ('pwnStampId', 'SPPwnStamp'), ('reviveId', 'SPRevive'), ('pwnVoiceLineId', 'SPCustomPwnLine')]


def _loadout_opts(loadout):
    """Your lobby loadout as the game's own practice options (?SPCharacter=<32 hex> ...), so you spawn as the
    character you picked instead of the default Hank."""
    out = ''
    for key, opt in SP_FIELDS:
        g = str((loadout or {}).get(key) or '').replace('-', '').upper()
        if len(g) == 32 and g != '0' * 32:
            out += f'?{opt}={g}'
    return out


def _match_url(lobby_settings, loadout=None):
    data = gamedata()
    # on Start Match the host appends its lobby bot choice to the map:
    #   "PM_Holtz_Master?bAllowReplacementPlayerBots=true?PlayerBotAutoFillSize=9?PlayerBotDifficulty=2"
    map_value, _, map_opts = str(lobby_settings.get('map') or '').partition('?')
    opts = dict(o.split('=', 1) for o in map_opts.split('?') if '=' in o)
    md, mp = pick_match(_resolve(lobby_settings.get('gameMode'), data['modes']), _resolve(map_value, data['maps']))
    players = int(lobby_settings.get('maxPlayers') or 0) or DEFAULT_PLAYERS
    # the custom lobby's AUTO-FILL BOTS dropdown arrives only as autoBalanceTeams (false = Disabled)
    bots = players - 1 if lobby_settings.get('autoBalanceTeams', True) else 0
    difficulty = int(settings().get('bot_difficulty', 1))
    if 'PlayerBotDifficulty' in opts:                       # the lobby's AUTO-FILL BOTS choice wins
        difficulty = int(opts['PlayerBotDifficulty'])
    if 'PlayerBotAutoFillSize' in opts:
        bots = int(opts['PlayerBotAutoFillSize'])
    extra = ''
    goal = int(lobby_settings.get('matchScoreGoal') or 0)
    secs = int(lobby_settings.get('matchTime') or 0)
    if goal > 0:
        extra += f'?GoalScore={goal}'
    if secs > 0:
        extra += f'?MatchDurationSeconds={secs}'
    # the trailing ?pwndport option absorbs the ":<port>" the client appends to netAddress
    extra += _loadout_opts(loadout)
    return (f'{map_for(md, mp)}?game={md}?bAllowReplacementPlayerBots=true'
            f'?PlayerBotAutoFillSize={bots}?PlayerBotDifficulty={difficulty}{extra}?pwndport')


def _member(lobby_id, body=None):
    # lobby member: {uid, lobbyID, team, dateModified, state:{loadout, ready, genericInfo}, player:<full player record>}
    pl = load_player()
    loadout = (pl.get('loadouts') or [None])[0] or pl.get('defaultLoadout') or {}
    state = {'loadout': loadout, 'ready': False, 'genericInfo': '{}'}
    if isinstance(body, dict):
        st = body.get('state') if isinstance(body.get('state'), dict) else body
        state.update({k: v for k, v in st.items() if k in ('loadout', 'ready', 'genericInfo') and v is not None})
    return {'uid': PLAYER_ID, 'lobbyID': lobby_id, 'team': int((body or {}).get('team') or 0) if isinstance(body, dict) else 0,
            'dateModified': _now(), 'state': state, 'player': pl}


BOT_NAMES = ['Warpath', 'Onslaught', 'Sidewinder', 'Maximus', 'Barrage', 'Spider', 'Recoil', 'Grinder', 'Zeus',
             'Menace', 'Predator', 'Rumble', 'Ultra', 'Divebomb', 'Overdrive']


def _filler(lobby_id, i, team):
    """A stand-in lobby member so a matchmade lobby looks full (the game fills those slots with its bots)."""
    uid = str(uuid.uuid5(uuid.NAMESPACE_URL, f'pwnd-filler/{lobby_id}/{i}'))
    chars = gamedata()['characters']
    character = random.Random(uid).choice(sorted(chars))
    loadout = {f: '00000000-0000-0000-0000-000000000000' for f, _ in SP_FIELDS}
    loadout.update(characterId=character, characterSkinId=chars[character]['skin'])
    pl = {**DEFAULT_PLAYER, 'uid': uid, 'userID': uid, 'name': BOT_NAMES[i % len(BOT_NAMES)], 'loadouts': []}
    return {'uid': uid, 'lobbyID': lobby_id, 'team': team, 'dateModified': _now(),
            'state': {'loadout': loadout, 'ready': True, 'genericInfo': '{}'}, 'player': pl}


def _new_lobby(settings, custom, in_match, lid=None, creator=None):
    lid = lid or str(uuid.uuid4())
    mode, map_path = pick_match()
    s = {'autoBalanceTeams': True, 'map': map_path, 'gameMode': mode,
         'matchScoreGoal': 0, 'matchTime': 0, 'maxPlayers': DEFAULT_PLAYERS, 'timeToStart': None,
         'visibility': 'PUBLIC', 'customData': '', 'invitedPlayerIds': []}
    if isinstance(settings, dict):
        s.update({k: v for k, v in settings.items() if v not in (None, '', '00000000-0000-0000-0000-000000000000')})
    # the client only acts as host (and sends its bot options on Start Match) when creatorID is its USER id
    lobby = {'uid': lid, 'version': 1, 'creatorID': creator or PLAYER_ID,
             'currentState': 'IN_MATCH' if in_match else 'WAITING', 'gameServerId': str(uuid.uuid4()),
             'isCustomMatch': custom, 'lobbySettings': s, 'members': [_member(lid)], 'chatChannels': []}
    STATE['lobbies'][lid] = lobby
    STATE['created'][lid] = time.time()
    _server_for(lobby)
    return lobby


def _server_for(lobby):
    gid = lobby['gameServerId']
    STATE['servers'][gid] = {'uid': gid, 'version': 1, 'dateModified': _now(), 'lobbyId': lobby['uid'],
                             'netAddress': _match_url(lobby['lobbySettings'],
                                                      ((lobby.get('members') or [{}])[0].get('state') or {}).get('loadout')),
                             'port': 7777,
                             'status': 'IN_PROGRESS' if lobby['currentState'] == 'IN_MATCH' else 'STARTING'}
    return STATE['servers'][gid]


def _fill_lobby(lobby):
    n = int(lobby['lobbySettings'].get('maxPlayers') or DEFAULT_PLAYERS)
    lobby['members'] = lobby['members'][:1] + [_filler(lobby['uid'], i, (i + 1) % 2) for i in range(n - 1)]


def _tick(lobby):
    """Quick Play lobbies go IN_MATCH when their countdown ends, or 3s after you ready up."""
    at = STATE['start_at'].get(lobby['uid'])
    if at is None or lobby['currentState'] == 'IN_MATCH' or not lobby.get('members'):
        return
    m = lobby['members'][0]
    if (m.get('state') or {}).get('ready'):
        at = min(at, STATE['ready_at'].setdefault(lobby['uid'], time.time() + 3))
    if time.time() >= at:
        lobby['currentState'] = 'IN_MATCH'
        lobby['version'] += 1
        _server_for(lobby)
    elif time.time() >= at - 5 and lobby['currentState'] != 'STARTING':
        lobby['currentState'] = 'STARTING'
        lobby['version'] += 1


def _public(d):
    return {k: v for k, v in d.items() if not k.startswith('_')}


def _missing(what):
    return 404, {'httpStatusCode': 404, 'errorCode': 'NOT_FOUND', 'message': f'no {what}'}


def match_routes(method, parts, q, body):
    if not parts:
        return None
    root = parts[0]
    # --- matchmaking tickets (Quick / Ranked) ---
    if root == 'matchmaking' and parts[1:2] != ['stats']:
        if method == 'POST' and len(parts) == 1:
            t = dict(body) if isinstance(body, dict) else {}
            # matchmade lobby: a short pre-match phase so the lobby screen (character select) shows first
            # creatorID = the matchmaking service's fixed id: the client only treats a lobby as matchmade (closes the
            # "searching for match" overlay and shows the lobby/character select) when it sees this creator
            lobby = _new_lobby(None, False, False, creator=MATCHMAKER_ID)
            lobby['currentState'] = 'WAITING'          # lobby screen (character select); STARTING = final countdown
            lobby['_fill'] = True
            lobby['lobbySettings']['timeToStart'] = time.strftime('%Y-%m-%dT%H:%M:%S', time.gmtime(time.time() + QUICK_LOBBY_SECONDS))
            STATE['start_at'][lobby['uid']] = time.time() + QUICK_LOBBY_SECONDS
            t.update(uid=t.get('uid') or str(uuid.uuid4()), version=1, dateModified=_now(), startTime=_now(),
                     lobbyId=lobby['uid'], status='SEARCHING')
            t['_polls'] = 0
            # client sends these as strings but parses them back with asInt(), which throws on strings
            for k in ('maximumTeamSize', 'numPlayersDesired'):
                try:
                    t[k] = int(t.get(k) or 0)
                except (TypeError, ValueError):
                    t[k] = 0
            # size the bot match to what the client asked for (matchSize search parameter)
            for sp in t.get('searchParameters') or []:
                p = sp.get('parameter') or {}
                if p.get('name') == 'matchSize' and str(p.get('value', '')).isdigit():
                    lobby['lobbySettings']['maxPlayers'] = int(p['value'])
                    _server_for(lobby)
            _fill_lobby(lobby)
            STATE['tickets'][t['uid']] = t
            return 200, _public(t)
        if method == 'GET' and len(parts) == 1:       # /matchmaking?playerId=&maxResults=1
            return 200, [_public(t) for t in list(STATE['tickets'].values())[-1:]]
        if method == 'DELETE':
            STATE['tickets'].pop(parts[1], None)
            return 200, {}
        t = STATE['tickets'].get(parts[1])
        if t is None:
            return _missing('ticket')
        if method in ('PUT', 'POST') and isinstance(body, dict):
            t.update(body)
        t['_polls'] = t.get('_polls', 0) + 1
        if t['status'] == 'SEARCHING' and t['_polls'] >= 2:      # SEARCHING -> MATCH_FOUND -> LOBBY_CREATED
            t['status'] = 'MATCH_FOUND'
            t['version'] += 1
            t['dateModified'] = _now()
        elif t['status'] == 'MATCH_FOUND' and t['_polls'] >= 3:
            t['status'] = 'LOBBY_CREATED'
            t['version'] += 1
            t['dateModified'] = _now()
            STATE['created'][t['lobbyId']] = time.time()   # keep the lobby "fresh" for lobbymember lookups
        return 200, _public(t)
    # --- lobbies (Custom matches, and the lobby behind a matchmaking ticket) ---
    if root == 'lobby' and parts[1:2] != ['stats']:
        if len(parts) == 1:
            if method == 'POST':                       # create a custom lobby
                b = body if isinstance(body, dict) else {}
                return 200, _public(_new_lobby(b.get('lobbySettings', b), True, False, b.get('uid'), b.get('creatorID')))
            return 200, [l for l in STATE['lobbies'].values() if l['isCustomMatch']]
        lobby = STATE['lobbies'].get(parts[1])
        if lobby is None:
            return _missing('lobby')
        _tick(lobby)
        sub = parts[2] if len(parts) > 2 else ''
        if sub == 'settings' and isinstance(body, dict):
            lobby['lobbySettings'].update(body.get('lobbySettings', body))
            # Start Match (host): the map now carries "?...bot options"; that is the go signal
            if '?' in str(lobby['lobbySettings'].get('map', '')):
                lobby['currentState'] = 'IN_MATCH'
            _server_for(lobby)
        elif sub == 'start':
            lobby['currentState'] = 'IN_MATCH'
            _server_for(lobby)
        elif sub == 'member':
            lobby['members'] = [] if method == 'DELETE' else [_member(lobby['uid'], body)]
            if lobby.get('_fill') and lobby['members']:
                _fill_lobby(lobby)
            if method == 'DELETE':                       # left the lobby: never start this match
                STATE['start_at'].pop(lobby['uid'], None)
            # no real players to wait for: once the host is ready the (fake) server starts the match;
            # the client is already polling the lobby + game server and connects when it sees IN_MATCH
            # (only when the client isn't acting as host; as host it sends Start Match itself)
            if (lobby['members'] and lobby['members'][0]['state'].get('ready') and lobby['currentState'] != 'IN_MATCH'
                    and lobby.get('creatorID') != USER_ID and lobby.get('isCustomMatch')):
                lobby['currentState'] = 'IN_MATCH'
                _server_for(lobby)
        elif sub == '' and method == 'DELETE':
            STATE['lobbies'].pop(parts[1], None)
            return 200, {}
        lobby['version'] += 1
        return 200, _public(lobby)
    if root == 'lobbymember':                         # /lobbymember/<playerId>/lobby -> the lobby we're in
        # only a lobby made in the last 2 minutes, so a restarted client doesn't rejoin an old match
        fresh = [l for l in STATE['lobbies'].values() if time.time() - STATE['created'].get(l['uid'], 0) < 120
                 and l['gameServerId'] not in STATE['joined']]
        return (200, _public(fresh[-1])) if fresh else _missing('lobby')
    # --- game servers ---
    if root == 'gameservers' and len(parts) >= 2:
        s = STATE['servers'].get(parts[1])
        if s and s.get('lobbyId') in STATE['lobbies']:
            _tick(STATE['lobbies'][s['lobbyId']])
            s = STATE['servers'].get(parts[1])
        if s and s['status'] == 'IN_PROGRESS':
            if parts[1] not in STATE['joined']:
                STATE['joined'][parts[1]] = time.time()      # connecting; don't hand this lobby out again
                NOTES.append('match: ' + s['netAddress'].split('?bAllow')[0])
                STATE['match'].update(_about(s))
        return (200, s) if s else _missing('server')
    return None
