import os
from io import BytesIO
from pathlib import Path
import json
import math
import argparse

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

root = Path(__file__).resolve().parent
mods = Path(os.environ["FO3_MO2_MODS"])
active = mods / "M200 Shader Prototype/textures/M200/cbbe"
underlying = mods / "M200 Outfit/textures/M200/cbbe"
mesh = json.loads((root / "build/body-uv.json").read_text())
size = 4096


def paint_uv_mask():
    mask = Image.new("L", (size, size))
    covered = Image.new("L", (size, size))
    paint, protect = ImageDraw.Draw(mask), ImageDraw.Draw(covered)
    for triangle in mesh["tris"]:
        z = [mesh["z"][i] for i in triangle]
        strength = max(0.0, min(1.0, (72 - sum(z)/3) / 11))
        points = [mesh["uvs"][i] for i in triangle]
        low_u, high_u = min(p[0] for p in points), max(p[0] for p in points)
        low_v, high_v = min(p[1] for p in points), max(p[1] for p in points)
        for u in range(math.floor(low_u), math.floor(high_u) + 1):
            for v in range(math.floor(low_v), math.floor(high_v) + 1):
                coords = [((x-u)*size,(y-v)*size) for x,y in points]
                if strength:
                    paint.polygon(coords,fill=round(strength*255))
                elif min(z)>=72:
                    protect.polygon(coords,fill=255)
    native = np.asarray(mask)
    safe = np.asarray(covered)
    assert not np.any((native>230)&(safe>0)), "Lower-body UV overlaps upper-body UV"
    dilated = np.asarray(mask.filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.GaussianBlur(2)))
    result = np.where(safe>0,0,dilated).astype(np.uint8)
    return Image.fromarray(result)


def edit_texture(source, is_normal, mask, work, previous=None):
    base = source.read_bytes()
    assert base[84:88] == b"DXT5"
    data = bytearray(base)
    with Image.open(source) as texture:
        width,height = texture.size
        assert width%4==height%4==0 and len(base)==128+width*height
        region = np.asarray(mask.resize((width,height),Image.Resampling.BILINEAR))
        prior = np.asarray(previous.resize((width, height), Image.Resampling.BILINEAR)) if previous else None
        total=0
        original_sum=np.zeros(4)
        changed_sum=np.zeros(4)
        core_count=0
        for y in range(0,height,128):
            bottom = min(y+128,height)
            local = region[y:bottom]
            if not np.any(local):
                continue
            old = np.asarray(texture.crop((0,y,width,bottom)).convert("RGBA"))
            amount = local.astype(np.float32) / 255
            if prior is not None:
                before = prior[y:bottom].astype(np.float32) / 255
                amount = np.maximum(0, amount - before)
            values=old.astype(np.float32)
            if is_normal:
                if prior is not None:
                    amount /= np.maximum(1 / 255, 1 - before)
                xy = old[:,:,:2].astype(np.float32)*(2/255.)-1
                z = np.sqrt(np.maximum(0.,1-(xy*xy).sum(axis=2)))*127.5+127.5
                values[:,:,2] += (z-values[:,:,2])*amount
                values[:,:,3] += (25-values[:,:,3])*amount
            else:
                attenuation = np.array([.13, .16, .18], dtype=np.float32)
                adjustment = amount[:, :, None] * attenuation
                if prior is not None:
                    adjustment /= 1 - before[:, :, None] * attenuation
                values[:, :, :3] *= 1 - adjustment
            changed = np.round(values).astype(np.uint8)
            sample = (local >= 248) & (amount > .25)
            original_sum += old[sample].sum(axis=0)
            changed_sum += changed[sample].sum(axis=0)
            core_count += int(sample.sum())
            out = BytesIO()
            Image.fromarray(changed).save(out,format="DDS",pixel_format="DXT5")
            selected = (amount > 0).reshape((bottom-y)//4,4,width//4,4).any(axis=(1,3)).ravel()
            start=128+y*width
            block=np.frombuffer(data,dtype=np.uint8,count=(bottom-y)*width,offset=start).reshape(-1,16)
            compressed=np.frombuffer(out.getbuffer(),dtype=np.uint8,offset=128).reshape(-1,16)
            block[selected]=compressed[selected]
            total += int(selected.sum())
    assert core_count>0 and total>0
    dest=work/source.name
    dest.write_bytes(data)
    with Image.open(dest) as check:
        assert check.size==(width,height)
        check.load()
    # Preserve the identifying block used by the existing optional cel shader.
    assert data[128:144] == base[128:144]
    print(source.name,"BC3 blocks changed:",total,
          "target RGBA before:",np.round(original_sum/core_count,1),
          "after:",np.round(changed_sum/core_count,1),flush=True)

def hips_mask(previous):
    new = Image.new("L", (size, size))
    protected = Image.new("L", (size, size))
    paint = ImageDraw.Draw(new)
    protect = ImageDraw.Draw(protected)
    for triangle in mesh["tris"]:
        heights = [mesh["z"][index] for index in triangle]
        height = sum(heights) / 3
        if height < 59:
            continue
        strength = min(1, max(0, (height - 59) / 3), max(0, (93 - height) / 5))
        points = [mesh["uvs"][index] for index in triangle]
        for u in range(math.floor(min(x for x, _ in points)), math.floor(max(x for x, _ in points)) + 1):
            for v in range(math.floor(min(y for _, y in points)), math.floor(max(y for _, y in points)) + 1):
                pixels = [((x-u)*size, (y-v)*size) for x, y in points]
                if min(heights) >= 93:
                    protect.polygon(pixels, fill=255)
                elif strength > 0:
                    paint.polygon(pixels, fill=round(strength * 255))
    margin = new.filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.GaussianBlur(2))
    proposed = np.where(np.asarray(protected) > 0, 0, np.asarray(margin)).astype(np.uint8)
    return Image.fromarray(np.maximum(np.asarray(previous), proposed))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--hips", action="store_true")
    arguments = parser.parse_args()
    old_mask = paint_uv_mask()
    if arguments.hips:
        output = root / "hips-material"
        output.mkdir(exist_ok=True)
        mask = hips_mask(old_mask)
        for name, is_normal in (("nanabody_d.dds", False), ("nanabody_n.dds", True)):
            edit_texture(active / name, is_normal, mask, output, previous=old_mask)
    else:
        output = root / "leg-material"
        output.mkdir(exist_ok=True)
        edit_texture(active / "nanabody_d.dds", False, old_mask, output)
        edit_texture(underlying / "nanabody_n.dds", True, old_mask, output)
