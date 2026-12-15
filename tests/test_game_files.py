"""Checks against a real PWND install. Skipped where there is none (for example on GitHub)."""
import os
import struct
import unittest

import helpers  # noqa: F401  (sets up the import path)

import itemtable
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
                uasset, uexp, flags = itemtable.ItemTable(self.header, self.body).with_all_maps()
                self.assertGreater(flags, 0)
                t = self.check_table(uasset, uexp)
                self.assertEqual(len(t.rows), len(itemtable.ItemTable(self.header, self.body).rows))
                self.assertIn(name.encode() + b'\0', uexp)
        finally:
            itemtable.MAP_NAMES = original

    def test_textures(self):
        for files in (textures.panel_files(self.pak), textures.real_files(self.pak)):
            for name in files:
                if name.endswith('.uasset'):
                    self.assertFalse(Package(files[name], files[name[:-7] + '.uexp']).verify_hashes(), name)


if __name__ == '__main__':
    unittest.main()
