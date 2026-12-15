"""Checks against a real PWND install. Skipped where there is none (for example on GitHub)."""
import json
import os
import struct
import tempfile
import unittest
from unittest import mock

from PIL import Image

import helpers

import itemtable
import modes
import setup_game
import textures
from pakfile import PakReader
from uepkg import Package

try:
    GAME = setup_game.find_game()
except setup_game.SetupError:
    GAME = None


@unittest.skipUnless(GAME, 'PWND is not installed')
class RealGame(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pak = PakReader(os.path.join(GAME, setup_game.GAME_PAK))
        cls.header, cls.body = (cls.pak.read(itemtable.REL + e) for e in ('.uasset', '.uexp'))

    def test_exe_patches(self):
        with open(os.path.join(GAME, setup_game.ORIG), 'rb') as f:
            data = setup_game.apply_patches(f.read())
        stock = 0x323e0a8, 0x323e3e0                                  # the two "Name=%s" texts
        self.assertEqual({self.target(data, at) for at in setup_game.NAME_CALLS}, set(stock))
        named = setup_game.set_name(data, 'Zoë 1')
        self.assertEqual({self.target(named, at) for at in setup_game.NAME_CALLS}, {setup_game.NAME_CAVE})
        text = named[setup_game.NAME_CAVE:][:24].decode('utf-16le')
        self.assertEqual(text.split('\0')[0], 'Name=Zoë 1')
        self.assertEqual(len(named), len(data))

    @staticmethod
    def target(data, at):
        return at + 7 + struct.unpack_from('<i', data, at + 3)[0] + setup_game.TEXT_SHIFT - setup_game.RDATA_SHIFT

    def test_backend_data(self):
        d = itemtable.ItemTable(self.header, self.body).backend_data()
        self.assertEqual((len(d['maps']), len(d['modes'])), (16, 32))
        self.assertEqual({c['name'] for c in d['characters'].values()}, {'HANK', 'LAW', 'SPLICE', 'VEX', 'ITO'})
        self.assertTrue(all(c['skin'] in d['items'] for c in d['characters'].values()))

    def check_table(self, uasset, uexp):
        p = Package(uasset, uexp)
        self.assertFalse(p.verify_hashes())
        size = struct.unpack_from('<q', p.exports[0], p.serial_offset_pos() - 8)[0]
        self.assertEqual(size, len(uexp) - 4)                         # everything but the closing tag
        self.assertEqual(p.s['bulk_start'], len(uasset) + len(uexp) - 4)
        return itemtable.ItemTable(uasset, uexp)

    def test_original_table_passes_the_same_checks(self):
        self.check_table(self.header, self.body)

    def test_all_maps_with_a_table_that_grows_and_shrinks(self):
        original = itemtable.MAP_NAMES
        key = next(iter(original))
        try:
            for name in (original[key], original[key] + ' with a much longer name', 'X'):
                itemtable.MAP_NAMES = {**original, key: name}
                uasset, uexp, flags = itemtable.ItemTable(self.header, self.body).patched()
                self.assertGreater(flags, 0)
                t = self.check_table(uasset, uexp)
                self.assertEqual(len(t.rows), len(itemtable.ItemTable(self.header, self.body).rows))
                self.assertIn(name.encode() + b'\0', uexp)
        finally:
            itemtable.MAP_NAMES = original

    def test_textures(self):
        materials = textures.material_files(self.pak)
        self.assertEqual(len(materials), 2 * 9)                       # 8 colours, and a second dark gray
        for files in (textures.panel_files(self.pak), materials):
            for name in files:
                if name.endswith('.uasset'):
                    self.assertIn(name, self.pak.entries)             # replaces a file of the game
                    self.assertFalse(Package(files[name], files[name[:-7] + '.uexp']).verify_hashes(), name)
        for name in materials:
            if name.endswith('.uasset'):                              # and only uses things the game has
                for used in Package(materials[name], materials[name[:-7] + '.uexp']).names:
                    if used.startswith('/Game/'):
                        self.assertIn(used.replace('/Game/', 'PWND/Content/', 1) + '.uasset', self.pak.entries)

    def test_mode_list(self):
        uasset, uexp, flags = itemtable.ItemTable(self.header, self.body).patched(modes.PLAYABLE, all_maps=False)
        rows = self.check_table(uasset, uexp).rows.values()
        on = {r['Asset'].rsplit('.', 1)[-1] for r in rows if 'GameMode_' in r.get('Asset', '') and r['bEnabledForPlay']}
        self.assertEqual(on, set(modes.PLAYABLE))
        self.assertEqual(flags, len(modes.PLAYABLE) - 2)              # two are on in the game already

    def test_golden_maps(self):
        files = modes.golden_files(self.pak)
        self.assertEqual(len(files), 2 * len(modes.GOLD))
        gun = {n for n in Package(self.pak.read(modes.GUN.replace('/Game/', 'PWND/Content/') + '.uasset'), b'').names}
        for name in files:
            if name.endswith('.umap'):
                self.assertNotIn(name, self.pak.entries)              # a new map, next to the real one
                p = Package(files[name], files[name[:-5] + '.uexp'])
                self.assertFalse(p.verify_hashes())
                self.assertFalse([n for n in p.names if n.endswith('MediumHealth_C')])
                for class_package, _, outer, (obj, _) in p.imports:   # everything taken from the gun exists there
                    if outer < 0 and 'GoldenGun_PickupFactory' in p.names[p.imports[-outer - 1][3][0]]:
                        self.assertIn(p.names[obj], gun)

    def test_scoreboards(self):
        def parts(uasset, uexp):
            """Every export as (name, data, what it needs), with names instead of numbers."""
            p, out = Package(uasset, uexp), []
            s = p.s
            self.assertFalse(p.verify_hashes())
            self.assertEqual(s['bulk_start'], len(uasset) + len(uexp) - 4)
            self.assertEqual(s['total_header'], len(uasset))
            preload = struct.unpack_from('<%di' % s['preload_count'], uasset, s['preload_off'])
            for i, e in enumerate(p.exports):
                size, offset = struct.unpack_from('<qq', e, p.serial_offset_pos() - 8)
                first, *counts = struct.unpack_from('<5i', e, len(e) - 20)
                needs = [p.export_name(k - 1) if k > 0 else p.names[p.imports[-k - 1][3][0]] for k in preload[first:first + sum(counts)]]
                out.append((p.export_name(i), uexp[offset - len(uasset):][:size], needs))
            return p, out

        files = modes.mode_files(self.pak)
        lobby = files.pop(modes.LOBBY)
        self.assertEqual(sum(a != b for a, b in zip(lobby, self.pak.read(modes.LOBBY), strict=True)), 1)
        self.assertEqual(len(files), 6)
        for name in files:
            if name.endswith('.uasset'):
                body = name[:-7] + '.uexp'
                _, before = parts(self.pak.read(name), self.pak.read(body))
                p, after = parts(files[name], files[body])
                for (n, data, needs), (n2, data2, needs2) in zip(before, after, strict=True):
                    self.assertEqual(n, n2)
                    if n.startswith('Default__'):
                        self.assertEqual(data, data2[29:])
                        self.assertEqual(p.names[struct.unpack_from('<i', data2)[0]], 'ScoreboardWidgetClass')
                        self.assertEqual(p.names[p.imports[-struct.unpack_from('<i', data2, 25)[0] - 1][3][0]], 'BP_Scoreboard_C')
                        self.assertEqual(sorted(needs + ['BP_Scoreboard_C']), sorted(needs2))
                    else:
                        self.assertEqual((data, needs), (data2, needs2))

    def looks(self, text, image=None):
        """material_files() with this materials.json."""
        folder = tempfile.mkdtemp(dir=helpers.DATA)
        with open(os.path.join(folder, 'materials.json'), 'w') as f:
            f.write(text if isinstance(text, str) else json.dumps(text))
        if image:
            Image.new('RGB', (300, 200), (200, 30, 90)).save(os.path.join(folder, image))
        with mock.patch.multiple(textures, TEXTURE_DIR=folder, LOOKS=os.path.join(folder, 'materials.json')):
            return textures.material_files(self.pak)

    def test_own_image_on_one_map(self):
        tile = 'City01/Garage_02/TX/Tile_01_D'
        files = self.looks({'all maps': {'Red': {'texture': tile, 'size': 2}},
                            'Golwin': {'Red': {'texture': 'my wall.png'}, 'Blue': {'texture': tile}}}, 'my wall.png')
        names = {n.rsplit('/', 1)[1] for n in files}
        self.assertTrue({'Mat_Basic_TileRed.uasset', 'Mat_Golwi_TileRed.uasset', 'Mat_Golwi_TileBlue.uasset',
                         'PR0000.ubulk', 'PM_Golwin_Master.umap'} <= names)
        umap = next(n for n in files if n.endswith('.umap'))
        original = self.pak.read(umap)
        self.assertEqual(len(files[umap]), len(original))
        pkg = Package(files[umap], b'')
        self.assertFalse(pkg.verify_hashes())
        self.assertEqual(pkg.imports, Package(original, b'').imports)
        self.assertIn('Mat_Golwi_TileRed', pkg.names)
        self.assertIn('Mat_Basic_TileGreen', pkg.names)               # not changed for this map
        for n in files:
            if n.endswith('.uasset'):
                self.assertFalse(Package(files[n], files[n[:-7] + '.uexp']).verify_hashes(), n)

    def test_mistakes_are_explained(self):
        good = {'texture': 'City01/Garage_02/TX/Tile_01_D'}
        for text, message in (('{"all maps": {"Red": {}', 'line 1'), ({'Wats': {}}, 'unknown map "Wats"'),
                              ({'all maps': {'Pink': good}}, 'unknown colour "Pink"'),
                              ({'all maps': {'Red': {}}}, 'needs a "texture"'),
                              ({'all maps': {'Red': {'texture': 'nope'}}}, 'no texture "nope"'),
                              ({'all maps': {'Red': {'texture': 'a.png'}}}, '"a.png" is not in'),
                              ({'all maps': {'Red': {**good, 'size': 0}}}, '"size" of Red'),
                              ({'all maps': {'Red': {**good, 'tint': 'red'}}}, '"tint" must')):
            with self.assertRaisesRegex(textures.LookError, message):
                self.looks(text)


if __name__ == '__main__':
    unittest.main()
