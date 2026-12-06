# Build the phone launcher (src\launcher_mobile): -Target android -> out\android\launcher-arm64\liblauncher.so
# (build_apk.ps1 packs it), -Target pc -> out\launcher_mobile\pc\wwe2k17_launcher_mobile.exe (the test build in a
# phone-shaped window, to look at the pages without a phone). SDL3 is compiled into it from the SDK source tree
# (the first build takes a minute or two). Log: logs\android\launcher_<Target>.log.
#   pwsh -File tools\android\build_launcher.ps1 -Target pc
#   pwsh -File tools\android\build_launcher.ps1 -Target android [-Reconfigure]
#   -Jobs N: default = this machine's logical processors.
#
# Launcher build for Android: no run lock / compile queue /
# folder locks (none of those helpers exist yet), no viewer (no libviewer target until the viewer exists), no
# stream variants. Two launcher builds at once will fight over the same build folder, so do not run this twice
# at the same time.
param([ValidateSet('pc', 'android')][string]$Target = 'pc', [switch]$Reconfigure, [int]$Jobs = 0)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$src = "$root\src\launcher_mobile"
if (-not (Test-Path "$src\mobile_main.cpp")) {
    "build_launcher.ps1: src\launcher_mobile\mobile_main.cpp is missing (the launcher skeleton is not in the repo yet)"; exit 2
}
if (-not (Test-Path "$root\thirdparty\rexglue-sdk-src\thirdparty\sdl3\CMakeLists.txt")) {
    "build_launcher.ps1: the SDK source is missing (thirdparty\rexglue-sdk-src\thirdparty\sdl3): thirdparty\ is gitignored, clone the SDK source first"; exit 2
}

if ($Target -eq 'android') {
    . "$PSScriptRoot\env.ps1"
    $build = $AndroidDirs.Launcher
    $cfg = @("-DCMAKE_TOOLCHAIN_FILE=$NdkToolchainFile", '-DANDROID_ABI=arm64-v8a', "-DANDROID_PLATFORM=android-$MinApi",
             '-DANDROID_STL=c++_shared', "-DCMAKE_MAKE_PROGRAM=$Ninja")
    $cmake = $CMake
} else {
    . "$root\tools\env.ps1" | Out-Null
    $build = "$root\out\launcher_mobile\pc"
    $cfg = @('-DCMAKE_C_COMPILER=clang-cl', '-DCMAKE_CXX_COMPILER=clang-cl')
    $cmake = 'cmake'
}
$ErrorActionPreference = 'Continue'
[void][System.IO.Directory]::CreateDirectory("$root\logs\android")
$log = "$root\logs\android\launcher_$Target.log"
if ($Jobs -lt 1) { $Jobs = [System.Environment]::ProcessorCount }

$t0 = Get-Date
"== launcher build $Target, $(Get-Date -Format 'yyyy-MM-dd HH:mm'), $(git -C $root log --oneline -1)" | Out-File $log
if ($Reconfigure -or -not (Test-Path "$build\CMakeCache.txt")) {
    & $cmake -S $src -B $build -G Ninja -DCMAKE_BUILD_TYPE=Release @cfg *>&1 | Out-File $log -Append
    if ($LASTEXITCODE -ne 0) {
        "configure failed (exit $LASTEXITCODE), log: $log"
        Get-Content $log | Select-String 'CMake Error|error' -Context 0, 3 | Select-Object -First 15 | ForEach-Object { $_.ToString() }
        exit 1
    }
}
& $cmake --build $build -j $Jobs *>&1 | Out-File $log -Append
$code = $LASTEXITCODE
"launcher build ($Target) exit: $code  elapsed: $([int]((Get-Date) - $t0).TotalSeconds)s  log: $log"
Get-Content $log | Select-String ': error|FAILED|error:|undefined symbol' | Select-Object -First 40 |
    ForEach-Object { $_.Line.Substring(0, [Math]::Min(400, $_.Line.Length)) }
if ($code -ne 0) { exit $code }
$outs = if ($Target -eq 'android') { @("$build\liblauncher.so") } else { @("$build\wwe2k17_launcher_mobile.exe") }
foreach ($out in $outs) {
    if (-not (Test-Path $out)) { "missing $out"; exit 1 }
    "{0}: {1:N1} MB" -f $out, ((Get-Item $out).Length / 1MB)
}
