# Backend API

What the PWND client expects from `api.pwnd.com`, worked out from its requests and its parsing code.
`backend/routes.py` implements it for one offline player. All bodies are JSON.

## General
- Every path can have junk in front (`/WindowsEngine.ini/login`), see [CLIENT_PATCHES.md](CLIENT_PATCHES.md).
- `PUT` bodies arrive with chunked transfer encoding.
- The client's JSON parser throws when a number or boolean arrives as a string, although the client itself sends some
  numbers as strings (`maximumTeamSize`). Convert them before sending them back.
- The player has two ids: the user (`userID`) and the player (`uid`).

## Login and profile
| Request | Answer |
|---|---|
| `GET /players/stats`, `/servermanagers/stats` | Load check before login. "High loads" if `total >= loadMax` or `total >= 6 * serverStatistics.total` |
| `GET /login?version=` | `{user, pingUrls}` |
| `GET /players?userID=&productID=` | `[player]`: name, loadouts, skill rating |
| `GET /players?providerID=` | Looks up each Steam friend; `[]` for nobody |
| `PUT /players/{id}` | Saves name and loadouts. The answer's `name` is what the menus show |
| `GET /players/{id}/inventory` | `[{itemID, quantity}]` |
| `GET /players/{id}/progression` | `{experience, level}`; experience is the total |
| `GET /players/{id}/missions` | `[{uid, player, progress, mission: {name, displayName, description, progressTotal, rewards…}}]` |
| `POST /players/{id}/inventory/{crate}/consume` | `{opened: [{itemID, quantity}], awarded: […]}`; the reveal shows `opened` |

## Quick Play
1. `POST /matchmaking` creates a ticket. The client polls `GET /matchmaking/{id}` and only reacts to *changes* of
   `status`: `SEARCHING` → `MATCH_FOUND` → `LOBBY_CREATED` (with `lobbyId`).
2. `GET /lobby/{id}`: `currentState` is `WAITING` in the lobby screen and `IN_MATCH` when the match is ready. `creatorID`
   must be the matchmaker's fixed id `66a60ce7-ebdc-41a5-acd1-175b39ce2cd6`, or the "searching" screen never closes.
3. `PUT /lobby/{id}/member/{player}/state` carries the loadout and `ready`.
4. `GET /gameservers/{id}` answers `netAddress`. The client runs the console command `open <netAddress>:<port>?playerId=…`.

## Custom Match
`POST /lobby` with the client's own `uid` and `creatorID`. Keep both: the client is the host only if `creatorID` is its user
id. Settings arrive at `PUT /lobby/{id}/settings`; the host starts with `POST /lobby/{id}/start`, where `map` also
carries the bot options. `gameMode` is the class path of the chosen mode. "Auto-fill bots: Disabled" arrives as `autoBalanceTeams: false`.

## A map instead of a server
`netAddress` isn't an address here but a local map, so `open` loads the match on this PC:

```
/Game/Levels/…/PM_Holtz_Master?game=/Game/…/GameMode_Pwn.GameMode_Pwn_C?bAllowReplacementPlayerBots=true
  ?PlayerBotAutoFillSize=7?PlayerBotDifficulty=1?GoalScore=10?MatchDurationSeconds=300?SPCharacter=<32 hex>?pwndport
```

`?pwndport` swallows the `:<port>` the client adds. Difficulty: 0 Easy, 1 Medium, 2 Hard, 3 Dynamic, 4 Random, 5 Random per
spawn. The loadout uses `SPCharacter`, `SPCharacterSkin`, `SPWeapon` and so on, with ids in capitals without dashes.

## Match results
With the patch, the client reports every finished match to `POST /telemetry/events`: one `GPE_MatchEnded` event and one
`GPE_MatchEnded_Player` per player, with `bWinningTeam`, `bWinningPlayer`, `bIsPlayerBot`, `Kills`, `Deaths`, `Pwns`,
`MatchGUID` and more. All values are strings. In free-for-all modes everyone is a team of their own. Events are sent
only after a login, and not for a match you leave early.

## Our own additions
`GET /pwnd/version`, `GET /pwnd/wallet`, `GET /pwnd/trophies` (list in `backend/trophies.py`) and `POST /pwnd/buycrate` are used by the launcher. Requests with an `Origin`
header are refused, so web pages can't use the server.
