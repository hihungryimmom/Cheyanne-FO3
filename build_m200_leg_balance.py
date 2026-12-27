import os
from collections import defaultdict
from ctypes import c_uint16, create_string_buffer
from pathlib import Path

from mathutils import Matrix, Vector

from prototype_body import NifFile, PynBufferTypes, nifly
from io_scene_nifly.pyn.nifdefs import NiShapeBuf

MODS = Path(os.environ["FO3_MO2_MODS"])
STAGE = Path("m200-leg-balance-fix").resolve()
UNIFORM = Path("meshes/M200/Outfit/Uniform.nif")
RACE_BODY = Path("meshes/M200/M200_body.nif")
skeleton = NifFile(str(Path("reference/meshes/characters/_male/skeleton.nif").resolve()))
uniform = NifFile(str(MODS / "M200 Outfit" / UNIFORM))
uniform_body = uniform.shape_dict["M200Body"]
race_body, = NifFile(str(MODS / "M200 Model Test" / RACE_BODY)).shapes
baseline, = NifFile(str(Path("prototype/M200_body.nif").resolve())).shapes
assert race_body.uvs == baseline.uvs and race_body.tris == baseline.tris

# Correct the measured outward bow at mid-calf while retaining the ankle and knee joint locations.
profile = [
    (16, 0.00, 0.00), (19, 0.00, 0.11), (21, -0.10, 0.20),
    (24, -0.92, 0.72), (27, -1.35, 0.82), (30, -1.42, 0.52),
    (33, -1.09, 0.11), (36, -0.25, -0.43), (39, 0.23, -0.83),
    (42, 0.26, -0.56), (45, 0.16, -0.18), (48, 0.00, 0.00),
]


def shift(z,x):
    if z <= profile[0][0] or z >= profile[-1][0]:
        return Vector()
    i = next(i for i,p in enumerate(profile[1:]) if z <= p[0])
    a,b = profile[i:i+2]
    prev,next_ = profile[max(0,i-1)],profile[min(len(profile)-1,i+2)]
    span = b[0]-a[0]
    t = (z-a[0])/span
    basis = (2*t**3-3*t**2+1,t**3-2*t**2+t,-2*t**3+3*t**2,t**3-t**2)
    values = []
    for axis in (1,2):
        m0 = (b[axis]-prev[axis])/(b[0]-prev[0]) if i else 0.
        m1 = (next_[axis]-a[axis])/(next_[0]-a[0]) if i+2 < len(profile) else 0.
        values.append(basis[0]*a[axis]+basis[1]*span*m0+basis[2]*b[axis]+basis[3]*span*m1)
    dx,dy = values
    return Vector((dx if x>0 else -dx,dy,0.))


def by_vertex(shape):
    result = [{} for _ in shape.verts]
    for bone, pairs in shape.bone_weights.items():
        for i,w in pairs:
            if w>0:
                result[i][bone]=w
    return result


def by_bone(vertices):
    result=defaultdict(list)
    for i,weights in enumerate(vertices):
        for b,w in weights.items():
            result[b].append((i,w))
    return result


def smooth_positions(shape):
    positions = list(shape.verts)
    normals = list(shape.normals)
    for i,(x,y,z) in enumerate(shape.verts):
        if not 16 < z < 48:
            continue
        positions[i] = tuple(Vector((x,y,z)) + shift(z,x))
        slope = (shift(z+.002,x)-shift(z-.002,x))/.004
        tangent = Matrix(((1,0,slope.x),(0,1,slope.y),(0,0,1)))
        normals[i] = tuple((tangent.inverted().transposed() @ Vector(normals[i])).normalized())
    return positions,normals


def shell(path):
    path.parent.mkdir(parents=True,exist_ok=True)
    nif = NifFile()
    nif.initialize("FO3",str(path))
    return nif


def textures(shape):
    result=[]
    for i in range(3):
        buf=create_string_buffer(512)
        nifly.getShaderTextureSlot(shape.file._handle,shape._handle,i,buf,len(buf))
        result.append(buf.value)
    return result


