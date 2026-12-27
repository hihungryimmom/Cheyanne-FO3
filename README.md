# Cheyanne FO3

Cheyanne race and uniform for Fallout 3, with separate upper and lower uniform pieces and cel shading that follows the game's lighting.

Install the ZIP from [Releases](../../releases) as a single Mod Organizer 2 mod and enable `Cheyanne.esp`. Cel shading requires FOSE.

The merged ESP has a new filename and new outfit FormIDs. Use a new save or a save from before installing the earlier package.

## Build the shader plugin

On Windows, use Python 3, Zig, and the MinHook 1.3.4 source tree.

```powershell
.\shader-cel\build.ps1 -MinHook C:\src\minhook-1.3.4
```

The plugin and shader bytecode are written to `shader-cel/mo2/FOSE/Plugins`.

The asset scripts use PyNifly, Blender, Pillow, NumPy, and local game and mod assets. Set `FO3_MO2_MODS`, `FO3_MASTER`, and `CHEYANNE_NORMALMAPS` to your local paths. The mesh scripts expect PyNifly under `tools` and the extracted FO3 skeleton under `reference`.
