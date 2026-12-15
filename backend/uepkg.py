"""Minimal reader/writer for PWND's cooked UE 4.17 packages (.uasset header + .uexp body).

Enough to rename things and rewire imports: name map (with the engine's two name hashes), import map,
export map, and every header offset. The .uexp body is kept as-is; only the header is rebuilt.
"""
import struct

# ---- UE4 name hashes (verified against the hashes stored in PWND's own packages) ----------------
def _crc_table_deprecated():
    # FCrc::CRCTable_DEPRECATED: MSB-first CRC-32, polynomial 0x04C11DB7
    t = []
    for i in range(256):
        c = i << 24
        for _ in range(8):
            c = ((c << 1) ^ 0x04C11DB7) if c & 0x80000000 else (c << 1)
        t.append(c & 0xFFFFFFFF)
    return t


def _crc_table_sb8():
    # FCrc::CRCTablesSB8[0]: reflected CRC-32 (0xEDB88320)
    t = []
    for i in range(256):
        c = i
        for _ in range(8):
            c = (c >> 1) ^ 0xEDB88320 if c & 1 else c >> 1
        t.append(c)
    return t


_TD, _T8 = _crc_table_deprecated(), _crc_table_sb8()


def strihash_deprecated(s):
    """FCrc::Strihash_DEPRECATED on the upper-cased name (ANSI names: one byte per char)."""
    h = 0
    for ch in s:
        b = ord(ch.upper()) & 0xFF
        h = ((h >> 8) & 0x00FFFFFF) ^ _TD[(h ^ b) & 0xFF]
    return h & 0xFFFFFFFF


def strcrc32(s):
    """FCrc::StrCrc32: each character fed as 4 bytes."""
    crc = 0xFFFFFFFF
    for ch in s:
        c = ord(ch)
        for _ in range(4):
            crc = (crc >> 8) ^ _T8[(crc ^ c) & 0xFF]
            c >>= 8
    return (~crc) & 0xFFFFFFFF


# ---- package --------------------------------------------------------------------------------------
class R:
    def __init__(self, b, o=0):
        self.b, self.o = b, o

    def i32(self):
        v = struct.unpack_from('<i', self.b, self.o)[0]; self.o += 4; return v

    def u32(self):
        v = struct.unpack_from('<I', self.b, self.o)[0]; self.o += 4; return v

    def i64(self):
        v = struct.unpack_from('<q', self.b, self.o)[0]; self.o += 8; return v

    def raw(self, n):
        v = self.b[self.o:self.o + n]; self.o += n; return v

    def fstr(self):
        n = self.i32()
        if n == 0:
            return ''
        if n < 0:
            s = self.raw(-2 * n).decode('utf-16le'); return s[:-1]
        return self.raw(n)[:-1].decode('latin1')