def add(target,original,positions,normals,weights):
    geometry=NiShapeBuf()
    geometry.bufType=PynBufferTypes.NiTriShapeBufType
    geometry.flags=original.properties.flags
    shape=target.createShapeFromData(original.name,positions,original.tris,original.uvs,normals,props=geometry)
    for bone in weights:
        shape.add_bone(bone,skeleton.get_node_xform_to_global(bone))
    shape.set_global_to_skin(original.global_to_skin)
    shape.transform=original.transform
    for bone,pairs in weights.items():
        ref = original
        if bone not in original.bone_names:
            ref = uniform_body if bone in uniform_body.bone_names else baseline
        shape.set_skin_to_bone_xform(bone,ref.get_shape_skin_to_bone(bone))
        shape.setShapeWeights(bone,pairs)
    count=len(original.tris)
    nifly.setPartitions(target._handle,shape._handle,(c_uint16*2)(257,0),1,(c_uint16*count)(),count)
    shader=shape.shader.properties
    shader.bufType=PynBufferTypes.BSShaderPPLightingPropertyBufType
    shader.Shader_Type=original.shader.properties.Shader_Type
    shader.Shader_Flags_1=original.shader.properties.Shader_Flags_1
    shader.Shader_Flags_2=original.shader.properties.Shader_Flags_2
    shape.save_shader_attributes()
    for i,texture in enumerate(textures(original)):
        if texture:
            nifly.setShaderTextureSlot(target._handle,shape._handle,i,texture)
    if original.name=="M200_card.001":
        shape.has_alpha_property=True
        shape.alpha_property.properties.flags=4844
        shape.alpha_property.properties.threshold=128
        shape.save_alpha_property()


changed={"M200Body","M200_socks","M200_boots.001"}
revised_pos,revised_norm=smooth_positions(uniform_body)
stage_uniform=shell(STAGE/UNIFORM)
for shape in uniform.shapes:
    if shape.name==uniform_body.name:
        pos,norm=revised_pos,revised_norm
    elif shape.name in changed:
        pos,norm=smooth_positions(shape)
    else:
        pos,norm=shape.verts,shape.normals
    add(stage_uniform,shape,pos,norm,shape.bone_weights)
stage_uniform.save()

race_pos = list(race_body.verts)
race_norm = list(race_body.normals)
race_w=by_vertex(race_body)
baseline_w=by_vertex(baseline)
uniform_w=by_vertex(uniform_body)
# Arm trimming and the garment-only hip correction do not enter this lower-leg range.
ind_race=[i for i,v in enumerate(race_body.verts) if v[2]<52.]
ind_uniform=[i for i,v in enumerate(uniform_body.verts) if v[2]<52.]
for ir,iu in zip(ind_race,ind_uniform,strict=True):
    assert race_body.uvs[ir]==uniform_body.uvs[iu]
    assert race_body.verts[ir][2]==uniform_body.verts[iu][2]
    race_pos[ir]=revised_pos[iu]
    race_norm[ir]=revised_norm[iu]
    race_w[ir]=uniform_w[iu]
for i,v in enumerate(race_body.verts):
    if 52. <= v[2] < 78.:
        race_w[i]=baseline_w[i]
stage_race=shell(STAGE/RACE_BODY)
add(stage_race,race_body,race_pos,race_norm,by_bone(race_w))
stage_race.save()

def clean_weight_diff(a,b):
    return all(abs(a.get(k,0)-b.get(k,0)) < 1.e-6 for k in a.keys()|b.keys())


installed_uniform=NifFile(str(STAGE/UNIFORM))
for shape in installed_uniform.shapes:
    prior=uniform.shape_dict[shape.name]
    assert shape.tris==prior.tris and shape.uvs==prior.uvs and textures(shape)==textures(prior)
    for i,(a,b) in enumerate(zip(by_vertex(shape),by_vertex(prior),strict=True)):
        assert clean_weight_diff(a,b)
        if shape.name not in changed or not 16 < prior.verts[i][2] < 48:
            assert shape.verts[i]==prior.verts[i]
built,=NifFile(str(STAGE/RACE_BODY)).shapes
assert built.tris==race_body.tris and built.uvs==race_body.uvs and textures(built)==textures(race_body)
arm_markers=("Arm","ForeTwist"," Hand")
modified = 0
for i,(a,b,before) in enumerate(zip(by_vertex(built),race_w,by_vertex(race_body),strict=True)):
    assert clean_weight_diff(a,b)
    assert len(a)<=4 and abs(sum(a.values())-1)<.001
    if race_body.verts[i][2]<78:
        assert not any(any(token in bone for token in arm_markers) for bone in a)
        modified += not clean_weight_diff(a,before)
    else:
        assert built.verts[i]==race_body.verts[i] and clean_weight_diff(a,before)
print("Unclothed body weights repaired:",modified)
print("Uniform ankle and knee weights preserved; neutral calf profile corrected.")
