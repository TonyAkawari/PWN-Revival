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

**Textures** (`backend/textures.py`). The unfinished maps share a few grid materials. Their textures are 512×512: DXT5 for
colour, BC5 for normals. Setup writes new pixels into copies of the player's own texture files.