def wfstr(s):
    if s == '':
        return struct.pack('<i', 0)
    try:
        b = s.encode('ascii') + b'\0'
        return struct.pack('<i', len(b)) + b
    except UnicodeEncodeError:
        b = s.encode('utf-16le') + b'\0\0'
        return struct.pack('<i', -(len(b) // 2)) + b


class Package:
    """Header of a cooked package; `body` is the .uexp."""

    def __init__(self, uasset, uexp):
        self.raw, self.body = uasset, uexp
        r = R(uasset)
        s = self.s = {}
        s['tag'] = r.u32(); s['legacy'] = r.i32()
        assert s['legacy'] == -7, s['legacy']
        s['legacy_ue3'] = r.i32(); s['file_ue4'] = r.i32(); s['licensee'] = r.i32()
        n = r.i32(); s['custom'] = r.raw(20 * n); s['custom_n'] = n
        s['total_header'] = r.i32()
        s['folder'] = r.fstr()
        s['flags'] = r.u32()
        s['name_count'] = r.i32(); s['name_off'] = r.i32()
        s['gather_count'] = r.i32(); s['gather_off'] = r.i32()
        s['export_count'] = r.i32(); s['export_off'] = r.i32()
        s['import_count'] = r.i32(); s['import_off'] = r.i32()
        s['depends_off'] = r.i32()
        s['softref_count'] = r.i32(); s['softref_off'] = r.i32()
        s['searchable_off'] = r.i32()
        s['thumb_off'] = r.i32()
        s['guid'] = r.raw(16)
        gn = r.i32(); s['generations'] = [r.raw(8) for _ in range(gn)]
        s['engine_ver'] = r.raw(2 + 2 + 2 + 4)      # major, minor, patch (u16 x3), changelist (u32)
        s['engine_branch'] = r.fstr()
        s['compat_ver'] = r.raw(10); s['compat_branch'] = r.fstr()
        s['compression_flags'] = r.u32()
        cn = r.i32(); assert cn == 0
        s['package_source'] = r.u32()
        an = r.i32(); s['additional'] = [r.fstr() for _ in range(an)]
        s['asset_registry_off'] = r.i32()
        s['bulk_start'] = r.i64()
        s['world_tile_off'] = r.i32()
        chn = r.i32(); s['chunks'] = [r.i32() for _ in range(chn)]
        s['preload_count'] = r.i32(); s['preload_off'] = r.i32()
        self.summary_end = r.o
        # name map
        r.o = s['name_off']
        self.names = []
        for _ in range(s['name_count']):
            nm = r.fstr(); h1 = r.raw(2); h2 = r.raw(2)
            self.names.append(nm)
            # two u16 hashes: the low halves of the case-insensitive and case-sensitive hash
            self.__dict__.setdefault('hashes', []).append((h1, h2))
        self.name_end = r.o
        # import map: ClassPackage(FName) ClassName(FName) OuterIndex(i32) ObjectName(FName)
        r.o = s['import_off']
        self.imports = []
        for _ in range(s['import_count']):
            cp = (r.i32(), r.i32()); cn_ = (r.i32(), r.i32()); outer = r.i32(); on = (r.i32(), r.i32())
            self.imports.append([cp, cn_, outer, on])
        # export map (4.17): Class, Super, [Template], Outer, ObjectName, ObjectFlags, SerialSize(i64), SerialOffset(i64), ...
        r.o = s['export_off']
        self.exports_raw_start = r.o
        self.export_size = (s['depends_off'] - s['export_off']) // max(1, s['export_count'])
        self.exports = []
        for i in range(s['export_count']):
            self.exports.append(bytearray(uasset[s['export_off'] + i * self.export_size:
                                                 s['export_off'] + (i + 1) * self.export_size]))

    # names -------------------------------------------------------------------------------------
    def name(self, ref):
        idx, num = ref
        return self.names[idx] + (f'_{num - 1}' if num else '')

    def find_name(self, s):
        return self.names.index(s)

    def verify_hashes(self):
        bad = 0
        for nm, (h1, h2) in zip(self.names, self.hashes):
            if struct.pack('<H', strihash_deprecated(nm) & 0xFFFF) != h1 or struct.pack('<H', strcrc32(nm) & 0xFFFF) != h2:
                bad += 1
        return bad

    # rebuild -----------------------------------------------------------------------------------
    def build(self):
        """Header with the current names (other tables copied verbatim, offsets shifted)."""
        s = self.s
        old = self.raw
        nm_blob = b''.join(wfstr(n) + struct.pack('<HH', strihash_deprecated(n) & 0xFFFF, strcrc32(n) & 0xFFFF)
                           for n in self.names)
        delta = len(nm_blob) - (self.name_end - s['name_off'])
        # everything after the name map moves by delta
        head = bytearray(old[:s['name_off']])
        tail = bytearray(old[self.name_end:])
        # re-serialise import map in place (same size) inside tail
        io = s['import_off'] - self.name_end
        for i, (cp, cn_, outer, on) in enumerate(self.imports):
            struct.pack_into('<ii', tail, io + i * 28, *cp)
            struct.pack_into('<ii', tail, io + i * 28 + 8, *cn_)
            struct.pack_into('<i', tail, io + i * 28 + 16, outer)
            struct.pack_into('<ii', tail, io + i * 28 + 20, *on)
        eo = s['export_off'] - self.name_end
        for i, e in enumerate(self.exports):
            tail[eo + i * self.export_size: eo + (i + 1) * self.export_size] = e
        out = head + nm_blob + tail
        # fix summary fields
        def setf(fmt, off, val):
            struct.pack_into(fmt, out, off, val)
        r = R(old)
        # walk the summary again to know field positions
        pos = {}
        r.o = 4 + 4 + 4 + 4 + 4; n = r.i32(); r.o += 20 * n
        pos['total_header'] = r.o; r.o += 4
        r.fstr(); r.o += 4
        for k in ('name_count', 'name_off', 'gather_count', 'gather_off', 'export_count', 'export_off',
                  'import_count', 'import_off', 'depends_off', 'softref_count', 'softref_off', 'searchable_off', 'thumb_off'):
            pos[k] = r.o; r.o += 4
        r.o += 16; gn = r.i32(); r.o += 8 * gn
        r.o += 10; r.fstr(); r.o += 10; r.fstr(); r.o += 4; r.o += 4; r.o += 4
        an = r.i32()
        for _ in range(an): r.fstr()
        pos['asset_registry_off'] = r.o; r.o += 4
        pos['bulk_start'] = r.o; r.o += 8
        self.bulk_start_pos = pos['bulk_start']
        self.field_pos = pos
        pos['world_tile_off'] = r.o; r.o += 4
        chn = r.i32(); r.o += 4 * chn
        pos['preload_count'] = r.o; r.o += 4
        pos['preload_off'] = r.o
        setf('<i', pos['total_header'], s['total_header'] + delta)
        setf('<i', pos['name_count'], len(self.names))
        for k in ('gather_off', 'export_off', 'import_off', 'depends_off', 'softref_off', 'searchable_off',
                  'thumb_off', 'asset_registry_off', 'world_tile_off', 'preload_off'):
            if s[k] > 0:
                setf('<i', pos[k], s[k] + delta)
        setf('<q', pos['bulk_start'], s['bulk_start'] + delta if s['bulk_start'] > 0 else s['bulk_start'])
        # export SerialOffset (absolute in uasset+uexp) shifts too
        eo_new = s['export_off'] + delta
        so_rel = self.serial_offset_pos()
        for i in range(len(self.exports)):
            p = eo_new + i * self.export_size + so_rel
            v = struct.unpack_from('<q', out, p)[0]
            struct.pack_into('<q', out, p, v + delta)
        return bytes(out), delta

    # additions ---------------------------------------------------------------------------------
    # New names and imports go to the end of their tables, so every existing index stays valid.
    def export_name(self, i):
        return self.names[struct.unpack_from('<i', self.exports[i], 16)[0]]

    def add_name(self, name):
        if name not in self.names:
            self.names.append(name)
        return self.names.index(name)

    def add_import(self, class_package, class_name, outer, name):
        """-> the index other tables use for it (negative)"""
        self.imports.append([(self.add_name(class_package), 0), (self.add_name(class_name), 0), outer, (self.add_name(name), 0)])
        return -len(self.imports)

    def replace_import(self, old, new):
        """Everything that is built from import `old` uses `new` instead. `old` stays in the table as a second
        reference to its package, so no index moves and nothing asks for an object that doesn't exist."""
        for e in self.exports:
            for at in range(0, 16, 4):                        # class, super, template, outer
                if struct.unpack_from('<i', e, at)[0] == old:
                    struct.pack_into('<i', e, at, new)
        s, raw = self.s, bytearray(self.raw)
        for at in range(s['preload_off'], s['preload_off'] + 4 * s['preload_count'], 4):
            if struct.unpack_from('<i', raw, at)[0] == old:
                struct.pack_into('<i', raw, at, new)
        self.raw = bytes(raw)
        outer = self.imports[-new - 1][2]                     # the class; its own outer is the package
        self.imports[-old - 1] = list(self.imports[-self.imports[-outer - 1][2] - 1])

    def insert_data(self, export, data, needs):
        """Put `data` at the start of an export's data; import `needs` must exist before that is read.
        -> (uasset, uexp)"""
        s, old = self.s, self.raw
        added = (len(self.imports) - s['import_count']) * 28
        assert s['import_off'] == self.name_end and s['export_off'] == self.name_end + 28 * s['import_count']
        assert s['preload_off'] + 4 * s['preload_count'] == s['total_header']
        # preload table: per export one block of four lists (counts at the end of the export entry). `needs` goes to
        # the end of the second one, "create before this export's data is read".
        preload = list(struct.unpack_from('<%di' % s['preload_count'], old, s['preload_off']))
        deps = self.export_size - 20
        first, a, b, c, d = struct.unpack_from('<5i', self.exports[export], deps)
        at = first + a + b
        preload.insert(at, needs)
        size_at = self.serial_offset_pos() - 8
        start = struct.unpack_from('<q', self.exports[export], size_at + 8)[0]
        for i, e in enumerate(self.exports):
            size, offset = struct.unpack_from('<qq', e, size_at)
            if i == export:
                struct.pack_into('<q', e, size_at, size + len(data))
                struct.pack_into('<5i', e, deps, first, a, b + 1, c, d)
                continue
            if offset > start:
                struct.pack_into('<q', e, size_at + 8, offset + len(data))
            other = struct.unpack_from('<i', e, deps)[0]
            if other >= at:
                struct.pack_into('<i', e, deps, other + 1)
        self.imports, new_imports = self.imports[:s['import_count']], self.imports[s['import_count']:]
        out = bytearray(self.build()[0])                      # names, existing imports and exports, shifted offsets
        new = Package(bytes(out), b'').s
        extra = b''.join(struct.pack('<7i', *cp, *cn, outer, *on) for cp, cn, outer, on in new_imports)
        pos = self.field_pos
        for k in ('export_off', 'depends_off', 'softref_off', 'searchable_off', 'thumb_off', 'asset_registry_off',
                  'world_tile_off', 'preload_off'):
            if new[k] > 0:
                struct.pack_into('<i', out, pos[k], new[k] + added)
        struct.pack_into('<i', out, pos['import_count'], s['import_count'] + len(new_imports))
        struct.pack_into('<i', out, pos['preload_count'], len(preload))
        struct.pack_into('<i', out, pos['total_header'], new['total_header'] + added + 4)
        struct.pack_into('<q', out, pos['bulk_start'], new['bulk_start'] + added + 4 + len(data))
        for i in range(len(self.exports)):
            p = new['export_off'] + i * self.export_size + size_at + 8
            struct.pack_into('<q', out, p, struct.unpack_from('<q', out, p)[0] + added + 4)
        out = out[:new['export_off']] + extra + out[new['export_off']:new['preload_off']] + struct.pack('<%di' % len(preload), *preload)
        at = start - s['total_header']
        return bytes(out), self.body[:at] + data + self.body[at:]

    def resized(self, grown):
        """Header for a .uexp whose single export became `grown` bytes longer."""
        assert len(self.exports) == 1
        at = self.serial_offset_pos() - 8
        size = struct.unpack_from('<q', self.exports[0], at)[0]
        struct.pack_into('<q', self.exports[0], at, size + grown)
        out = bytearray(self.build()[0])
        struct.pack_into('<q', out, self.bulk_start_pos, self.s['bulk_start'] + grown)
        return bytes(out)

    def serial_offset_pos(self):
        # 4.17 FObjectExport: ClassIndex, SuperIndex, TemplateIndex, OuterIndex (4x i32), ObjectName (8),
        # ObjectFlags (u32), SerialSize (i64), SerialOffset (i64)
        return 4 * 4 + 8 + 4 + 8
