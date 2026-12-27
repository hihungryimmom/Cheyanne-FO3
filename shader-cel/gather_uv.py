import os
from ctypes import create_string_buffer
from pathlib import Path
import json
import math
from prototype_body import NifFile,nifly

mods=Path(os.environ["FO3_MO2_MODS"])
parts={
 "M200 Outfit":["Outfit/Uniform.nif","Outfit/Jacket.nif","Outfit/Backpack.nif","Outfit/Hat.nif"],
 "M200 Model Test":["FaceNeck.nif","Hair.nif","EyeLeft.nif","EyeRight.nif","LeftHand.nif","RightHand.nif","M200_body.nif"]
}
atlasses={}
for mod, names in parts.items():
 for name in names:
  p=mods/mod/"meshes/M200"/name
  for shape in NifFile(str(p)).shapes:
   buf=create_string_buffer(512)
   nifly.getShaderTextureSlot(shape.file._handle,shape._handle,0,buf,len(buf))
   atlas=buf.value.decode().replace(chr(92),"/").lower()
   if not atlas.startswith("textures/m200/"):
    continue
   boxes=atlasses.setdefault(atlas,[])
   uvs=shape.uvs
   for tri in shape.tris:
    a,b=zip(*(uvs[i] for i in tri))
    low,high=min(a),max(a)
    vlo,vhi=min(b),max(b)
    boxes.append((low,high,vlo,vhi))
Path("shader-cel/build/uv-gutters.json").write_text(json.dumps(atlasses))
print("Atlas UV bounds checked for",len(atlasses),"distinct source textures.")
