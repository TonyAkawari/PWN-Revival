import glob
import json
import os
import threading
import time
import unittest
import urllib.error
import urllib.request
from unittest import mock

from helpers import CTF, NEONY, TEAM_PWN, VEX, WATTS, fresh_data

import paths
import redact
import server
import storage

ME = '/players/6f1f6c2e-0000-4000-8000-00000000cafe'


class Saves(unittest.TestCase):
    def setUp(self):
        self.r = fresh_data()

    def test_damaged_save_comes_back_from_backup(self):
        storage.write_save(paths.PROGRESS, {'experience': 100})
        storage.write_save(paths.PROGRESS, {'experience': 200})       # backs up the 100
        with open(paths.PROGRESS, 'w') as f:
            f.write('{"experien')
        self.assertEqual(storage.read_save(paths.PROGRESS), {'experience': 100})
        self.assertTrue(glob.glob(paths.PROGRESS + '.damaged-*'))

    def test_damaged_save_without_backup_is_never_a_new_player(self):
        with open(paths.PROGRESS, 'w') as f:
            f.write('')
        with self.assertRaises(RuntimeError):
            self.r.load_progress()
        self.assertTrue(os.path.exists(paths.PROGRESS))

    def test_backups_are_limited(self):
        with mock.patch.object(storage, 'EVERY', -1), mock.patch.object(storage.time, 'strftime') as t:
            for i in range(30):
                t.return_value = f'pwnd_progress-20260101-{i:06d}.json'
                storage.write_save(paths.PROGRESS, {'n': i})
        self.assertEqual(len(storage.backups(paths.PROGRESS)), storage.KEEP)


