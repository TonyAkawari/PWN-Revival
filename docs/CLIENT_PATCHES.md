# Client patches

`backend/setup_game.py` copies `PWNDClient-Win64-Shipping.exe` (build 2018.5.0-80954, 63,350,272 bytes) to
`PWNDClient-Offline.exe` and changes the bytes below. It checks the size and every original byte first, and refuses any
other exe. Offsets are file offsets; add `0xA00` in `.text` or `0x1200` in `.rdata` for the address relative to the image.

| Offset | Change | Why |
|---|---|---|
| `0x2c55ca0`, `0x2c750a0` | `https://api.pwnd.com` → `http://127.0.0.1:8099` | Talk to the local server. The text fills its slot without an end marker, so the next string (`/WindowsEngine.ini`, sometimes `/DefaultEngine.ini`) ends up in front of every path; the server strips it |
| `0x373c968` | `DummyAuthTicket` → `XummyAuthTicket` | Without Steam the client has a dummy ticket and would refuse to log in with it |
| `0x2391c0`, `0x2c06d30`, `0x2d0` | Null check in front of a function, in unused space at the end of `.text` (made part of the section) | Fixes a crash in Ito's challenge |
| `0x3bc75f` | Jump over the code that adds ` <Bot>` to names | Bots look like players in matches |
| `0x4af1d7` | The same for the results screen | |
| `0x2586af` | `cmp eax, 1` → `cmp eax, 0` | The game mode reports results only on a dedicated server (net mode 1). Now it does so in a local match (net mode 0). See "Match results" in [BACKEND_API.md](BACKEND_API.md) |
| `0x1b4fdec`, `0x1b511e3`, `0x3902e90` | Only with a name set, or without Steam: two `"Name=%s"` references point to `"Name=<your name>"` in unused space at the end of `.rdata` | When a map starts, the engine overwrites the player name with the Steam name, or `<computer name>-<id>` |

The game ignores a map on its command line; `tools/quick-boot.ps1` uses the config file instead.
