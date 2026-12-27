import json
from pathlib import Path
from prototype_body import NifFile
from review_uniform_hands import race_path, body_path
body=NifFile(str(race_path/"M200_body.nif")).shape_dict["M200Body"]
uniform=NifFile(str(body_path)).shape_dict["M200Body"]
assert set(uniform.uvs).issubset(set(body.uvs))
data={"uvs":body.uvs,"z":[v[2] for v in body.verts],"tris":body.tris}
Path("shader-cel/build/body-uv.json").write_text(json.dumps(data))
