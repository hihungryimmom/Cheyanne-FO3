import json
from functools import cache
from math import radians
from pathlib import Path

from mathutils import Matrix, Vector


def matrix(transform):
    result = Matrix([list(row) for row in transform.rotation]).to_4x4()
    result = result @ Matrix.Scale(transform.scale, 4)
    result.translation = Vector(transform.translation)
    return result


def adjustment(values):
    yaw, pitch, roll = (radians(float(values[name])) for name in ("yaw", "pitch", "roll"))
    return (Matrix.Translation(Vector(tuple(float(values[axis]) for axis in "xyz")))
            @ (Matrix.Rotation(roll, 4, "Z") @ Matrix.Rotation(pitch, 4, "Y")
               @ Matrix.Rotation(yaw, 4, "X"))
            @ Matrix.Scale(float(values["scale"]), 4))


class SavedShape:
    def __init__(self, skeleton):
        self.skeleton = skeleton
        self.offsets = {}
        self.poses = {}
        layers = json.loads(Path("m200-port-adjustments.json").read_text(encoding="utf-8"))
        for layer in layers:
            for name, values in layer["transforms"].items():
                if name.endswith("_Offset"):
                    table, node = self.offsets, name
                else:
                    table, node = self.poses, name
                skeleton.nodes[node]
                table[node] = table.get(node, Matrix.Identity(4)) @ adjustment(values)

    @cache
    def posed(self, name):
        node = self.skeleton.nodes[name]
        local = matrix(node.transform)
        if name in self.offsets:
            local = local @ self.offsets[name]
        if name in self.poses:
            local = local @ self.poses[name]
        return self.posed(node.parent.name) @ local if node.parent else local

    def bake(self, shape, attached_bones=None):
        points = [Vector(point) for point in shape.verts]
        transformed = [Vector((0, 0, 0)) for _ in points]
        normals = [Vector((0, 0, 0)) for _ in points]
        for bone, weights in shape.bone_weights.items():
            if attached_bones and bone in attached_bones:
                parent = attached_bones[bone]
                parent_rest = matrix(self.skeleton.get_node_xform_to_global(parent))
                bone_rest = matrix(shape.file.get_node_xform_to_global(bone))
                posed = self.posed(parent) @ parent_rest.inverted() @ bone_rest
            else:
                posed = self.posed(bone)
            deform = posed @ matrix(shape.get_shape_skin_to_bone(bone))
            rotate = deform.to_3x3().inverted().transposed()
            for index, weight in weights:
                transformed[index] += (deform @ points[index]) * weight
                normals[index] += (rotate @ Vector(shape.normals[index])) * weight
        return transformed, [normal.normalized() for normal in normals]
