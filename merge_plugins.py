"""Combine the Cheyanne race and outfit plugins into Cheyanne.esp."""

import argparse
from pathlib import Path
from struct import pack_into, unpack_from

from inspect_fo3_race import fields


def read_plugin(data):
    signature, size, _, form_id = unpack_from("<4sIII", data)
    if signature != b"TES4" or form_id != 0:
        raise ValueError("Expected a Fallout 3 plugin header")
    offset = 24 + size
    header = bytearray(data[:offset])
    if [value for key, value in fields(header[24:]) if key == b"MAST"] != [b"Fallout3.esm\0"]:
        raise ValueError("Expected Fallout3.esm as the only master")
    groups = {}
    while offset < len(data):
        signature, size, label, kind = unpack_from("<4sI4sI", data, offset)
        end = offset + size
        if signature != b"GRUP" or kind != 0 or size < 24 or end > len(data) or label in groups:
            raise ValueError("Invalid or unsupported top-level group")
        group = bytearray(data[offset:end])
        offset = end
        groups[label] = group
    return header, groups


def records(group):
    offset = 24
    while offset < len(group):
        signature, size, flags, form_id = unpack_from("<4sIII", group, offset)
        end = offset + 24 + size
        if signature != group[8:12] or end > len(group) or form_id >> 24 != 1:
            raise ValueError("Invalid record type, length, or local FormID")
        yield offset, signature, flags, form_id, group[offset + 24:end]
        offset = end


def merge(race_data, outfit_data):
    header, race_groups = read_plugin(race_data)
    _, outfit_groups = read_plugin(outfit_data)
    if tuple(race_groups) != (b"HAIR", b"EYES", b"RACE", b"NPC_") or tuple(outfit_groups) != (b"ARMO",):
        raise ValueError("Expected the Cheyanne race and outfit group layouts")
    ids = [form_id for group in race_groups.values() for _, _, _, form_id, _ in records(group)]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate race FormIDs")
    next_form = max(ids) + 1
    armor = outfit_groups[b"ARMO"]
    armor_records = list(records(armor))
    for offset, _, flags, _, payload in armor_records:
        # The outfit records contain no FormID fields.
        tags = tuple(tag for tag, _ in fields(payload))
        if flags or tags != (b"EDID", b"OBND", b"FULL", b"BMDT", b"MODL", b"MOD3", b"ETYP", b"DATA", b"DNAM"):
            raise ValueError("Unsupported outfit record layout")
        pack_into("<I", armor, offset + 12, next_form)
        next_form += 1

    groups = [race_groups[b"HAIR"], race_groups[b"EYES"], race_groups[b"RACE"], armor, race_groups[b"NPC_"]]
    if header[24:30] != b"HEDR\x0c\x00":
        raise ValueError("Expected a 12-byte HEDR subrecord")
    pack_into("<II", header, 34, len(ids) + len(armor_records) + len(groups), next_form & 0xFFFFFF)
    return bytes(header) + b"".join(groups)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("race", type=Path)
    parser.add_argument("outfit", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_bytes(merge(args.race.read_bytes(), args.outfit.read_bytes()))
