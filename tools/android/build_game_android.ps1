# Build the game library for Android arm64 (out\android\game-arm64\libmain.so) against the Android SDK install.
# Log: logs\android\game_<Run>.log.
#   pwsh -File tools\android\build_game_android.ps1 -Run g01               incremental build
#   pwsh -File tools\android\build_game_android.ps1 -Run g01 -Reconfigure  re-run CMake first
#   -KeepGoing: ninja -k 0 (every failure in one pass while porting)
#   -Target wwe2k17_recomp: only the generated code (the long part; needs none of our headers)
#   -Release: accepted for build_all.ps1's sake. 2K17 has no WWE2K17_RELEASE CMake option yet, so the game
#             library is always a Release build; -Release changes nothing here.
# The generated code comes from the PC build: refused while generated\default\codegen.build.stamp is older than the
# manifest, any config\*.toml or the PC rexglue.exe (run the PC build first, which re-runs codegen). The first build
# compiles all the generated files (tens of minutes). The unstripped libmain.so is copied to out\android\symbols
# (ndk-stack); a -Release build keeps its symbols apart in out\android\symbols-release.
#
# Game build for Android: target wwe2k17 (libmain.so),
# -DWWE2K17_PC_REXGLUE, one game library (no stream / stream-free variants), no run lock / compile queue /
# folder locks / sccache (none of those helpers exist yet). Two game builds at once will fight over the same
# build folder, so do not run this twice at the same time.
param([string]$Run = '', [switch]$Reconfigure, [int]$Jobs = 0, [switch]$KeepGoing,
      [string]$Target = 'wwe2k17', [string]$BuildDir = '', [switch]$Release)
. "$PSScriptRoot\env.ps1"
$ErrorActionPreference = 'Stop'
if (-not $Run.Trim()) { "build_game_android.ps1: -Run NAME is required (pwsh -File tools\android\build_game_android.ps1 -Run NAME)"; exit 2 }

$build = if ($BuildDir) { $BuildDir } else { $AndroidDirs.Game }
[void][System.IO.Directory]::CreateDirectory("$ProjectRoot\logs\android")
$log = "$ProjectRoot\logs\android\game_$Run.log"

$stamp = Get-Item "$ProjectRoot\generated\default\codegen.build.stamp" -ErrorAction SilentlyContinue
if (-not $stamp) { "build_game_android.ps1: no generated code (run the PC build first: tools\build.ps1)"; exit 2 }
$inputs = @(Get-Item "$ProjectRoot\wwe2k17_manifest.toml") + @(Get-ChildItem "$ProjectRoot\config\*.toml")
# The codegen tool too: a changed instruction builder must regenerate before this build.
# The PC SDK install (tools\build-sdk.ps1) first, else the prebuilt release — the same two
# places tools\build.ps1 and the workflow's Codegen step look.
$inputs += @(Get-Item "$ProjectRoot\sdk\rexglue-install\bin\rexglue.exe", "$ProjectRoot\sdk\rexglue-sdk-0.10.1\win-amd64\bin\rexglue.exe" -ErrorAction SilentlyContinue)
# 5 s slack: a release build writes the manifest and the stamp in the same second.
$newer = @($inputs | Where-Object { $_.LastWriteTime -gt $stamp.LastWriteTime.AddSeconds(5) })
if ($newer) { "build_game_android.ps1: codegen is stale ($($newer.Name -join ', ') newer than the stamp): run the PC build first"; exit 2 }
if (-not (Test-Path "$($AndroidDirs.SdkInstall)\lib\cmake\rexglue\rexglueConfig.cmake")) {
    "build_game_android.ps1: no Android SDK install (run tools\android\build_sdk_android.ps1 first)"; exit 2
}
# libadrenotools (BSD-2-Clause) loads a bundled custom Vulkan driver on the phone; the game configure refuses
# without thirdparty/libadrenotools/CMakeLists.txt. It is not a submodule (thirdparty/ is gitignored).
if (-not (Test-Path "$ProjectRoot\thirdparty\libadrenotools\CMakeLists.txt")) {
    "build_game_android.ps1: thirdparty\libadrenotools is missing (git clone --depth 1 --recursive https://github.com/bylaws/libadrenotools thirdparty\libadrenotools)"
    exit 2
}
# The PC SDK's codegen tool (the same one tools\build.ps1 picks), so a codegen step here runs on the PC.
$pcRexglue = @("$ProjectRoot\sdk\rexglue-install\bin\rexglue.exe", "$ProjectRoot\sdk\rexglue-sdk-0.10.1\win-amd64\bin\rexglue.exe") |
    Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $pcRexglue) { "build_game_android.ps1: no PC rexglue.exe (sdk\rexglue-install\bin or sdk\rexglue-sdk-0.10.1\win-amd64\bin): run the PC build first"; exit 2 }
