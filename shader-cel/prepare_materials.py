import os
from pathlib import Path
from io import BytesIO
import json
import numpy as np
from PIL import Image

root=Path("shader-cel")
mods=Path(os.environ["FO3_MO2_MODS"])
staged=root/"mo2"
download = Path(os.environ["CHEYANNE_NORMALMAPS"])
atlasses=json.loads((root/"build/uv-gutters.json").read_text())
tag=bytes.fromhex("a9d2e1523caf01876471163bf2a2c9")
for alias,boxes in atlasses.items():
    name=Path(alias).name
    number=next((i for i in range(1,6) if f"_cloth{i}_" in name), None)
    if "dianchi" in name:
        number=6
    elif name=="handfemale.dds":
        number=11
    elif name=="faceneck.dds":
        number=10
    elif name=="nanabody_d.dds":
        number=7
    elif "_hair_" in name:
        number=8
    elif name=="m200 eyes alpha.dds":
        number=9
    assert number,alias
    source=next(mods/mod/alias for mod in ("M200 Outfit","M200 Model Test") if (mods/mod/alias).is_file())
    data=bytearray(source.read_bytes())
    with Image.open(source) as old:
        width, height=old.size
        preserved=old.convert("RGBA")
    if data[84:88]!=b"DXT5":
        f=BytesIO()
        preserved.save(f,format="DDS",pixel_format="DXT5")
        data=bytearray(f.getvalue())
    if width<256 or height<256:
        print("Unmarked small material",alias,width,height)
        continue
    source_boxes=np.asarray(boxes)
    def in_gutter(x,y):
        low_x,high_x,low_y,high_y=source_boxes.T
        for dx in (-1,0,1):
            for dy in (-1,0,1):
                if np.any((low_x < dx+(x*4+7)/width) & (high_x > dx+(x*4-3)/width) &
                          (low_y < dy+(y*4+7)/height) & (high_y > dy+(y*4-3)/height)):
                    return False
        return True
    coords=((x,y) for y in (*range(8),*range(height//4-8,height//4))
                  for x in (*range(16),*range(width//4-16,width//4)))
    block=next(((x,y) for x,y in coords if in_gutter(x,y)),None)
    if not block:
        print("No covered-proof gutter; keeping native material:",alias)
        continue
    at=128+(block[1]*(width//4)+block[0])*16
    data[at:at+16]=tag+bytes([number])
    out=staged/alias
    out.parent.mkdir(parents=True,exist_ok=True)
    out.write_bytes(data)
    with Image.open(out) as sampled:
        assert sampled.size==(width,height)
        sampled.load()
    print(number,alias,block)
    if name=="handfemale.dds":
        first=out.with_stem(out.stem+"_1st")
        data[at+15]=12
        first.write_bytes(data)
for i in range(1,11):
    if i<=6:
        part=f"cloth{i}_" if i<6 else "cloth3dianchi_"
        filename,=sorted(p for p in download.glob("*.png") if part in p.name.lower() and "rmo" in p.name.lower())
        with Image.open(filename) as f:
            image=f.convert("RGBA")
        image.putalpha(150)
    else:
        image=Image.new("RGBA",(4,4),{7:(225,0,255,78),8:(142,0,255,130),9:(180,0,255,80),10:(235,0,255,94)}[i])
    dest=staged/f"textures/M200/Cel/RMO{i}.dds"
    image.save(dest)
    with Image.open(dest) as readback:
        assert readback.convert("RGBA").tobytes()==image.tobytes()