class Economy(unittest.TestCase):
    def setUp(self):
        self.r = fresh_data(unlock_all=False)

    def count(self, item):
        return {i['itemID']: i['quantity'] for i in self.r.handle('GET', ME + '/inventory', {}, None)[1]}.get(item, 0)

    def test_buying_a_crate(self):
        self.r.save_progress({'credits': 700, 'crates': 0})
        self.assertEqual(self.r.handle('POST', '/pwnd/buycrate', {}, None)[0], 200)
        self.assertEqual((self.count(self.r.CREDITS_ID), self.count(self.r.CRATE_ID)), (200, 1))
        status, answer = self.r.handle('POST', '/pwnd/buycrate', {}, None)
        self.assertEqual((status, answer['ok'], answer['credits'], answer['crates']), (400, False, 200, 1))

    def test_opening_a_crate(self):
        self.r.save_progress({'crates': 1})
        with mock.patch.object(self.r, 'roll_loot', return_value=['loot-0', 'loot-0', 'loot-9']):
            status, answer = self.r.handle('POST', f'{ME}/inventory/{self.r.CRATE_ID}/consume', {}, None)
        self.assertEqual((status, len(answer['opened'])), (200, 3))
        self.assertEqual(self.count('loot-0'), 2)
        self.assertEqual(self.count('loot-1'), 0)                     # EARN: not won yet
        self.assertEqual(self.count(self.r.CREDITS_ID), 10)           # the duplicate paid out
        self.assertEqual(self.r.handle('POST', f'{ME}/inventory/{self.r.CRATE_ID}/consume', {}, None)[0], 400)

    def result(self, mode='GameMode_TeamPwn_C', stamp=1, player=None, bot='false', **won):
        e = {'type': 'GPE_MatchEnded_Player', 'PlayerID': player or self.r.PLAYER_ID, 'GameMode': mode, 'MatchGUID': 'm',
             'timestamp': stamp, 'bIsPlayerBot': bot, 'bIsReplacementPlayerBot': 'false',
             'bWinningTeam': 'false', 'bWinningPlayer': 'false', **won}
        self.r.handle('POST', '/telemetry/events', {}, [{'type': 'GPE_MatchEnded'}, e])
        return self.r.load_progress()['credits']

    def test_win_pays_50_and_loss_pays_10(self):
        self.assertEqual(self.result(stamp=1, bWinningTeam='true'), 50)
        self.assertEqual(self.result(stamp=1, bWinningTeam='true'), 50)                # the same report again
        self.assertEqual(self.result(stamp=2), 60)
        self.assertEqual(self.result('GameMode_Deathmatch_C', 3, bWinningTeam='true'), 110)
        self.assertEqual(self.result('GameMode_Deathmatch_C', 4), 120)
        self.assertEqual(self.result(stamp=5, player='someone', bWinningTeam='true'), 120)
        self.assertEqual(self.result(stamp=6, bot='true', bWinningTeam='true'), 120)

    def unlocked(self):
        return {t['id'] for t in self.r.handle('GET', '/pwnd/trophies', {}, None)[1] if t['date']}

    def test_trophies_of_a_match(self):
        self.result('GameMode_TeamPwn_C', 1, bWinningTeam='true', Kills='6', Deaths='2', Pwns='1', Saves='0', Level='3',
                    MapName='PM_Watts_Master', LoadoutCharacter=VEX, bIsCustomMatch='false')
        self.assertEqual(self.unlocked(), {'first_match', 'first_win', 'first_kill', 'first_pwn', 'quick', 'streak_5',
                                           'match_level', 'careful', 'vex', 'prototype'})
        wallet = self.r.handle('GET', '/pwnd/wallet', {}, None)[1]
        self.assertEqual((wallet['trophies'], wallet['trophiesTotal']), (10, 51))

    def test_match_without_bots_gives_no_trophies(self):
        self.r.STATE['match'].update(map='PM_Watts_Master', mode='GameMode_TeamPwn_C', bots=0)
        self.result(stamp=1, bWinningTeam='true', MapName='PM_Watts_Master')
        self.assertEqual(self.unlocked(), set())

    def test_every_trophy_can_be_earned(self):
        import trophies
        r, tier = self.r, [t[1] for t in trophies.TROPHIES]
        self.assertEqual(len({t[0] for t in trophies.TROPHIES}), len(tier))
        self.assertEqual((tier.count('platinum'), len(tier)), (1, 51))
        self.assertEqual(trophies.TROPHIES[-1][5], len(tier) - 1)
        with open(paths.SETTINGS, 'w') as f:
            json.dump({'player_name': 'Me'}, f)
        r.gamedata()['characters'].update({str(i): {'name': n} for i, n in enumerate(('LAW', 'SPLICE', 'ITO'))})
        characters, maps = list(r.gamedata()['characters']), trophies.FINISHED_MAPS + trophies.PROTOTYPE_MAPS
        r.save_progress({'credits': 500, 'crates': 5, 'experience': 16000})
        r.handle('POST', '/pwnd/buycrate', {}, None)
        for _ in range(5):
            r.handle('POST', f'{ME}/inventory/{r.CRATE_ID}/consume', {}, None)
        pr = r.load_progress()
        trophies.add(pr, 'missions', 5)
        r.save_progress(pr)
        for i in range(25):
            self.assertNotIn('platinum', self.unlocked())
            mode, where = trophies.QUICK_MODES[i % 11], maps[i % 16]
            r.STATE['match'].update(map=where, mode=mode, bots=5, difficulty=2, custom=i % 2 == 0)
            self.result(mode, 100 + i, bWinningTeam='true' if i else 'false', MapName=where, Kills='10', Pwns='1', Saves='1',
                        KillAssists='1', Level='3', Deaths='3', LoadoutCharacter=characters[i % 5])
        self.assertEqual(self.unlocked(), {t[0] for t in trophies.TROPHIES})

    def test_new_name_keeps_all_progress(self):
        self.r.save_progress({'experience': 4321, 'credits': 77, 'crates': 5, 'owned': {'loot-1': 2}})
        self.r.save_progress(self.r.load_progress())
        before = self.r.load_progress()
        for name in ('First', 'Second', ''):
            with open(paths.SETTINGS, 'w') as f:
                json.dump({'player_name': name}, f)
            self.r.handle('PUT', ME, {}, {'name': 'PC-' + 'AB12' * 8})                # what the game does at login
            self.assertEqual(self.r.load_progress(), before)

    def test_finished_match_pays_xp_and_missions_once(self):
        r = self.r
        pr = r.load_progress()
        pr['daily'] = {'date': r._today(), 'missions': ['warmup', 'custom', 'veteran'], 'stats': {}, 'claimed': [], 'dismissed': []}
        r.save_progress(pr)
        r.STATE['lobbies']['L'] = {'isCustomMatch': True}
        r.STATE['servers']['S'] = {'lobbyId': 'L'}
        r.STATE['joined']['S'] = time.time() - 130                    # joined 2 min 10 s ago
        for _ in range(3):
            r.handle('GET', ME + '/progression', {}, None)
        pr = r.load_progress()
        # 300 + 2 min * 50, plus 250 for each of the two missions this finished
        self.assertEqual((pr['experience'], pr['matches'], pr['credits']), (900, 1, 150))
        self.assertEqual(pr['crates'], 3 + 2)
        shown = {m['mission']['name']: m['progress'] for m in r.handle('GET', ME + '/missions', {}, None)[1]}
        self.assertEqual(shown, {'warmup': 1.0, 'custom': 1.0, 'veteran': 1.0})


