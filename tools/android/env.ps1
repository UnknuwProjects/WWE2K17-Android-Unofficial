<#
.SYNOPSIS
    Android build environment for wwe2k17 (DRAFT).

.DESCRIPTION
    Dot-sourced by every tools\android\*.ps1 script. Sets:
      $AndroidSdk  the Android SDK (ANDROID_SDK_ROOT, else Android Studio's default place)
      $Ndk         the newest NDK under $AndroidSdk\ndk
      $NdkToolchainFile  $Ndk\build\cmake\android.toolchain.cmake
      $CMake       cmake (PATH, else the usual install places)
      $Ninja       ninja (PATH, else the usual install places)
      $Jdk         JDK used by d8 / apksigner (also sets JAVA_HOME for this shell)
      $BuildTools  the newest build-tools (aapt2, d8, zipalign, apksigner)
      $AndroidJar  platforms\android-36\android.jar
      $Adb         platform-tools\adb.exe
      $Llvm        the NDK's clang / llvm-* folder (for llvm-strip)
      $AndroidDirs.Launcher  out\android\launcher-arm64 (liblauncher.so)
      $Pkg         the app's package name
      $PhoneFiles  the WWE 2K17 folder on the phone (0/WWE2K17)
      $AndroidOut  out\android, with the folders below
    Throws a clear message for anything missing, unless -AllowMissing is
    passed (a doctor script would use that to report). Only affects the
    current shell.

    Environment for this port:
    package com.unknuw.wwe2k17.unofficial, storage 0/WWE2K17, ReXGlue
    v0.10.1, NDK + build-tools versions from the repo's draft workflow
    (.github/workflows/android.yml).

.EXAMPLE
    . "$PSScriptRoot\env.ps1"
    . "$PSScriptRoot\env.ps1" -AllowMissing
#>
param([switch]$AllowMissing)

$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$AndroidSdk  = if ($env:ANDROID_SDK_ROOT) { $env:ANDROID_SDK_ROOT } else { "$env:LOCALAPPDATA\Android\Sdk" }
$Pkg         = "com.unknuw.wwe2k17.unofficial"
$GameProc    = "${Pkg}:game"   # the game runs in its own process (GameActivity, android:process=":game")
$PhoneFiles  = "/sdcard/WWE2K17"
$ApiLevel    = 36
$MinApi      = 28

$AndroidOut = Join-Path $ProjectRoot "out\android"
$AndroidDirs = [ordered]@{
    SdkBuild   = "$AndroidOut\sdk-build-arm64"
    SdkInstall = "$AndroidOut\sdk-install-arm64"
    Game       = "$AndroidOut\game-arm64"
    Launcher   = "$AndroidOut\launcher-arm64"
    Apk        = "$AndroidOut\apk"
    Symbols    = "$AndroidOut\symbols"
    Runs       = "$AndroidOut\runs"
}

$AndroidMissing = [System.Collections.Generic.List[string]]::new()
function Get-NewestChild([string]$Dir) {
    if (-not (Test-Path $Dir)) { return $null }
    # Version folders (29.0.14206865, 36.0.0): sort numerically, not as text.
    Get-ChildItem $Dir -Directory | Where-Object { $_.Name -match '^\d+(\.\d+)*$' } |
        Sort-Object { [version]($_.Name + ('.0' * [Math]::Max(0, 2 - ($_.Name.Split('.').Count - 1)))) } |
        Select-Object -Last 1 -ExpandProperty FullName
}

# -- JDK: d8 / apksigner need 17+; PATH may hold an old Java 8 first ---------------------------------------------
$Jdk = $null
foreach ($c in @($env:JAVA_HOME, "C:\Program Files\Java\jdk-17*", "C:\Program Files\Microsoft\jdk-17*") | Where-Object { $_ }) {
    $hit = Get-Item $c -ErrorAction SilentlyContinue | Where-Object { Test-Path "$($_.FullName)\bin\javac.exe" } | Select-Object -First 1
    if ($hit) { $Jdk = $hit.FullName; break }
}
if ($Jdk) { $env:JAVA_HOME = $Jdk } else { $AndroidMissing.Add("JDK 17+ (JAVA_HOME, or C:\Program Files\Java\jdk-17*)") }

# -- Android SDK pieces -------------------------------------------------------------------------------------------
$Ndk = if ($env:WWE2K17_NDK_VERSION -and (Test-Path "$AndroidSdk\ndk\$env:WWE2K17_NDK_VERSION")) { "$AndroidSdk\ndk\$env:WWE2K17_NDK_VERSION" } else { Get-NewestChild "$AndroidSdk\ndk" }  # the workflow pins the NDK (WWE2K17_NDK_VERSION); newest only when it is not set
if ($Ndk) { $env:ANDROID_NDK_HOME = $Ndk } else { $AndroidMissing.Add("Android NDK (sdkmanager --install `"nDK;<version>`")") }
$Llvm = if ($Ndk) { "$Ndk\toolchains\llvm\prebuilt\windows-x86_64\bin" } else { $null }
if (-not $Llvm -or -not (Test-Path "$Llvm\llvm-strip.exe")) { $AndroidMissing.Add("NDK LLVM tools (llvm-strip.exe under $Ndk\toolchains\llvm\prebuilt\windows-x86_64\bin)") }
$NdkToolchainFile = if ($Ndk) { "$Ndk\build\cmake\android.toolchain.cmake" } else { $null }
$BuildTools = if ($env:WWE2K17_BUILD_TOOLS_VERSION -and (Test-Path "$AndroidSdk\build-tools\$env:WWE2K17_BUILD_TOOLS_VERSION")) { "$AndroidSdk\build-tools\$env:WWE2K17_BUILD_TOOLS_VERSION" } else { Get-NewestChild "$AndroidSdk\build-tools" }  # pinned by the workflow (WWE2K17_BUILD_TOOLS_VERSION); newest only when it is not set
if (-not $BuildTools) { $AndroidMissing.Add("Android build-tools (sdkmanager --install `"build-tools;36.0.0`")") }
$AndroidJar = "$AndroidSdk\platforms\android-$ApiLevel\android.jar"
if (-not (Test-Path $AndroidJar)) { $AndroidMissing.Add("Android platform android-$ApiLevel (sdkmanager --install `"platforms;android-$ApiLevel`")") }
$Adb = "$AndroidSdk\platform-tools\adb.exe"
if (-not (Test-Path $Adb)) { $AndroidMissing.Add("Android platform-tools (sdkmanager --install `"platform-tools`")") }

# -- CMake + Ninja (the PC build's tools, same ones) --------------------------------------------------------------
$CMake = (Get-Command cmake -ErrorAction SilentlyContinue)?.Source
if (-not $CMake) {
    $CMake = @("C:\Program Files\CMake\bin\cmake.exe", "${env:ProgramFiles(x86)}\CMake\bin\cmake.exe") |
        Where-Object { Test-Path $_ } | Select-Object -First 1
}
if (-not $CMake) { $AndroidMissing.Add("CMake 3.25+ (PATH, or C:\Program Files\CMake)") }
$Ninja = (Get-Command ninja -ErrorAction SilentlyContinue)?.Source
if (-not $Ninja) {
    $Ninja = @("C:\Program Files\CMake\bin\ninja.exe", "${env:ProgramFiles(x86)}\CMake\bin\ninja.exe",
               "$env:LOCALAPPDATA\Microsoft\WinGet\Packages\Ninja-build.Ninja*\ninja.exe") |
        Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
}
if (-not $Ninja) { $AndroidMissing.Add("Ninja (PATH, or beside CMake)") }

if ($AndroidMissing.Count -and -not $AllowMissing) {
    "tools\android\env.ps1: missing Android pieces:"
    $AndroidMissing | ForEach-Object { "  - $_" }
    throw "Android environment is incomplete (see above)"
}

foreach ($d in $AndroidDirs.Values) { [void][System.IO.Directory]::CreateDirectory($d) }
