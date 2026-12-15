# Retexture the unfinished maps

PWND has 11 maps the developers never finished: Apollo, Bradford, Brice, Ceidio, FlashPoint, Gemini, Golwin, GunStock,
Meatball, MiddleWood and Watts. They're built from plain blocks in eight colours. You decide what each colour looks like,
with one text file and, if you like, your own images. No modding tools or programming needed.

## Change your first texture
1. In the `textures` folder, open **`materials.json`** with Notepad.
2. Find a colour, for example `Red`, and change its `tint` to `"#2080FF"`. Save the file.
3. Start the launcher and press **LAUNCH GAME**.
4. With the launcher's MAPS option on ALL 16, choose **Play → Practice** and pick Watts. The red walls are now blue.

Changed something while the game was running? Close the game, then press LAUNCH GAME again.

## What you can set
```json
"Red": {"texture": "City02/Works_01/TX/PanelI_D", "size": 5, "tint": "#AD4538"}
```
| | |
|---|---|
| `texture` | A texture of the game, or the name of your own image |
| `size` | How many blocks one copy of the texture covers. Bigger number, bigger pattern. 3 to 6 suits most |
| `tint` | A colour laid over the texture, as a web colour code. `"#FFFFFF"` changes nothing |

`size` and `tint` may be left out (4 and white).

## Use a texture of the game
Start **`Show game textures.bat`** in the `textures` folder. After a few seconds a page opens with all of the game's
environment textures. Click one to copy its name, then paste it into `materials.json`.

Many are grey on purpose: the developers coloured them with a tint, and so can you. Textures that show separate machine
parts belong to one specific object and look odd on a wall. Plain concrete, tiles, panels, metal, road and rock work best.

## Use your own image
1. Put a `.png` or `.jpg` in the `textures` folder, for example `bricks.png`.
2. Use its name: `"Red": {"texture": "bricks.png", "size": 3}`

It should be square and **seamless**, so that the edges match when it repeats. It's scaled to 512×512.
Free seamless textures: [ambientCG](https://ambientcg.com) and [Poly Haven](https://polyhaven.com), both CC0. Images often
look brighter in the game than on your desktop; a grey tint such as `"#B0B0B0"` tones them down.

## Give one map its own look
Add a section with the map's name after `all maps`. Colours you don't mention keep the common look, and so does
everything you leave out of a colour.
```json
{
  "all maps": {
    "Gray": {"texture": "City01/Garage_03/TX/Concrete_03A_D", "size": 4, "tint": "#B1AEA6"},
    "Red":  {"texture": "City02/Works_01/TX/PanelI_D",        "size": 5, "tint": "#AD4538"}
  },
  "Golwin": {
    "Gray": {"texture": "bricks.png", "size": 3},
    "Red":  {"tint": "#30C0B0"}
  }
}
```
Mind the commas: one between sections and between colours, none after the last.

## Which map uses which colour
| | Gray | DarkGray | Red | Green | Blue | Orange | Purple | Yellow |
|---|---|---|---|---|---|---|---|---|
| Apollo | ● | ● | ● | ● | ● | ● | | |
| Bradford | ● | ● | ● | ● | | ● | ● | ● |
| Brice | ● | ● | ● | ● | ● | | | ● |
| Ceidio | ● | ● | ● | ● | ● | ● | | |
| FlashPoint | ● | ● | ● | ● | ● | ● | ● | |
| Gemini | ● | ● | ● | ● | ● | ● | | |
| Golwin | ● | ● | ● | ● | ● | ● | ● | |
| GunStock | ● | ● | ● | ● | ● | ● | | |
| Meatball | ● | ● | ● | ● | | ● | ● | |
| MiddleWood | ● | ● | ● | ● | ● | | ● | |
| Watts | ● | ● | ● | ● | ● | | | ● |

Surfaces without a colour use `Panel_Pattern.png` and `Panel_Normal.png` (its relief, DirectX style). You can replace
those two images as well.

## If something goes wrong
- **The launcher shows a message about `materials.json`:** it names the mistake, for example an unknown colour or the line
  with a missing comma (often the line above it). Fix it and restart the launcher.
- **Nothing changed:** check that UNFINISHED MAPS is set to TEXTURED, and that you play one of the 11 maps.
- **Back to normal:** copy `materials.json` from the download again.

Keep a copy of your `textures` folder: a new version of the launcher comes with its own.

## Share your look
Share your `materials.json` and your own images; others put them in their `textures` folder. If you want it in this project,
open a pull request. Only use images you made or that are free to share, and say where they come from.
Never share `.pak`, `.uasset` or other files made from the game.

## What isn't possible this way
You change surfaces, not shapes: no new props, lights or walls, and every block of a colour on a map looks the same. For the
technical side, see `docs/FILE_FORMATS.md` and `backend/textures.py` in the repository.