class Matches(unittest.TestCase):
    def setUp(self):
        self.r = fresh_data(quick_maps='finished', quick_modes='classic', bot_difficulty=2)

    def address(self, lobby):
        return self.r.handle('GET', '/gameservers/' + lobby['gameServerId'], {}, None)[1]['netAddress']

    def test_quick_play(self):
        r = self.r
        _, t = r.handle('POST', '/matchmaking', {}, {'maximumTeamSize': '3', 'numPlayersDesired': '5', 'searchParameters': [
            {'parameter': {'name': 'matchSize', 'value': '6'}}]})
        self.assertIsInstance(t['maximumTeamSize'], int)              # the client can't parse a string here
        seen = [r.handle('GET', '/matchmaking/' + t['uid'], {}, None)[1]['status'] for _ in range(3)]
        self.assertEqual(seen, ['SEARCHING', 'MATCH_FOUND', 'LOBBY_CREATED'])
        path = '/lobby/' + t['lobbyId']
        _, lobby = r.handle('GET', path, {}, None)
        self.assertEqual((lobby['currentState'], lobby['creatorID'], len(lobby['members'])), ('WAITING', r.MATCHMAKER_ID, 6))
        self.assertTrue(all(m['state']['loadout']['characterId'] for m in lobby['members'][1:]))
        r.handle('PUT', path + '/member/me/state', {}, {'loadout': {'characterId': VEX}, 'ready': True, 'genericInfo': '{}'})
        r.handle('GET', path, {}, None)
        r.STATE['ready_at'][t['lobbyId']] = 0
        self.assertEqual(r.handle('GET', path, {}, None)[1]['currentState'], 'IN_MATCH')
        url = self.address(lobby)
        self.assertTrue(url.startswith(NEONY + '?game=' + TEAM_PWN))  # only finished maps, only classic modes
        for part in ('?PlayerBotAutoFillSize=5?', '?PlayerBotDifficulty=2?', '?SPCharacter=' + VEX.replace('-', '')):
            self.assertIn(part, url)

    def test_modes_only_on_maps_that_have_their_objective(self):
        r = fresh_data(quick_maps='all', quick_modes='all')
        base = '/Game/Blueprints/GameModes/'
        koth, gold = (f'{base}{n}.{n}_C' for n in ('GameMode_TeamKOTH', 'GameMode_TeamGoldRush'))
        flash = '/Game/Levels/Release/FlashPoint/PM_FlashPoint_Master'
        r.gamedata()['modes'].update(g3=koth, g4=gold)
        r.gamedata()['maps'].update(m3=flash)
        self.assertEqual(r.quick_matches(), {TEAM_PWN: [NEONY, WATTS, flash], koth: [flash], gold: [NEONY]})      # no CTF
        for _ in range(60):
            mode, where = r.pick_match()
            self.assertIn(where, r.quick_matches()[mode])
        self.assertEqual(r.pick_match(CTF, WATTS), (CTF, r.FLAGS))            # the only map with flags
        gun = f'{base}GameMode_GoldenGun.GameMode_GoldenGun_C'
        self.assertEqual(r.map_for(gun, WATTS), WATTS + '_Gold')              # a copy of the map with golden guns
        self.assertEqual(r.map_for(TEAM_PWN, WATTS), WATTS)
        self.assertEqual({r.pick_match(map_path=WATTS) for _ in range(20)}, {(TEAM_PWN, WATTS)})
        self.assertEqual(r.pick_match(TEAM_PWN, WATTS), (TEAM_PWN, WATTS))    # a custom match stays as chosen,
        self.assertEqual(r.pick_match(koth, WATTS), (koth, flash))            # unless it could never be won

    def test_leaving_the_lobby_cancels_the_match(self):
        r = self.r
        _, t = r.handle('POST', '/matchmaking', {}, {})
        r.handle('DELETE', f'/lobby/{t["lobbyId"]}/member/me', {}, None)
        self.assertNotIn(t['lobbyId'], r.STATE['start_at'])

    def custom(self, **settings):
        s = {'map': 'PM_Watts_Master', 'gameMode': TEAM_PWN, 'maxPlayers': 10, 'matchScoreGoal': 5, 'matchTime': 300, **settings}
        _, lobby = self.r.handle('POST', '/lobby', {}, {'uid': 'mine', 'creatorID': self.r.USER_ID, 'lobbySettings': s})
        self.assertEqual((lobby['uid'], lobby['creatorID']), ('mine', self.r.USER_ID))
        self.r.handle('PUT', '/lobby/mine/member/me/state', {}, {'loadout': {'characterId': VEX}, 'ready': True})
        self.assertEqual(self.r.handle('GET', '/lobby/mine', {}, None)[1]['currentState'], 'WAITING')   # host starts it
        self.r.handle('POST', '/lobby/mine/start', {}, None)
        return self.address(lobby)

    def test_custom_match(self):
        url = self.custom(map='PM_Watts_Master?bAllowReplacementPlayerBots=true?PlayerBotAutoFillSize=9?PlayerBotDifficulty=4',
                          autoBalanceTeams=True)
        self.assertTrue(url.startswith(f'{WATTS}?game={TEAM_PWN}?'))
        for part in ('AutoFillSize=9?', 'BotDifficulty=4?', 'GoalScore=5?', 'MatchDurationSeconds=300?', 'SPCharacter=' + VEX.replace('-', '')):
            self.assertIn(part, url)

    def test_custom_match_without_bots(self):
        self.assertIn('AutoFillSize=0?', self.custom(autoBalanceTeams=False))


