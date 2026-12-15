# File formats

PWND uses Unreal Engine 4.17. Its files are cooked packages in one unencrypted `.pak`.

**Pak, version 4** (`backend/pakfile.py`). The 45-byte footer holds: encrypted flag, magic `0x5A6F12E1`, version, index
offset and size, SHA-1 of the index. The index holds a mount point and one entry per file. The 53-byte entry is repeated in
front of the file's data. Data is stored plain or in zlib blocks. A pak named `PWND-…_N_P.pak` overrides the main one.
The game keeps its paks open while it runs.

**Packages** (`backend/uepkg.py`). `.uasset` is the header (names, imports, exports), `.uexp` the data, `.ubulk` large
texture levels. Every name has two 16-bit hashes: the low half of the old case-insensitive `Strihash` and of `StrCrc32`.
A name with wrong hashes is not found. When `.uexp` changes size, the export's `SerialSize` and the bulk data start
in the header must change too.

**Item table** (`backend/itemtable.py`). `JSONLookupTable` lists every item, map, mode and character by GUID.
`bEnabledForPlay` and `bAllowSelection` decide what the Custom Match and Practice lists show. Boolean values are inside the
property tag, so switching them doesn't change the size.

**Materials and textures** (`backend/textures.py`). The unfinished maps share eight materials,
`WackyFactory01/Mat/Mat_Basic_Tile<Colour>`. Setup replaces each with a small instance of `Mat_Enviro_Master`, the material
of the finished maps: a copy of the player's `Cardboard_Mat_INST` with other names, tint and `UVTiling`. A look for one map
renames the materials in that map's `.umap` header to names of the same length, so nothing else in the map moves. A player's
image becomes a copy of the 512×512 DXT5 texture `Gray03` with new pixels. Surfaces without a material use an engine grid
texture (DXT5 for the pattern, BC5 for the relief).

**Game modes** (`backend/modes.py`). `bEnabledForPlay` in the item table also decides what the lobby's MODE list offers. The
list itself is hidden unless the account has the developer role (`DoesLocalUserHaveRole`); one byte in the script of
`BP_LobbyScoreboard` makes it visible for everyone. CTF, PwnBall and Pwn Zone lack `ScoreboardWidgetClass`, so it is
inserted into their default objects, with the import and the preload dependency it needs. The cooked loader stops the game
with "Missing Dependency" when an object uses an import that isn't listed there, or one of two equal imports.

**Golden Gun maps** are copies named `<map>_Gold` in which the medium health spawners have the class of the golden gun's
spawner. Both come from the same base class, so their data fits.

**Small paks crash the game.** It crashed while loading from a 20 KB pak; the same files in a pak of 1 MB work. `write_pak`
adds padding.
