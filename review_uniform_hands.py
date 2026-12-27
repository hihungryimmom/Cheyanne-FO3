import os
from ctypes import create_string_buffer
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

from bake_saved_shape import matrix
from prototype_body import NifFile, nifly

mods = Path(os.environ["FO3_MO2_MODS"])
outfit = mods / "M200 Outfit"
race = mods / "M200 Model Test"
body_path = outfit / "meshes/M200/Outfit/Uniform.nif"
race_path = race / "meshes/M200"

bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)
scene = bpy.context.scene
palette = {
    "Skin": (.72, .53, .42, 1),
    "Hair": (.34, .29, .25, 1),
    "Eyes": (.32, .42, .50, 1),
    "Cloth": (.19, .30, .38, 1),
}

def texture_path(shape):
    buf = create_string_buffer(512)
    nifly.getShaderTextureSlot(shape.file._handle, shape._handle, 0, buf, len(buf))
    if buf.value:
        for root in (outfit, race, Path("cheyanne-hand-preview").resolve()):
            path = root / buf.value.decode()
            if path.is_file():
                return path
    if shape.name in ("LeftHand:0", "RightHand:0"):
        return Path("reference/textures/characters/female/handfemale.dds").resolve()
    return None


def add_shape(shape, color, transform, deform=None):
    mesh = bpy.data.meshes.new(shape.name)
    vertices = deform(shape) if deform else shape.verts
    mesh.from_pydata([transform @ Vector(v) for v in vertices], [], shape.tris)
    mesh.update()
    obj = bpy.data.objects.new(shape.name, mesh)
    bpy.context.collection.objects.link(obj)
    obj.color = palette[color]
    for polygon in mesh.polygons:
        polygon.use_smooth = True
    path = texture_path(shape)
    if not path:
        print("Preview solid:", shape.name, flush=True)
        return
    print("Texture:", shape.name, path.name, flush=True)
    material = bpy.data.materials.new(shape.name)
    material.diffuse_color = palette[color]
    material.use_nodes = True
    obj.data.materials.append(material)
    node = material.node_tree.nodes.new("ShaderNodeTexImage")
    node.image = bpy.data.images.load(str(path), check_existing=True)
    material.node_tree.nodes.active = node
    uv = mesh.uv_layers.new()
    for loop in mesh.loops:
        u, v = shape.uvs[loop.vertex_index]
        uv.data[loop.index].uv = u, 1 - v


def load_character(uniform=body_path, deform=None, hands_path=race_path):
    for shape in NifFile(str(uniform.resolve())).shapes:
        add_shape(shape, "Skin" if shape.name == "M200Body" else "Cloth", Matrix.Identity(4), deform)
    face = NifFile(str(race_path / "FaceNeck.nif")).shapes[0]
    head_transform = matrix(face.transform)
    add_shape(face, "Skin", head_transform)
    for stem, color in (("Hair", "Hair"), ("EyeLeft", "Eyes"), ("EyeRight", "Eyes"),
                        ("LeftHand", "Skin"), ("RightHand", "Skin")):
        part_folder = hands_path if stem.endswith("Hand") else race_path
        for shape in NifFile(str(part_folder / f"{stem}.nif")).shapes:
            if shape.name == "Hat":
                continue
            if stem.endswith("Hand"):
                add_shape(shape, color, Matrix.Identity(4), deform)
            else:
                add_shape(shape, color, head_transform)


scene.render.engine = "BLENDER_WORKBENCH"
scene.render.resolution_percentage = 100
shading = scene.display.shading
shading.color_type = "TEXTURE"
shading.show_cavity = True
shading.cavity_type = "BOTH"
shading.background_type = "WORLD"
scene.world.color = (.085, .085, .085)
bpy.ops.object.camera_add()
camera = bpy.context.object
camera.data.type = "ORTHO"
scene.camera = camera

def render(name, center, offset, size, frame):
    camera.location = Vector(center) + Vector(offset)
    camera.rotation_euler = (Vector(center) - camera.location).to_track_quat("-Z", "Y").to_euler()
    camera.data.ortho_scale = size
    scene.render.resolution_x, scene.render.resolution_y = frame
    scene.render.filepath = str(Path(f"prototype/uniform-hands-{name}.png").resolve())
    bpy.ops.render.render(write_still=True)

if __name__ == "__main__":
    load_character()
    render("front", (0, 0, 64), (0, 220, 0), 144, (800, 940))
    render("back", (0, 0, 64), (0, -220, 0), 144, (800, 940))
    shading.color_type = "OBJECT"
    render("left-detail", (-47, 2, 86), (0, 125, 38), 27, (420, 304))
    render("right-detail", (47, 2, 86), (0, 125, 38), 27, (420, 304))