class Names(unittest.TestCase):
    def login_as(self, client_name, **settings):
        r = fresh_data(**settings)
        _, p = r.handle('PUT', ME, {}, {'name': client_name})
        self.assertEqual(r.handle('GET', ME, {}, None)[1]['name'], p['name'])
        return r, p['name']

    def test_steam_name_is_kept(self):
        self.assertEqual(self.login_as('Some One')[1], 'Some One')

    def test_no_steam_never_shows_the_computer_name(self):
        self.assertEqual(self.login_as('MY-PC-' + 'EA8B' * 8)[1], 'Player')

    def test_chosen_name_wins(self):
        self.assertEqual(self.login_as('Some One', player_name='  Zoë  %s the?Great=1 ')[1], 'Zoë s theGreat1')


class Http(unittest.TestCase):
    def setUp(self):
        fresh_data()
        self.srv = server.Server(('127.0.0.1', 0), server.Handler)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.url = 'http://127.0.0.1:%d' % self.srv.server_address[1]

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()

    def get(self, path, **headers):
        with urllib.request.urlopen(urllib.request.Request(self.url + path, headers=headers)) as f:
            return json.load(f)

    def test_requests_at_the_same_time_keep_the_save(self):
        """The bug that once wiped a player's progress: many requests at once around the end of a match."""
        storage.write_save(paths.PROGRESS, {'experience': 5000, 'credits': 100})
        errors = []

        def hammer(path):
            try:
                for _ in range(15):
                    self.get(path)
            except Exception as e:
                errors.append(e)
        threads = [threading.Thread(target=hammer, args=(p,)) for p in
                   [ME + '/missions', ME + '/inventory', ME + '/progression'] * 3]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual(errors, [])
        pr = storage.read_save(paths.PROGRESS)
        self.assertEqual((pr['experience'], pr['credits']), (5000, 100))

    def test_log_holds_nothing_private(self):
        server.verbose = True
        try:
            self.get('/WindowsEngine.ini/login?version=1', Authorization='STM c2VjcmV0c2VjcmV0c2VjcmV0')
            self.get('/players?providerID=76561198000000001&maxResults=1')
        finally:
            server.verbose = False
        with open(paths.LOG) as f:
            text = f.read()
        self.assertIn('/login', text)
        for secret in ('c2VjcmV0', '76561198000000001', 'offline@localhost'):
            self.assertNotIn(secret, text)

    def test_junk_in_front_of_paths(self):
        for junk in ('', '/WindowsEngine.ini', '/DefaultEngine.ini'):
            self.assertIn('user', self.get(junk + '/login?version=1'))

    def test_browsers_are_refused(self):
        with self.assertRaises(urllib.error.HTTPError) as e:
            self.get('/pwnd/wallet', Origin='https://example.com')
        self.assertEqual(e.exception.code, 403)
        e.exception.close()


class Redaction(unittest.TestCase):
    def test_rules(self):
        home = os.path.expanduser('~')
        out = redact.redact(f'"Authorization": "PWN abcdefgh1234==" {home}\\x 76561198000000001 a.b@c.com '
                            '<MachineId>AB12</MachineId> "email": "x"')
        for secret in ('abcdefgh', home, '7656119', 'a.b@c', 'AB12', '"x"'):
            self.assertNotIn(secret, out)


if __name__ == '__main__':
    unittest.main()
