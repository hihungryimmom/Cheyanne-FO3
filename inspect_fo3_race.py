import os
import struct
import zlib
from pathlib import Path

MASTER = Path(os.environ.get("FO3_MASTER", "Fallout3.esm"))


def records(data, start, end):
    while start < end:
        tag, length, flags, form = struct.unpack_from("<4sIII", data, start)
        payload = start + 24
        if tag == b"GRUP":
            if data[start + 8:start + 12] == b"RACE":
                yield from records(data, payload, start + length)
            start += length
        else:
            if tag == b"RACE":
                body = data[payload:payload + length]
                yield form, zlib.decompress(body[4:]) if flags & 0x40000 else body
            start = payload + length


def fields(data):
    index = 0
    while index < len(data):
        tag, size = struct.unpack_from("<4sH", data, index)
        index += 6
        yield tag, data[index:index + size]
        index += size


if __name__ == "__main__":
    for form, data in records(MASTER.read_bytes(), 0, MASTER.stat().st_size):
        props = list(fields(data))
        if props[0][1].lower() == b"caucasian\0":
            print(f"{form:08X}")
            for key, value in props:
                print(key.decode(), len(value), value.rstrip(b"\0") if key in
                      (b"MODL", b"ICON", b"EDID", b"FULL", b"DESC") else value[:12].hex())
            break