if ($Jobs -lt 1) { $Jobs = [System.Environment]::ProcessorCount }

$t0 = Get-Date
"== game android build $Run, $(Get-Date -Format 'yyyy-MM-dd HH:mm'), $(git -C $ProjectRoot log --oneline -1)" | Out-File $log
if ($Reconfigure -or -not (Test-Path "$build\CMakeCache.txt")) {
    $flags = "-march=armv8.2-a"
    & $CMake -S $ProjectRoot -B $build -G Ninja "-DCMAKE_MAKE_PROGRAM=$Ninja" `
        "-DCMAKE_TOOLCHAIN_FILE=$NdkToolchainFile" -DANDROID_ABI=arm64-v8a "-DANDROID_PLATFORM=android-$MinApi" `
        -DANDROID_STL=c++_shared -DCMAKE_BUILD_TYPE=Release "-DCMAKE_C_FLAGS=$flags" "-DCMAKE_CXX_FLAGS=$flags" `
        "-DCMAKE_PREFIX_PATH=$($AndroidDirs.SdkInstall)" "-DCMAKE_FIND_ROOT_PATH=$($AndroidDirs.SdkInstall)" `
        -DCMAKE_FIND_USE_PACKAGE_REGISTRY=OFF "-DWWE2K17_PC_REXGLUE=$pcRexglue" *>&1 | Out-File $log -Append
    $code = $LASTEXITCODE
    if ($code -ne 0) {
        "configure failed (exit $code), log: $log"
        Get-Content $log | Select-String 'CMake Error|error' -Context 0, 3 | Select-Object -First 15 | ForEach-Object { $_.ToString() }
        exit $code
    }
}
$ninjaArgs = if ($KeepGoing) { @('--', '-k', '0') } else { @() }
& $CMake --build $build --target $Target -j $Jobs @ninjaArgs *>&1 | Out-File $log -Append
$code = $LASTEXITCODE
"game android build exit: $code  elapsed: $([int]((Get-Date) - $t0).TotalSeconds)s  log: $log"
Get-Content $log | Select-String ': error|FAILED|error:|undefined symbol' | Select-Object -First $(if ($KeepGoing) { 80 } else { 30 }) |
    ForEach-Object { $_.Line.Substring(0, [Math]::Min(300, $_.Line.Length)) }
if ($code -ne 0) { exit $code }

$so = Get-ChildItem $build -Recurse -Filter 'libmain.so' | Sort-Object LastWriteTime | Select-Object -Last 1
if ($so) {
    if ($BuildDir) { "libmain.so: {0:N1} MB  {1} (trial folder: out\android\symbols left alone)" -f ($so.Length / 1MB), $so.FullName }
    else {
        # A release keeps its symbols apart (the next dev build overwrites libmain.so here; ndk-stack of a player crash needs the release one).
        $symDest = if ($Release) { "$($AndroidDirs.Symbols)-release" } else { $AndroidDirs.Symbols }
        New-Item -ItemType Directory -Force $symDest | Out-Null
        Copy-Item $so.FullName "$symDest\libmain.so" -Force
        "libmain.so: {0:N1} MB  {1} (copy in {2})" -f ($so.Length / 1MB), $so.FullName, $symDest
    }
} else { "libmain.so: not found under $build"; exit 1 }
