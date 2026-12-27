import os
from pathlib import Path
from shutil import copy2
from PIL import Image


root = Path(__file__).resolve().parent
source = Path(os.environ["CHEYANNE_NORMALMAPS"])
normals = source
source = source.parent
target = root / "independent/textures/M200/Independent"
target.mkdir(parents=True, exist_ok=True)

for directory in ("Textures", "normalmap", "spa"):
    # Keep the unused maps available for material-specific UV work.
    archive = root / "independent-source" / directory
    archive.mkdir(parents=True, exist_ok=True)
    for image in (source / directory).iterdir():
        if image.is_file():
            copy2(image, archive / image.name)

def convert(source_image, name):
    with Image.open(source_image) as image:
        image.convert("RGBA").save(target / f"{name}.dds")

for index, name in enumerate(("cloth1", "cloth2", "cloth3", "cloth4", "cloth5", "cloth3dianchi"), 1):
    normal, = (p for p in normals.iterdir() if p.name.lower().endswith(f"{name}_n.png"))
    surface, = (p for p in normals.iterdir() if f"{name}_rmo_" in p.name.lower())
    convert(normal, f"N{index}")
    convert(surface, f"RMO{index}")

for original, name in (
    ("skintoon4.bmp", "ClothRamp"),
    ("skin4.png", "ClothSphere"),
    ("SSShine1.png", "GearSphere"), ("SSShine2.png", "TrimSphere"),
    ("hair-a.bmp", "HairSphere"),
):
    convert(source / "spa" / original, name)
convert(normals / "c_CheyanneSSR01_slg_hair_spc.png", "HairDetail")

for name, color in (("FlatNormal", (128, 128, 255, 255)), ("White", (255, 255, 255, 255)),
                    ("Black", (0, 0, 0, 255)),
                    ("HairRmo", (135, 82, 255, 255))):
    Image.new("RGBA", (4, 4), color).save(target / f"{name}.dds")
print(f"Built {len(list(target.glob('*.dds')))} shader maps and kept the full source set for UV work")
