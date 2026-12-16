# PWND Offline Revival

Play **PWND** offline against bots, with the game's own menus. The official servers are gone; a small server on
your own PC stands in for them.

> Unofficial fan project, not affiliated with or endorsed by the makers of PWND. It contains **no game files**: you
> need your own copy of PWND installed through Steam. See [NOTICE.md](NOTICE.md).

FEEL FREE TO FORK AND MAKE AN ACTUAL ONLINE LAN/P2P OR MASSIVE SERVER GOING!

## What you need
- Windows 10 or 11, 64-bit
- PWND (Steam app 553660), **build 2018.5.0-80954**. That's the last version; other builds are refused.
- Steam doesn't have to be running.

## Play
1. Download the zip from this repository's **Releases** page and unzip it anywhere.
2. Start **PWND Launcher.exe** and wait for "Ready to play!". The first time, it prepares your game.
3. Press **LAUNCH GAME**. Keep the launcher open while you play: it runs the server.

If PWND isn't found, the launcher asks for its folder.

**Windows or antivirus warnings:** the programs aren't signed, and the launcher makes a patched copy of the game's exe,
so a warning is possible. All source code is here, every release has a SHA-256 checksum, and you can
[build it yourself](#build-it-yourself).

## What works
| Menu | Offline |
|---|---|
| Quick Play | Pick your character in a 30 second lobby, then a bot match on a random map and mode |
| Custom Match | Your character, map, mode, points, duration, and bots by difficulty or disabled |
| Challenges | All character challenges; the game saves your best times itself |
| Practice, Training | The game's own |
| Customize | Everything unlocked, or earn it (see UNLOCKS) |
| Loot Crate | Real loot, weighted by rarity; duplicates pay credits |
| Profile | Levels and three daily missions |

**Credits:** 50 for a win, 10 for a loss or draw, in any mode, when you play the match to its end. Daily missions and
duplicate loot pay too. A crate costs 500 in the launcher; the store inside the game is locked in this build.

**XP:** 300 for a match plus 50 per minute, however well you played. Each level gives a crate.

## Launcher options
| Option | |
|---|---|
| BOTS | Quick Play bot difficulty. Custom Match has its own setting in the lobby |
| MAPS | The 5 finished maps, or all 16 (also in Custom Match and Practice). The other 11 were never finished |
| MODES | Quick Play uses the 4 classic modes, or all that work with bots (see [Game modes](#game-modes)) |
| UNLOCKS | ALL: every cosmetic is yours. EARN: win them from crates |
| SCREEN | Game setting, windowed or fullscreen |
| UNFINISHED MAPS | Materials from the finished maps, or the developers' checkerboard |
| NAME | Your name in the game. Empty: your Steam name, or "Player" without Steam. Changing it never touches your progress |

Changes apply the next time you press LAUNCH GAME.

## Game modes
Choose one in **Custom Match** (MODE, in Match Settings), or let **Quick Play** pick. Hold **Tab** in a match to see the mode,
the goal and the score.

| Mode | How to score | Maps |
|---|---|---|
| Deathmatch, Team Deathmatch | Kills | All 16 |
| Free-for-all Pwn, Team Pwn | Pwns: finish off enemies who are down, and save your own | All 16 |
| Golden Gun, solo and team | Only kills made with the golden gun. Fetch it where the medium health packs are | 12 |
| Team Pwn Zone Classic | Pwns, but only inside the x2 zone | 14, not FlashPoint and GunStock |
| Team Dominion | Stand on a point to capture it. Captured points score over time | Oregon ("The Pit") |
| Team King of the Hill | Stand on the zone to capture it and hold it | FlashPoint, GunStock |
| Team Gold Rush | Collect coins from kills and bring them to the cash machine | Neo New York |
| PwnBall | Get the ball and shoot it into the goal | Old School |
| Capture the Flag (Custom Match only) | Bring the enemy flag to your base. The bots don't go for the flags | Opposing Worlds |

Some of these were never finished by the developers. The setup repairs what it can from your own game files: it adds the
missing scoreboards, puts golden guns on the maps, and shows the MODE list, which the game only showed to its developers.
Solo King of the Hill, solo Gold Rush and Siege are left out, because nobody could score in them when we tried.

If you choose a mode and a map that don't go together, the match starts on a map where the mode can be won.

## Trophies
**TROPHIES** in the launcher opens the trophy room: 22 bronze, 21 silver and 7 gold trophies, and a platinum for all 50. You
earn them for wins, kills, pwns and saves, for trying characters, modes and maps, and for crates, missions and levels.

A match counts once you play it to its end. Matches without bots don't count.

## Make your own map textures
The 11 unfinished maps are yours to decorate: pick from the game's textures or use your own images, for all maps or just
one, by editing a text file. See the [retexturing guide](docs/RETEXTURING.md).

## Your progress
Saves are in `%LOCALAPPDATA%\PWNDRevival`, separate from the program, so you can replace or move the launcher.
Older copies are kept in `backups` there, and a damaged save is restored from the newest good one.

## What it changes on your PC
It only adds files to the PWND folder and never modifies the original ones:
- `PWNDClient-Offline.exe`: a patched copy of the game's exe ([what is patched](docs/CLIENT_PATCHES.md)), and `steam_appid.txt`
- up to five `PWND-WindowsClient_N_P.pak` files (about 35 MB), built on your PC from your own game files

**UNINSTALL** in the launcher removes them again and keeps your saves.

The server only listens on your own PC (127.0.0.1) and nothing is sent to the internet.

## Something is wrong
- **"High loads" or "unknown failure" in the game:** the server isn't running. Start the game from the launcher.
- **Port 8099 is in use:** another program uses it. Close that program; the port can't be changed.
- **The offline exe is gone:** your antivirus probably removed it. Restore it or add an exception, then restart the launcher.
- **Anything else:** press **REPORT A PROBLEM** and attach the zip to an issue. It holds the server log, your options and
  progress, and where the game crashed. Login tickets, Steam ids, e-mail addresses and your Windows user name are removed;
  it's plain text, so you can check it first.

## Build it yourself
With Python 3.12 or newer on Windows:
```powershell
pip install -r requirements-build.txt
python tools/build_release.py
```
To run from source instead: `pip install pillow`, run `launcher\build.bat`, then start `PWND Launcher.exe`.
Tests: `python -m unittest discover -s tests`. The ones that need the game are skipped if it isn't installed.

| Folder | |
|---|---|
| `launcher/` | The launcher (C#) |
| `backend/` | Server, game setup, file formats (Python) |
| `textures/` | How the unfinished maps look ([guide](docs/RETEXTURING.md)) |
| `tools/` | Release build, and a script that boots straight into a map |
| `docs/` | [Server API](docs/BACKEND_API.md), [exe patches](docs/CLIENT_PATCHES.md), [file formats](docs/FILE_FORMATS.md) |

## Licence
Code: [GPL-3.0](LICENSE). Images in `textures/`: CC0, see [credits](textures/CREDITS.md).
