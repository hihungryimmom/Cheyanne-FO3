from pathlib import Path
from struct import pack

from inspect_fo3_race import MASTER, fields, records


def sub(tag, data):
    return pack("<4sH", tag, len(data)) + data


def record(tag, data, form=0):
    return pack("<4sIIIIHH", tag, len(data), 0, form, 0, 2, 0) + data


def build():
    master = MASTER.read_bytes()
    source, = (data for form, data in records(master, 0, len(master)) if form == 0x19)
    patches = {
        b"EDID": b"GF2M200Race\0",
        b"FULL": b"M200\0",
        b"Characters\\Head\\HeadFemale.NIF\0": b"M200\\M200_face.nif\0",
        b"Characters\\Female\\HeadHuman.dds\0": b"M200\\c_Cheyanne_slg_face_d.dds\0",
        b"Characters\\_Male\\FemaleUpperBody.NIF\0": b"M200\\M200_body.nif\0",
        b"Characters\\Female\\UpperBodyFemale.dds\0": b"M200\\cbbe\\nanabody_d.dds\0",
    }
    result = []
    changed_model = False
    for tag, data in fields(source):
        if tag == b"MODL":
            changed_model = data in patches
        if tag == b"MODT" and changed_model:
            continue
        if tag in (b"EDID", b"FULL"):
            data = patches[tag]
        else:
            data = patches.get(data, data)
        result.append(sub(tag, data))
    race = record(b"RACE", b"".join(result), 0x01000800)
    group = pack("<4sI4sIII", b"GRUP", 24 + len(race), b"RACE", 0, 0, 0) + race
    header = sub(b"HEDR", pack("<fII", .94, 2, 0x801))
    header += sub(b"MAST", b"Fallout3.esm\0") + sub(b"DATA", pack("<Q", len(master)))
    Path("prototype/M200Race-ModelTest.esp").write_bytes(record(b"TES4", header) + group)


if __name__ == "__main__":
    build()
