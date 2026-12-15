"""Read files from, and write, UE 4.17 .pak archives (version 4, unencrypted)."""
import hashlib
import os
import struct
import zlib

MAGIC, VERSION = 0x5A6F12E1, 4
FOOTER = 1 + 4 + 4 + 8 + 8 + 20        # encrypted flag, magic, version, index offset, index size, sha1


MIN_SIZE = 1 << 20                     # the game crashed while loading from a 20 KB pak
PADDING = 'PWND/Content/PWNDRevival/padding.bin'


class PakError(Exception):
    pass


class PakReader:
    def __init__(self, path):
        self.path = path
        size = os.path.getsize(path)
        with open(path, 'rb') as f:
            f.seek(size - FOOTER)
            encrypted, magic, ver, off, isz = struct.unpack('<BIIQQ', f.read(25))
            if magic != MAGIC or ver != VERSION or encrypted:
                raise PakError(f'{os.path.basename(path)} is not a pak this tool can read')
            f.seek(off)
            index = f.read(isz)
        self.entries = {}
        pos = 0

        def string():
            nonlocal pos
            n = struct.unpack_from('<i', index, pos)[0]
            pos += 4
            if n < 0:
                s = index[pos:pos - 2 * n].decode('utf-16le')
                pos -= 2 * n
            else:
                s = index[pos:pos + n].decode('latin1')
                pos += n
            return s.rstrip('\0')

        self.mount = string()
        count = struct.unpack_from('<i', index, pos)[0]
        pos += 4
        for _ in range(count):
            name = string()
            offset, csize, usize, method = struct.unpack_from('<QQQI', index, pos)
            pos += 28 + 20
            blocks = []
            if method:
                n = struct.unpack_from('<i', index, pos)[0]
                pos += 4
                for _ in range(n):
                    blocks.append(struct.unpack_from('<QQ', index, pos))
                    pos += 16
            pos += 5                    # encrypted flag, compression block size
            self.entries[name] = (offset, csize, usize, method, blocks)

    def read(self, name):
        try:
            offset, _, usize, method, blocks = self.entries[name]
        except KeyError:
            raise PakError(f'{name} is missing from {os.path.basename(self.path)}') from None
        with open(self.path, 'rb') as f:
            if not method:
                f.seek(offset + 53)     # the entry record is repeated in front of the data
                data = f.read(usize)
            elif method == 1:
                out = []
                for start, end in blocks:
                    f.seek(start)
                    out.append(zlib.decompress(f.read(end - start)))
                data = b''.join(out)
            else:
                raise PakError(f'{name}: unsupported compression method {method}')
        if len(data) != usize:
            raise PakError(f'{name}: expected {usize} bytes, got {len(data)}')
        return data


def _fstring(s):
    b = s.encode('ascii') + b'\0'
    return struct.pack('<i', len(b)) + b


def write_pak(path, files):
    """files: {'PWND/Content/...': bytes}. Written to a temp file first, then moved into place."""
    missing = MIN_SIZE - sum(map(len, files.values()))
    if missing > 0:
        files = {**files, PADDING: b'\0' * missing}
    blob, index = bytearray(), bytearray()
    for name, data in files.items():
        tail = struct.pack('<QQI', len(data), len(data), 0) + hashlib.sha1(data).digest() + b'\0' + struct.pack('<I', 0)
        index += _fstring(name) + struct.pack('<Q', len(blob)) + tail
        blob += struct.pack('<Q', 0) + tail + data
    index = _fstring('../../../') + struct.pack('<i', len(files)) + index
    footer = struct.pack('<BIIQQ', 0, MAGIC, VERSION, len(blob), len(index)) + hashlib.sha1(index).digest()
    tmp = path + '.tmp'
    with open(tmp, 'wb') as f:
        f.write(blob + index + footer)
    os.replace(tmp, path)
