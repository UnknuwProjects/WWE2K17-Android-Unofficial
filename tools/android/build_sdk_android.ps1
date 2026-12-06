# Build + install the ReXGlue SDK for Android arm64 (thirdparty\rexglue-sdk-src, branch android) into
# out\android\sdk-install-arm64. Log: logs\android\sdk_<Run>.log.
#   pwsh -File tools\android\build_sdk_android.ps1 -Run a01               incremental build + install
#   pwsh -File tools\android\build_sdk_android.ps1 -Run a01 -Reconfigure  re-run CMake first (first build, CMake edits)
#   -KeepGoing: ninja -k 0 (build every file it can; lists all failures in one pass while porting)
#   -AllowBranch BRANCH: build the SDK from another branch (a local SDK branch, for example)
# The PC SDK build (tools\build_sdk.ps1, out/build/win-amd64) is untouched; the install is never registered in the
# CMake user package registry, so the PC game build can never find it.
# The stamp out\android\sdk-install-arm64\sdk_commit.txt records which SDK commit the install was built from;
# build_apk.ps1 -Release refuses an install whose commit is not the PC pin's (tools\sdk_pins.json, last entry),
# so the APK and the PC exe never carry different SDK code. Written only after a successful install.
#
# SDK build for Android: ReXGlue v0.10.1, no run
# lock / compile queue / folder locks (none of those helpers exist yet: tools\runlock.ps1, tools\harness,
# tools\admit do not exist in this repo). Two SDK builds at once will fight over the same install folder, so
# do not run this twice at the same time.
param([string]$Run = '', [switch]$Reconfigure, [int]$Jobs = 0, [switch]$KeepGoing, [string]$AllowBranch = '')
. "$PSScriptRoot\env.ps1"
$ErrorActionPreference = 'Stop'
if (-not $Run.Trim()) { "build_sdk_android.ps1: -Run NAME is required (pwsh -File tools\android\build_sdk_android.ps1 -Run NAME)"; exit 2 }

$sdk   = "$ProjectRoot\thirdparty\rexglue-sdk-src"
$build = $AndroidDirs.SdkBuild
$inst  = $AndroidDirs.SdkInstall
if (-not (Test-Path "$sdk\CMakeLists.txt")) {
    "build_sdk_android.ps1: the SDK source is missing ($sdk): thirdparty\ is gitignored, clone it first (git clone --depth 1 --branch android <rexglue-sdk-src> $sdk)"; exit 2
}
[void][System.IO.Directory]::CreateDirectory("$ProjectRoot\logs\android")
$log = "$ProjectRoot\logs\android\sdk_$Run.log"

$branch = (git -C $sdk branch --show-current).Trim()
if ($branch -ne 'android' -and $branch -ne $AllowBranch) { "build_sdk_android.ps1: the SDK is on '$branch', not 'android' (pass -AllowBranch $branch to build it anyway)"; exit 2 }
if ($Jobs -lt 1) { $Jobs = [System.Environment]::ProcessorCount }

$t0 = Get-Date
"== SDK android build $Run, $(Get-Date -Format 'yyyy-MM-dd HH:mm'), SDK $(git -C $sdk log --oneline -1)" | Out-File $log
if ($Reconfigure -or -not (Test-Path "$build\CMakeCache.txt")) {
    $flags = "-march=armv8.2-a"
    & $CMake -S $sdk -B $build -G Ninja "-DCMAKE_MAKE_PROGRAM=$Ninja" `
        "-DCMAKE_TOOLCHAIN_FILE=$NdkToolchainFile" -DANDROID_ABI=arm64-v8a "-DANDROID_PLATFORM=android-$MinApi" `
        -DANDROID_STL=c++_shared -DCMAKE_BUILD_TYPE=Release "-DCMAKE_INSTALL_PREFIX=$inst" `
        "-DCMAKE_C_FLAGS=$flags" "-DCMAKE_CXX_FLAGS=$flags" `
        -DREXGLUE_ENABLE_TRACY=OFF -DREXGLUE_ENABLE_FIDELITYFX=OFF -DREXGLUE_BUILD_TESTS=OFF `
        -DCMAKE_EXPORT_NO_PACKAGE_REGISTRY=ON -DCMAKE_FIND_USE_PACKAGE_REGISTRY=OFF *>&1 | Out-File $log -Append
    $code = $LASTEXITCODE
    if ($code -ne 0) {
        "configure failed (exit $code), log: $log"
        Get-Content $log | Select-String 'CMake Error|error' -Context 0, 3 | Select-Object -First 15 | ForEach-Object { $_.ToString() }
        exit $code
    }
}
$ninjaArgs = if ($KeepGoing) { @('--', '-k', '0') } else { @() }
& $CMake --build $build --target install -j $Jobs @ninjaArgs *>&1 | Out-File $log -Append
$code = $LASTEXITCODE
"sdk android build exit: $code  elapsed: $([int]((Get-Date) - $t0).TotalSeconds)s  log: $log"
Get-Content $log | Select-String ': error|FAILED|error:|undefined symbol' | Select-Object -First $(if ($KeepGoing) { 80 } else { 30 }) |
    ForEach-Object { $_.Line.Substring(0, [Math]::Min(300, $_.Line.Length)) }
if ($code -ne 0) { exit $code }

foreach ($so in 'librexruntime.so', 'librexgpu-xenos.so') {
    $f = Get-ChildItem $inst -Recurse -Filter $so -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($f) { "{0}: {1:N1} MB  {2}" -f $so, ($f.Length / 1MB), $f.FullName } else { "${so}: not in the install folder"; $code = 1 }
}
if ($code -ne 0) { "sdk android build: the install is missing a library above; nothing was stamped"; exit $code }
$sdkCommit = (git -C $sdk rev-parse HEAD).Trim()
$sdkDirty = @(git -C $sdk status --porcelain --untracked-files=no --ignore-submodules=all).Count
@("commit=$sdkCommit", "branch=$branch", "dirty_tracked_files=$sdkDirty", "built=$(Get-Date -Format 'yyyy-MM-dd HH:mm')", "run=$Run") | Set-Content "$inst\sdk_commit.txt"
"stamp: $inst\sdk_commit.txt  commit=$sdkCommit dirty=$sdkDirty"
