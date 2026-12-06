# Pack the preconverted shader seed for the Android build (tools\make_shader_seed.ps1).
#   pwsh -File tools\make_shader_seed.ps1
#   pwsh -File tools\make_shader_seed.ps1 -Cache out\build\win-amd64-release\cache\native_shaders.bin
#
# The seed is the PC Vulkan build's own cache file (cache\native_shaders.bin): the game converts
# its shaders once at boot on the PC and appends them there, in exactly the format the phone's
# runtime reads (magic W2KS, converter tag, then (hash, spec_mask, size, smol-v) records) — so
# packing is a validated copy, not a new format, and the tag is what invalidates a stale seed
# (the phone ignores a seed whose tag does not match its own converter and logs why).
#
# This script does NOT run the game: it takes the cache file the PC build already made, checks
# it is whole (magic, then a full walk of every record — a file cut short by a crash fails
# here, not on the phone), and copies it to out\shader_seed.bin, where tools\android\
# build_apk.ps1 packs it into the APK's assets. The two pipeline seeds ride along from the
# same PC run (userdata\cache\pipelines.bin + declarations.bin, the sources tools\package.ps1
# uses); a missing one only warns, like package.ps1 does — they cut first-start stutter, they
# never fix a black picture.
#
# How to make the cache file, when it is missing or stale (a stale seed is a seed whose tag no
# longer matches: the translator, the DXC options or the shader prelude changed):
#   1. Delete out\build\win-amd64-release\cache\native_shaders.bin (shaders already converted
#      never reach the cache again, and the seed would miss them).
#   2. Boot wwe2k17_native.exe once (tools\build.ps1 builds it): the game creates all its
#      shaders at boot (611 with Title Update 1.04) and converts them. tools\dump_shaders.ps1
#      does the same run and also makes the D3D caches — run that instead if the D3D builds
#      are wanted too.
#   3. Run this script again.
# Everything written here is game-derived and stays out of Git (out\ is gitignored): a new TU
# or a changed translator means a new seed, made the same way.
param([string]$Cache = '')
$ErrorActionPreference = 'Stop'
$Root = Split-Path $PSScriptRoot
if (-not $Cache) { $Cache = "$Root\out\build\win-amd64-release\cache\native_shaders.bin" }
if (-not (Test-Path $Cache)) {
    throw "make_shader_seed.ps1: no cache file at $Cache. Boot the PC Vulkan build once from an empty cache first (delete cache\native_shaders.bin, run wwe2k17_native.exe to boot — tools\dump_shaders.ps1 does that run), then run this script again."
}
$bytes = [System.IO.File]::ReadAllBytes($Cache)
if ($bytes.Length -lt 8 -or $bytes[0] -ne 0x57 -or $bytes[1] -ne 0x32 -or $bytes[2] -ne 0x4B -or $bytes[3] -ne 0x53) {
    throw "make_shader_seed.ps1: $Cache is not a shader cache (want magic W2KS): delete it and boot the PC Vulkan build once."
}
$tag = [System.BitConverter]::ToUInt32($bytes, 4)
$off = 8; $count = 0; $payload = 0
while ($off -lt $bytes.Length) {
    if ($off + 16 -gt $bytes.Length) { throw "make_shader_seed.ps1: $Cache is cut short at record $count (offset $off of $($bytes.Length)): delete it and boot the PC Vulkan build once." }
    $size = [System.BitConverter]::ToUInt32($bytes, $off + 12)
    if ($size -eq 0 -or $size -gt (16MB)) { throw "make_shader_seed.ps1: record $count in $Cache has an impossible size ($size): the file is damaged, delete it and boot the PC Vulkan build once." }
    if ($off + 16 + $size -gt $bytes.Length) { throw "make_shader_seed.ps1: record $count in $Cache is cut short ($size bytes wanted, $($bytes.Length - $off - 16) left): delete it and boot the PC Vulkan build once." }
    $off += 16 + $size; $payload += $size; $count++
}
if ($count -eq 0) { throw "make_shader_seed.ps1: $Cache holds no shaders: delete it and boot the PC Vulkan build once." }
$seed = "$Root\out\shader_seed.bin"
[void](New-Item -ItemType Directory -Force (Split-Path $seed))
Copy-Item $Cache $seed -Force
"shader seed: {0:N0} shaders, {1:N1} MB payload, tag 0x{2:X8}  -> {3}" -f $count, ($payload / 1MB), $tag, $seed
foreach ($pair in @( @('userdata\cache\pipelines.bin', 'pipelines_seed.w12p'),
                    @('userdata\cache\declarations.bin', 'declarations_seed.w12d') )) {
    $src = Join-Path $Root $pair[0]; $dst = Join-Path $Root "out\$($pair[1])"
    if (Test-Path $src) { Copy-Item $src $dst -Force; "{0}: {1:N0} bytes  -> {2}" -f $pair[1], (Get-Item $src).Length, $dst }
    else { Write-Warning "No $($pair[0]): the package ships without $($pair[1]), so the first start prepares nothing." }
}
"Seed ready. Run tools\android\build_apk.ps1 to pack it into the APK." -ForegroundColor Green
