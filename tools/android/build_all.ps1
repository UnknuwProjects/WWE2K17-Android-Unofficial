# The whole Android chain in one go (DRAFT): SDK (incremental) -> game library -> launcher -> APK [-> install].
#   pwsh -NoProfile -File tools\android\build_all.ps1 -Run NAME [-Release] [-Install]
#   -Run left out: b<yyyyMMdd_HHmm>, the logs then carry the time.
#
# DRAFT status: this file is the orchestrator only. It gates on the inputs
# the chain needs (Title Update 1.04, generated code from the PC build,
# libadrenotools) and then calls one script per step; a step whose script
# does not exist yet fails here with a clear message instead of being
# skipped silently. The Android SDK install is deliberately NOT gated:
# build_sdk_android.ps1 builds it when it is missing. What is still missing
# is listed in work/2K17-BUILD-CHAIN.md. Nothing in this file runs a build
# on its own.
#
# Build-all for this port:
# ReXGlue v0.10.1, package com.unknuw.wwe2k17.unofficial, storage
# 0/WWE2K17. No stream / stream-free game variants, no compile queue,
# no sccache: 2K17 has one game library.
param([string]$Run = '', [switch]$Release, [switch]$Install, [switch]$KeepGoing)
. "$PSScriptRoot\env.ps1"
if (-not $Run.Trim()) { $Run = 'b' + (Get-Date -Format 'yyyyMMdd_HHmm'); "build_all.ps1: -Run $Run" }
$relArgs = @(); if ($Release) { $relArgs += '-Release' }; if ($KeepGoing) { $relArgs += '-KeepGoing' }

function Invoke-Step([string]$Script, [string[]]$StepArgs, [string]$Missing) {
    if (-not (Test-Path $Script)) {
        "build_all.ps1: $Script does not exist yet: $Missing (see work/2K17-BUILD-CHAIN.md)"
        exit 2
    }
    pwsh -NoProfile -File $Script @StepArgs
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

# -- Gates: every input the chain needs, checked before anything builds ------------------------------------------
# Title Update 1.04: codegen reads game_tu/default.xex with the update's default.xexp beside it
# (tools\setup.ps1 prepares game_tu\). Without it there is no generated code and nothing to build.
if (-not (Test-Path "$ProjectRoot\game_tu\default.xex") -or -not (Test-Path "$ProjectRoot\game_tu\default.xexp")) {
    "build_all.ps1: Title Update 1.04 is not here yet (game_tu\default.xex + default.xexp missing); codegen cannot run"
    exit 2
}
# Generated code comes from the PC build: refused while the stamp is older than the manifest or any config\*.toml.
$stamp = Get-Item "$ProjectRoot\generated\default\codegen.build.stamp" -ErrorAction SilentlyContinue
if (-not $stamp) { "build_all.ps1: no generated code (run the PC build first: tools\build.ps1)"; exit 2 }
$inputs = @(Get-Item "$ProjectRoot\wwe2k17_manifest.toml") + @(Get-ChildItem "$ProjectRoot\config\*.toml")
$newer = @($inputs | Where-Object { $_.LastWriteTime -gt $stamp.LastWriteTime.AddSeconds(5) })
if ($newer) { "build_all.ps1: codegen is stale ($($newer.Name -join ', ') newer than the stamp): run the PC build first"; exit 2 }
# No gate on the Android SDK install here: build_sdk_android.ps1 below
# builds it when it is missing, so requiring it first would fail every
# clean checkout before the SDK is ever built (there is no such gate
# here either). build_game_android.ps1 refuses
# clearly when the install is still missing after that step.
# libadrenotools (BSD-2-Clause) loads a bundled custom Vulkan driver on the phone; the Android game configure
# refuses without thirdparty/libadrenotools/CMakeLists.txt. It is not a submodule (thirdparty/ is gitignored).
if (-not (Test-Path "$ProjectRoot\thirdparty\libadrenotools\CMakeLists.txt")) {
    "build_all.ps1: thirdparty\libadrenotools is missing (git clone --depth 1 --recursive https://github.com/bylaws/libadrenotools thirdparty\libadrenotools)"
    exit 2
}

# The game's precompiled headers are thrown away when the SDK install changed headers (CMake does not track the
# installed SDK's headers: a stale PCH fails with "has been modified since the precompiled header was built").
$inc = "$($AndroidDirs.SdkInstall)\include"
$before = if (Test-Path $inc) { (Get-ChildItem $inc -Recurse -File | Measure-Object LastWriteTime -Maximum).Maximum } else { $null }

Invoke-Step "$PSScriptRoot\build_sdk_android.ps1" @('-Run', "$Run-sdk") `
    "builds + installs the ReXGlue SDK for Android arm64 into out\android\sdk-install-arm64"
$after = (Get-ChildItem $inc -Recurse -File | Measure-Object LastWriteTime -Maximum).Maximum
if ($before -ne $after) {
    Get-ChildItem "$($AndroidDirs.Game)\CMakeFiles" -Recurse -Filter 'cmake_pch.hxx.pch' -ErrorAction SilentlyContinue | Remove-Item
    "SDK headers changed: the game's precompiled headers will be rebuilt"
}

Invoke-Step "$PSScriptRoot\build_game_android.ps1" @('-Run', "$Run-game") @relArgs `
    "configures the game with the NDK toolchain (arm64-v8a, android-28, Vulkan 1.2, SDL3) and builds libmain.so"
Invoke-Step "$PSScriptRoot\build_launcher.ps1" @('-Target', 'android') `
    "builds the native launcher (liblauncher.so, src/launcher_mobile)"
$apkArgs = @()
if ($Install) { $apkArgs += '-Install' }
if ($Release) { $apkArgs += '-Release' }
Invoke-Step "$PSScriptRoot\build_apk.ps1" $apkArgs `
    "compiles the Java launcher, packs the APK (javac/d8/aapt2/apksigner, no Gradle) and signs it"
exit $LASTEXITCODE
