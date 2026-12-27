import os
from ctypes import c_uint16, create_string_buffer
from pathlib import Path

from prototype_body import NifFile, PynBufferTypes, nifly
from io_scene_nifly.pyn.nifdefs import NiShapeBuf


relative = Path("meshes/M200/Outfit/Uniform.nif")
installed = Path(os.environ["FO3_MO2_MODS"]) / 'M200 Outfit' / relative
stage = Path("uniform-split").resolve()
source = NifFile(str(installed))
body = source.shape_dict["M200Body"]
skeleton = NifFile(str(Path("reference/meshes/characters/_male/skeleton.nif").resolve()))


def exposed(vertex):
    # Keep skin tucked into the openings above the shirt hem and below the collar.
    x, _, z = vertex
    return z <= 87 or (z >= 102.5 and abs(x) <= 6.5)


keep = {i for i, v in enumerate(body.verts) if exposed(v)}
body_tris = [tri for tri in body.tris if all(i in keep for i in tri)]
used = sorted({i for tri in body_tris for i in tri})
remap = {old: new for new, old in enumerate(used)}
assert 0 < len(body_tris) < len(body.tris)


def texture_paths(shape):
    paths = []
    for slot in range(6):
        name = create_string_buffer(512)
        nifly.getShaderTextureSlot(shape.file._handle, shape._handle, slot, name, len(name))
        paths.append(name.value)
    return paths


def data(shape):
    if shape is body:
        return (
            [shape.verts[i] for i in used],
            [tuple(remap[i] for i in tri) for tri in body_tris],
            [shape.uvs[i] for i in used],
            [shape.normals[i] for i in used],
            {b: [(remap[i], w) for i, w in pairs if i in remap]
             for b, pairs in shape.bone_weights.items()},
        )
    return shape.verts, shape.tris, shape.uvs, shape.normals, shape.bone_weights


def build(candidate, originals):
    candidate.parent.mkdir(parents=True, exist_ok=True)
    staged = NifFile()
    staged.initialize("FO3", str(candidate))
    for original in originals:
        positions, triangles, uvs, normals, weights = data(original)
        geometry = NiShapeBuf()
        geometry.bufType = PynBufferTypes.NiTriShapeBufType
        geometry.flags = original.properties.flags
        shape = staged.createShapeFromData(original.name, positions, triangles, uvs, normals, props=geometry)
        for bone, pairs in weights.items():
            if pairs:
                shape.add_bone(bone, skeleton.get_node_xform_to_global(bone))
        shape.set_global_to_skin(original.global_to_skin)
        shape.transform = original.transform
        for bone, pairs in weights.items():
            if pairs:
                shape.set_skin_to_bone_xform(bone, original.get_shape_skin_to_bone(bone))
                shape.setShapeWeights(bone, pairs)
        partitions = {(part.flags, part.id) for part in original.partitions}
        assert len(partitions) == 1, (original.name, partitions)
        part, = partitions
        nifly.setPartitions(staged._handle, shape._handle, (c_uint16 * 2)(*part), 1,
                            (c_uint16 * len(triangles))(), len(triangles))
        shader = original.shader.properties
        new_shader = shape.shader.properties
        for key in ("Shader_Type", "Shader_Flags_1", "Shader_Flags_2"):
            setattr(new_shader, key, getattr(shader, key))
        shape.save_shader_attributes()
        for slot, path in enumerate(texture_paths(original)):
            if path:
                nifly.setShaderTextureSlot(staged._handle, shape._handle, slot, path)
        if original.name == "M200_card.001":
            shape.has_alpha_property = True
            shape.alpha_property.properties.flags = 4844
            shape.alpha_property.properties.threshold = 128
            shape.save_alpha_property()

    staged.save()
    verified = NifFile(str(candidate))
    assert list(verified.shape_dict) == [shape.name for shape in originals]
    for actual in verified.shapes:
        original = source.shape_dict[actual.name]
        verts, tris, uvs, normals, weights = data(original)
        assert (actual.verts, actual.tris, actual.uvs) == (verts, tris, uvs), actual.name
        assert all(abs(x-y) < 1e-6 for lhs, rhs in zip(actual.normals, normals, strict=True)
                   for x, y in zip(lhs, rhs, strict=True)), actual.name
        assert texture_paths(actual) == texture_paths(original), actual.name
        assert set(actual.bone_weights) == {b for b, pairs in weights.items() if pairs}, actual.name
        for bone, observed in actual.bone_weights.items():
            expected = dict(weights[bone])
            assert dict(observed).keys() == expected.keys(), (actual.name, bone)
            assert all(abs(expected[i] - w) <= 1e-6 for i, w in observed), (actual.name, bone)
        assert actual.properties.flags == original.properties.flags
        assert {p.id for p in actual.partitions} == {p.id for p in original.partitions}, (actual.name, [(p.id,p.flags) for p in actual.partitions], [(p.id,p.flags) for p in original.partitions])
        for key in ("Shader_Type", "Shader_Flags_1", "Shader_Flags_2"):
            assert getattr(actual.shader.properties, key) == getattr(original.shader.properties, key)

lower_names = {"M200_belt", "M200_bag1", "M200_skirt", "M200_boots.001", "M200_socks"}
lower = [shape for shape in source.shapes if shape.name in lower_names]
upper = [shape for shape in source.shapes if shape.name not in lower_names]
assert {shape.name for shape in lower} == lower_names
assert body in upper
for filename, shapes in (("UniformTop.nif", upper), ("UniformBottom.nif", lower)):
    target = stage / relative.with_name(filename)
    build(target, shapes)
    print(filename, "shapes:", ", ".join(shape.name for shape in shapes), flush=True)
print(f"Upper body triangles: {len(body.tris)} -> {len(body_tris)}", flush=True)
