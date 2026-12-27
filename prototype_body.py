import os
import sys
from collections import defaultdict
from pathlib import Path

from mathutils import Matrix, Vector
sys.path.insert(0, str(Path(__file__).resolve().parent))
from bake_saved_shape import SavedShape

sys.path.insert(0, str(Path("tools").resolve()))
import io_scene_nifly
from io_scene_nifly.pyn.blocks.niffile import NifFile
from io_scene_nifly.pyn.nifdefs import PynBufferTypes
from io_scene_nifly.pyn.niflydll import nifly
from io_scene_nifly.pyn.structs import TransformBuf

TORSO = {
    "Pelvis_skin": "Pelvis", "Pelvis_Rear_skin": "Pelvis",
    "Belly_skin": "Spine", "UpperBelly_skin": "Spine1",
    "Spine1_skin": "Spine1", "Spine1_Rear_skin": "Spine1", "SPINE1": "Spine1",
    "Spine2_skin": "Spine2", "Spine2_Rear_skin": "Spine2", "SPINE2": "Spine2",
    "Chest": "Spine2", "Chest_skin": "Spine2", "Chest_Rear_Skin": "Spine2",
    "Chest_Upper_skin": "Spine2", "L_RibHelper": "Spine2", "R_RibHelper": "Spine2",
    "LBreast_skin": "Spine2", "RBreast_skin": "Spine2",
    "LButtFat_skin": "Pelvis", "RButtFat_skin": "Pelvis",
    "Neck_Low_skin": "Neck", "Neck_skin": "Neck1",
}
LIMBS = {
    "Arm_Collarbone_skin": "Clavicle", "Arm_ShoulderFat_skin": "UpperArm",
    "Arm_UpperArm_skin": "UpperArm", "Arm_UpperFat_skin": "UpperArm",
    "Arm_UpperTwist1_skin": "UpArmTwistBone", "Arm_UpperTwist2_skin": "UpArmTwistBone",
    "Arm_ForeArm1": "Forearm", "Arm_ForeArm1_skin": "Forearm",
    "Arm_ForeArm2_skin": "ForeTwist", "Arm_ForeArm3_skin": "ForeTwist",
    "Arm_Hand": "Hand",
    "Leg_Thigh_skin": "Thigh", "Leg_Thigh_Low_skin": "Thigh",
    "Leg_Thigh_Fat_skin": "Thigh", "Leg_Calf_skin": "Calf", "Leg_Calf_Low_skin": "Calf",
    "Leg_Foot": "Foot", "Leg_Toe1": "Toe0",
}


def target_bone(source):
    if source in TORSO:
        return "Bip01 " + TORSO[source]
    side, limb = source[0], LIMBS[source[1:]]
    space = "" if limb == "UpArmTwistBone" else " "
    return "Bip01 " + side + space + limb


def main():
    io_scene_nifly.register()
    mods = Path(os.environ["M200_MODS"])
    body, = mods.glob("*/meshes/M200/M200_body_cbbe.nif")
    source, = NifFile(str(body)).shapes
    skeleton = NifFile(str(Path("reference/meshes/characters/_male/skeleton.nif").resolve()))
    original_body = NifFile(str(Path("reference/meshes/characters/_male/femaleupperbody.nif").resolve()))
    shader_template = original_body.shape_dict["UpperBody"].shader.properties

    source_skeleton, = mods.glob("*/meshes/Actors/Character/CharacterAssets/skeleton.nif")
    points, normals = SavedShape(NifFile(str(source_skeleton))).bake(source)
    neck = skeleton.get_node_xform_to_global("Bip01 Neck1").translation[2]
    foot = min(v.z for v in points)
    top = max(v.z for v in points)
    scale = neck / (top - foot)
    vertices = [(x * scale, y * scale, (z - foot) * scale) for x, y, z in points]
    print("Source body fit", round(foot, 2), round(top, 2), round(scale, 4))

    by_vertex = [defaultdict(float) for _ in vertices]
    for bone, weights in source.bone_weights.items():
        target = target_bone(bone)
        for vertex, weight in weights:
            by_vertex[vertex][target] += weight
    by_bone = defaultdict(list)
    for vertex, weights in enumerate(by_vertex):
        influences = sorted(weights.items(), key=lambda pair: -pair[1])[:4]
        total = sum(weight for _, weight in influences)
        if total == 0:
            raise ValueError(f"Source vertex {vertex} has no skin weight")
        for bone, weight in influences:
            by_bone[bone].append((vertex, weight / total))

    output = Path("prototype/M200_body.nif").resolve()
    nif = NifFile()
    nif.initialize("FO3", str(output))
    shape = nif.createShapeFromData("M200Body", vertices, source.tris, source.uvs,
                                    [tuple(normal) for normal in normals], use_type=PynBufferTypes.NiTriShapeBufType)
    identity = TransformBuf()
    identity.set_identity()
    for bone in by_bone:
        shape.add_bone(bone, skeleton.get_node_xform_to_global(bone))
    shape.set_global_to_skin(identity)
    for bone, weights in by_bone.items():
        target = skeleton.get_node_xform_to_global(bone)
        rotation = Matrix([list(row) for row in target.rotation])
        inverse = rotation.transposed()
        bind = TransformBuf()
        bind.store(-(inverse @ Vector(target.translation)) / target.scale,
                   inverse, [1 / target.scale] * 3)
        shape.set_skin_to_bone_xform(bone, bind)
        shape.setShapeWeights(bone, weights)

    shape.shader.properties.bufType = PynBufferTypes.BSShaderPPLightingPropertyBufType
    shape.shader.properties.Shader_Flags_1 = shader_template.Shader_Flags_1
    shape.shader.properties.Shader_Flags_2 = shader_template.Shader_Flags_2
    shape.save_shader_attributes()
    for index, name in enumerate(("Diffuse", "Normal")):
        texture = "textures\\" + source.shader.textures[name].replace("/", "\\")
        nifly.setShaderTextureSlot(nif._handle, shape._handle, index, texture.encode())
    nif.save()

    sample, = NifFile(str(output)).shapes
    print(sample.file.game, sample.blockname, sample.skin_instance_name,
          len(sample.verts), len(sample.tris), len(sample.bone_names))


if __name__ == "__main__":
    main()
