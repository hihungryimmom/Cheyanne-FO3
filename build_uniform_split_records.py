import os
from pathlib import Path
from struct import pack, pack_into, unpack_from

from inspect_fo3_race import fields
from prototype_race import sub


source = Path(os.environ["FO3_MO2_MODS"]) / 'M200 Outfit/M200Outfit.esp'
stage = Path("uniform-split")
raw = source.read_bytes()
group_at = 24 + unpack_from("<I", raw, 4)[0]
group = bytearray(raw[group_at:group_at+24])
assert group[:4] == b"GRUP" and group[8:12] == b"ARMO"
# The glove-removal build wrote 48 as the group size. Parse the sole ARMO group to EOF and correct it.

records = {}
at = group_at + 24
while at < len(raw):
    kind, length, flags, form = unpack_from("<4sIII", raw, at)
    assert kind == b"ARMO" and not flags
    records[form] = raw[at:at+24+length]
    at += 24 + length

assert at == len(raw) and set(records) == {0x01000800, 0x01000801, 0x01000803, 0x01000804}

original_id = 0x01000800
new_id = 0x01000805
original = records[original_id]
assert new_id not in records
assert dict(fields(original[24:]))[b"EDID"] == b"GF2M200Uniform\0"


def armor(part, form, slot, value):
    model = f"M200/Outfit/Uniform{part}.nif"
    assert (stage / "meshes" / model).is_file()
    model_path = model.replace("/", "\\").encode() + b"\0"
    current = dict(fields(original[24:]))
    replacements = {
        b"FULL": f"M200 Uniform {part}".encode() + b"\0",
        b"BMDT": pack("<I", 1 << slot) + current[b"BMDT"][4:],
        b"MODL": model_path,
        b"MOD3": model_path,
        b"DATA": pack("<iif", value, 100, 1.5),
    }
    if form != original_id:
        replacements[b"EDID"] = b"GF2M200UniformBottom\0"
    payload = b"".join(sub(tag, replacements.get(tag, data)) for tag, data in fields(original[24:]))
    header = bytearray(original[:24])
    pack_into("<I", header, 4, len(payload))
    pack_into("<I", header, 12, form)
    return header + payload


records[original_id] = armor("Top", original_id, 2, 8)
records[new_id] = armor("Bottom", new_id, 18, 7)
payload = b"".join(records.values())
pack_into("<I", group, 4, 24 + len(payload))
header = bytearray(raw[:group_at])
assert header[24:28] == b"HEDR"
_, old_count, next_form = unpack_from("<fII", header, 30)
assert next_form == new_id & 0xFFFFFF
pack_into("<II", header, 34, old_count + 1, next_form + 1)
(stage / source.name).write_bytes(header + group + payload)
print("M200 Uniform Top: 000800 / UpperBody; M200 Uniform Bottom: 000805 / BodyAddOn2")
