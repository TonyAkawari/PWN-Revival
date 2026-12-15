import os
import shutil
import struct
import tempfile
import unittest

from helpers import DATA, fresh_data

import pakfile
import setup_game
import uepkg
from setup_game import SetupError


class Paks(unittest.TestCase):
    def test_round_trip(self):
        files = {'PWND/Content/a.uasset': b'hello', 'Engine/b.ubulk': os.urandom(70000)}
        p = os.path.join(DATA, 'x.pak')
        pakfile.write_pak(p, files)
        r = pakfile.PakReader(p)
        self.assertEqual({n: r.read(n) for n in r.entries if n != pakfile.PADDING}, files)
        self.assertGreater(os.path.getsize(p), pakfile.MIN_SIZE)
        with self.assertRaises(pakfile.PakError):
            r.read('missing')


class Patches(unittest.TestCase):
    def exe(self):
        data = bytearray(0x3800000)
        for off, old, _ in setup_game.PATCHES:
            data[off:off + len(old) // 2] = bytes.fromhex(old)
        return bytes(data)

    def test_patches_apply_and_change_nothing_else(self):
        before, after = self.exe(), setup_game.apply_patches(self.exe())
        self.assertEqual(len(before), len(after))
        rebuilt = bytearray(after)
        for off, old, new in setup_game.PATCHES:
            self.assertEqual(len(old), len(new))
            self.assertEqual(after[off:off + len(new) // 2], bytes.fromhex(new))
            rebuilt[off:off + len(old) // 2] = bytes.fromhex(old)
        self.assertEqual(bytes(rebuilt), before)

    def test_server_address_in_patch(self):
        new = next(n for o, _, n in setup_game.PATCHES if o == 0x2c55ca0)
        self.assertIn('://127.0.0.1:8099'.encode('utf-16le'), bytes.fromhex(new) + b'\0')

    def test_other_exe_is_refused(self):
        with self.assertRaises(SetupError):
            setup_game.apply_patches(bytes(0x3800000))


class Names(unittest.TestCase):
    def test_hashes(self):
        """Values stored in the game's own files."""
        for name, low_a, low_b in (('/Script/CoreUObject', 0x49f8, 0x3e2d),):
            self.assertEqual(uepkg.strihash_deprecated(name) & 0xffff, low_a)
            self.assertEqual(uepkg.strcrc32(name) & 0xffff, low_b)


class Config(unittest.TestCase):
    def test_clean_config_only_removes_our_sections(self):
        d = tempfile.mkdtemp(dir=DATA)
        with open(os.path.join(d, 'Engine.ini'), 'w', newline='') as f:
            f.write('[Core.System]\r\nPaths=a\r\n\r\n[/Script/EngineSettings.GameMapsSettings]\r\nGameDefaultMap=x\r\n\r\n[Other]\r\nk=1\r\n')
        with open(os.path.join(d, 'Game.ini'), 'w', newline='') as f:
            f.write('[/Script/PWND.PwndGameMode]\r\nPlayerBotAutoFillSize=6\r\n')
        self.assertTrue(setup_game.clean_config(d))
        with open(os.path.join(d, 'Engine.ini'), newline='') as f:
            self.assertEqual(f.read(), '[Core.System]\r\nPaths=a\r\n\r\n[Other]\r\nk=1\r\n')
        self.assertEqual(os.path.getsize(os.path.join(d, 'Game.ini')), 0)
        self.assertFalse(setup_game.clean_config(d))


class FindGame(unittest.TestCase):
    def test_steam_library_file(self):
        self.assertEqual(setup_game.libraries('"0" { "path"  "C:\\\\Steam" } "1" { "path" "D:\\\\Games\\\\Steam" }'),
                         ['C:\\Steam', 'D:\\Games\\Steam'])

    def test_chosen_folder(self):
        fresh_data()
        g = tempfile.mkdtemp(dir=DATA)
        os.makedirs(os.path.join(g, setup_game.BIN))
        with open(os.path.join(g, setup_game.ORIG), 'wb') as f:
            f.write(struct.pack('<I', 0))
        self.assertEqual(setup_game.find_game(os.path.join(g, 'PWND', 'Binaries')), g)
        self.assertEqual(setup_game.find_game(), g)                   # remembered
        with self.assertRaises(setup_game.NotFound):
            setup_game.find_game(tempfile.mkdtemp())
        shutil.rmtree(g)


if __name__ == '__main__':
    unittest.main()
