"""The game's item database: /Game/Blueprints/JSONLookupTable, a cooked DataTable.

Every character, skin, weapon, map, game mode... is a row keyed by a GUID. We read it from the player's own
game files to learn the ids the backend must hand out, and patch a copy so all maps show up in the menus.
"""
import struct

from uepkg import Package

REL = 'PWND/Content/Blueprints/JSONLookupTable'
RARITIES = ('Common', 'Uncommon', 'Rare', 'Epic')

# the 16 playable maps; the first 5 have finished art
FINISHED_MAPS = ('PM_NeoNY_Master', 'PM_Holtz_Master', 'PM_WoodforkPrime', 'PM_OldSchool_Master', 'PM_Oregon_Master')
PROTOTYPE_MAPS = ('PM_Apollo_Master', 'PM_Bradford_Master', 'PM_Brice_Master', 'PM_Ceidio_Master',
                  'PM_FlashPoint_Master', 'PM_Gemini_Master', 'PM_Golwin_Master', 'PM_GunStock_Master',
                  'PM_Meatball_Master', 'PM_MiddleWood_Master', 'PM_Watts_Master')
# maps whose name in the table is empty or a leftover work title
MAP_NAMES = {'PM_FlashPoint_Master': 'FlashPoint', 'PM_OldSchool_Master': 'Old School',
             'PM_GunStock_Master': 'Gunstock'}
PLAYABLE = ('HANK', 'LAW', 'SPLICE', 'VEX', 'ITO')


def _guid(b):
    a, b_, c, d = struct.unpack('<4I', b)
    return f'{a:08x}-{b_ >> 16:04x}-{b_ & 0xffff:04x}-{c >> 16:04x}-{c & 0xffff:04x}{d:08x}'


class ItemTable:
    def __init__(self, uasset, uexp):
        self.pkg = Package(uasset, uexp)
        self.uasset, self.e = uasset, uexp
        self.rows = {}              # guid -> {property: value}
        self.where = {}             # guid -> {property: (tag offset, value offset, size)}
        _, o = self._props(0)
        o += 4
        count = struct.unpack_from('<i', self.e, o)[0]
        o += 4
        for _ in range(count):
            key, o = self._name(o)
            where = {}
            row, o = self._props(o, where)
            self.rows[key.lower()], self.where[key.lower()] = row, where

    # ---- tagged property parsing
    def _name(self, o):
        return self.pkg.names[struct.unpack_from('<i', self.e, o)[0]], o + 8

    def _string(self, o):
        n = struct.unpack_from('<i', self.e, o)[0]
        o += 4
        if n < 0:
            return self.e[o:o - 2 * n - 2].decode('utf-16le'), o - 2 * n
        return self.e[o:o + max(0, n - 1)].decode('latin1'), o + n

    def _text(self, o):
        if self.e[o + 4] != 0:                  # history type; 0 = plain (namespace, key, source)
            return ''
        o += 5
        for _ in range(2):
            _, o = self._string(o)
        return self._string(o)[0]

    def _props(self, o, where=None):
        out = {}
        while True:
            name, o2 = self._name(o)
            if name == 'None':
                return out, o2
            tag = o
            kind, o = self._name(o2)
            size = struct.unpack_from('<i', self.e, o)[0]
            o += 8
            flag = None
            if kind == 'StructProperty':
                o += 24
            elif kind == 'BoolProperty':
                flag = o
                o += 1
            elif kind in ('ByteProperty', 'EnumProperty', 'ArrayProperty'):
                o += 8
            o += 17 if self.e[o] else 1
            v, o = o, o + size
            if where is not None:
                where[name] = (tag, flag if flag is not None else v, size)
            if kind == 'BoolProperty':
                out[name] = bool(self.e[flag])
            elif kind == 'TextProperty':
                out[name] = self._text(v).strip('"')
            elif kind in ('StrProperty', 'AssetObjectProperty'):
                out[name] = self._string(v)[0]
            elif kind == 'ByteProperty' and size == 8:
                out[name] = self._name(v)[0]
            elif kind == 'StructProperty' and size == 16:
                out[name] = _guid(self.e[v:v + 16])

    # ---- what the backend needs
    def backend_data(self):
        def cls(r):
            return r.get('Class', '').rsplit('.', 1)[-1]

        def asset(r):
            return r.get('Asset', '').rsplit('/', 1)[-1].split('.')[0]

        loot, maps, modes, chars, skins = {}, {}, {}, {}, {}
        for guid, r in self.rows.items():
            rarity = r.get('Rarity', '').rsplit(':', 1)[-1]
            if rarity in RARITIES and r.get('bEnabledForPlay') and r.get('bAllowSelection'):
                loot[guid] = {'name': r.get('Text', ''), 'rarity': rarity, 'kind': cls(r).replace('Pwnd', '', 1)}
            if cls(r) == 'World' and asset(r) in FINISHED_MAPS + PROTOTYPE_MAPS:
                maps[guid] = r['Asset'].split('.')[0]
            elif cls(r).startswith('PwndGameMode'):
                modes[guid] = r['Asset']
            elif cls(r) == 'PwndCharacter' and r.get('Text') in PLAYABLE:
                chars[guid] = (r['Text'], asset(r).replace('_Character', ''))
            elif cls(r) == 'PwndCharacterSkin' and r.get('Text') == 'ORIGINAL':
                skins[r['Asset'].split('/')[-2]] = guid            # .../Skins/Ninja/<skin> <-> Ninja_Character
        return {'items': list(self.rows), 'loot': loot, 'maps': maps, 'modes': modes,
                'characters': {g: {'name': n, 'skin': skins.get(internal)} for g, (n, internal) in chars.items()}}

    # ---- patched copy: more choice in the Custom Match and Practice lists
    def patched(self, modes=(), all_maps=True):
        """These game modes, and all 16 maps with readable names, can be chosen.
        -> (uasset, uexp, number of flags switched on)"""
        wanted = FINISHED_MAPS + PROTOTYPE_MAPS
        body, flags, edits = bytearray(self.e), 0, []
        for guid, r in self.rows.items():
            name = r.get('Asset', '').rsplit('/', 1)[-1].split('.')[0]
            if r.get('Asset', '').rsplit('.', 1)[-1] in modes:
                at = self.where[guid]['bEnabledForPlay'][1]
                flags += body[at] == 0
                body[at] = 1
            if all_maps and r.get('Class', '').endswith('.World') and name in wanted:
                for prop in ('bEnabledForPlay', 'bAllowSelection'):
                    at = self.where[guid][prop][1]
                    flags += body[at] == 0
                    body[at] = 1
                if name in MAP_NAMES:
                    edits.append((self.where[guid]['Text'], MAP_NAMES[name]))
        grown = 0
        for (tag, v, size), text in sorted(edits, reverse=True):      # back to front: offsets stay valid
            o = v + 5
            for _ in range(2):
                _, o = self._string(o)                                # keep namespace and key
            new = bytes(body[v:o]) + struct.pack('<i', len(text) + 1) + text.encode('ascii') + b'\0'
            body[v:v + size] = new
            struct.pack_into('<i', body, tag + 16, len(new))
            grown += len(new) - size
        return self.pkg.resized(grown), bytes(body), flags
