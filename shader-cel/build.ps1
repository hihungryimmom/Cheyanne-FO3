param(
    [Parameter(Mandatory)][string]$MinHook,
    [string]$Zig = 'zig',
    [string]$Python = 'python'
)

$ErrorActionPreference = 'Stop'
$MinHook = (Resolve-Path -LiteralPath $MinHook).Path
Push-Location $PSScriptRoot
try {
    New-Item -ItemType Directory -Path 'mo2/FOSE/Plugins' -Force | Out-Null
    $sources = @('src/Plugin.c', "$MinHook/src/buffer.c", "$MinHook/src/hook.c",
                 "$MinHook/src/trampoline.c", "$MinHook/src/hde/hde32.c")
    & $Zig cc -target x86-windows-gnu -shared -O2 "-I$MinHook/include" @sources -o mo2/FOSE/Plugins/M200ShaderPrototype.dll
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    & $Python compile_cel.py
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    Copy-Item -LiteralPath "$MinHook/LICENSE.txt" -Destination 'mo2/Third-party notices.txt'
} finally {
    Pop-Location
}
