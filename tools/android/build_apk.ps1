# Package the Android APK: our Java + SDL's Java (javac -> d8), the manifest (aapt2), the
# native libraries (stripped of debug info), zipalign, apksigner (v1+v2+v3) with the release or debug key. No Gradle.
#   pwsh -File tools\android\build_apk.ps1              -> out\android\apk\wwe2k17-android-dev.apk
#   pwsh -File tools\android\build_apk.ps1 -Install     ... then adb install -r on the connected phone
#   pwsh -File tools\android\build_apk.ps1 -Release     -> out\android\apk\wwe2k17-android-v1.0.0.apk (the release name)
# Inputs: out\android\sdk-install-arm64\lib (build_sdk_android.ps1), out\android\game-arm64\libmain.so
# (build_game_android.ps1), out\android\launcher-arm64\liblauncher.so (build_launcher.ps1 -Target android).
# Never game files: only our code, the recompiled code and the launcher's own art (assets\launcher\wwe2k17_logo.png
# and the app icon made from assets\launcher\wwe2k17_icon_1024.png).
# Signing: every build on CI uses the release key (WWE2K17_KEYSTORE, restored by the workflow from secrets), so a newer
# build always updates the older one. A throwaway debug key made on the runner would sign every run differently and force
# the player to uninstall first -- this script refuses to make one when $env:CI is set (see the key section below). The
# debug key is a local-only fallback: it lives outside the repo (%USERPROFILE%\.android\wwe2k17-debug.jks), made once with
# keytool; its password is Android's usual debug-key "android" (a development key).
# tools\android\signing_fingerprint.txt holds the RELEASE key's SHA-256: an APK signed with another key cannot update an installed game,
# and a player's only way out is to uninstall. A missing release key is never remade (the build fails instead); a missing local
# debug key is made once below.
# Version: android\VERSION (android-vMAJOR.MINOR.PATCH[.HOTFIX][-dev]); versionCode = major*100000 + minor*1000 +
# patch*10 + hotfix (the check_apk.py formula, computed here in PowerShell). tools\android\check_apk.py
# re-derives both values from android\VERSION after signing, so a drift between packer and checker fails the build
# instead of shipping a wrong version.
# Beta numbering: one VERSION bump per beta (android-v1.0.0-dev -> android-v1.0.1-dev -> ... -> android-v1.0.9-dev ->
# android-v1.1.0-dev). The -dev suffix stays on betas: it is what keeps a beta (1.0.0-dev, code 100000) distinct from
# the stable release of the same numbers, so the first stable release must be numbered above the last beta (a stable
# 1.0.0 can no longer exist -- its code is spent). The app label carries the same version: "WWE 2K17 <versionName>".
#   -Release: a release APK. Implies -NoDebuggable and refuses (exit 2) unless tools\sdk_pins.json exists and the
#             Android SDK install (out\android\sdk-install-arm64\sdk_commit.txt, stamped by build_sdk_android.ps1)
#             was built from the SDK commit of the PC pin (last entry) with no tracked edits, so the APK and the PC
#             exe never carry different SDK code. The pin file exists but its only entry is a placeholder (all-zero
#             sdk_commit) until the first SDK build is pinned, so -Release refuses with a clear message until then.
#             -Release also refuses a VERSION ending in -dev (bump android\VERSION to the release version first).
#   -BundleDrivers: pack the custom Vulkan drivers built from source (tools\android\drivers\build_drivers.ps1,
#             not written yet) into the APK. NOT packaged by default: the phone's own driver is the default, and a
#             player can still import their own (launcher, driver feed). The libadrenotools hook libraries below
#             stay for that.
# Signing key: WWE2K17_KEYSTORE (+ WWE2K17_KEYSTORE_PASSWORD / WWE2K17_KEY_ALIAS / WWE2K17_KEY_PASSWORD) point at
# the release key, used for every build on CI (dev and release alike); without them the local debug key below is used.
# The release keystore itself is made by hand and never committed (see work/2K17-BUILD-CHAIN.md); this round does
# not make one.
#
# APK packer for this port: package
# com.unknuw.wwe2k17.unofficial, version 1.0.0, no viewer (no libviewer.so until the viewer exists), no stream
# variants, no run lock / compile queue / folder locks (none of those helpers exist yet).
param([switch]$Install, [switch]$NoDebuggable, [switch]$BundleDrivers, [switch]$Release)
. "$PSScriptRoot\env.ps1"
$ErrorActionPreference = 'Stop'

$sdl = "$ProjectRoot\thirdparty\rexglue-sdk-src\thirdparty\sdl3\android-project\app\src\main\java"
$ours = "$ProjectRoot\android\java"
$manifest = "$ProjectRoot\android\AndroidManifest.xml"
$obj = "$AndroidOut\apk-obj"
$gameDir = $AndroidDirs.Game
if (-not (Test-Path $sdl)) { "build_apk.ps1: SDL's Java is missing ($sdl): clone the SDK source (thirdparty\rexglue-sdk-src) first"; exit 2 }
if (-not (Test-Path $manifest)) { "build_apk.ps1: the manifest is missing ($manifest)"; exit 2 }

# -- Version (android\VERSION, e.g. android-v1.0.0-dev) ----------------------------------------------------------
$versionLine = (Get-Content "$ProjectRoot\android\VERSION" -TotalCount 1).Trim()
if ($versionLine -notmatch '^android-v(\d+)\.(\d+)\.(\d+)(?:\.(\d+))?(-dev)?$') {
    "build_apk.ps1: android\VERSION '$versionLine' does not parse (want android-vMAJOR.MINOR.PATCH[.HOTFIX][-dev])"; exit 2
}
$major = [int]$Matches[1]; $minor = [int]$Matches[2]; $patch = [int]$Matches[3]
$hotfix = if ($Matches[4]) { [int]$Matches[4] } else { 0 }
$isDev = [bool]$Matches[5]
$versionName = "$major.$minor.$patch" + $(if ($hotfix) { ".$hotfix" }) + $(if ($isDev) { "-dev" })
$versionCode = $major * 100000 + $minor * 1000 + $patch * 10 + $hotfix
$apk = if ($Release) { "$($AndroidDirs.Apk)\wwe2k17-$versionLine.apk" } else { "$($AndroidDirs.Apk)\wwe2k17-android-dev.apk" }
if ($Release -and $isDev) { "build_apk.ps1: -Release with android\VERSION '$versionLine' (still -dev): bump it to the release version first"; exit 2 }

# -- Keys ----------------------------------------------------------------------------------------------------------------
# Release key (CI release builds): WWE2K17_KEYSTORE (+ KEYSTORE_PASSWORD / KEY_ALIAS / KEY_PASSWORD) point at the
# release key; without them the debug key below is used, exactly as before.
$keystore = if ($env:WWE2K17_KEYSTORE) { $env:WWE2K17_KEYSTORE } else { "$env:USERPROFILE\.android\wwe2k17-debug.jks" }
$keystorePass = if ($env:WWE2K17_KEYSTORE_PASSWORD) { $env:WWE2K17_KEYSTORE_PASSWORD } else { 'android' }
$keyAlias = if ($env:WWE2K17_KEY_ALIAS) { $env:WWE2K17_KEY_ALIAS } else { 'wwe2k17-debug' }
$keyPass = if ($env:WWE2K17_KEY_PASSWORD) { $env:WWE2K17_KEY_PASSWORD } else { 'android' }
# (The fingerprint file, tools\android\signing_fingerprint.txt, names the RELEASE key; check_apk.py reads it
# directly. It is not consulted here: a missing debug key is made once below, a missing release key refuses above.)

# -- Release pin check ---------------------------------------------------------------------------------------------------
if ($Release) {
    $NoDebuggable = [switch]$true
    $pinsFile = "$PSScriptRoot\..\sdk_pins.json"
    if (-not (Test-Path $pinsFile)) {
        "build_apk.ps1 -Release: no tools\sdk_pins.json yet (the PC SDK pin does not exist): the release pin check cannot run, so no release APK is built. Create the pin file first (see work/2K17-BUILD-CHAIN.md)."; exit 2
    }
    $pins = (Get-Content $pinsFile -Raw | ConvertFrom-Json).pins
    if (-not $pins -or $pins.Count -eq 0) {
        "build_apk.ps1 -Release: tools\sdk_pins.json has no pins yet (the PC SDK has not been built and pinned): run the PC SDK build, then record the pin (see work/2K17-RELEASE-CHECKS.md)."; exit 2
    }
    $pinCommit = $pins[-1].sdk_commit
    if ($pinCommit -notmatch '^[0-9a-f]{40}$') {
        "build_apk.ps1 -Release: the PC pin $($pins[-1].id) has sdk_commit '$pinCommit', not a 40-hex commit: fix tools\sdk_pins.json (see work/2K17-RELEASE-CHECKS.md)."; exit 2
    }
    if ($pinCommit -match '^0+$') {
        "build_apk.ps1 -Release: the PC pin $($pins[-1].id) has no SDK commit yet (sdk_commit is all zeros): the PC SDK has not been built and pinned. Run tools\build-sdk.ps1 and tools\android\build_sdk_android.ps1, then record the pin in tools\sdk_pins.json (see work/2K17-RELEASE-CHECKS.md)."; exit 2
    }
    $stampFile = "$($AndroidDirs.SdkInstall)\sdk_commit.txt"
    if (-not (Test-Path $stampFile)) {
        "build_apk.ps1 -Release: no $stampFile (the Android SDK install predates the stamp). Rebuild: pwsh -File tools\android\build_sdk_android.ps1 -Run NAME; the PC pin is $($pins[-1].id) = $pinCommit"; exit 2
    }
    $stamp = @{}; Get-Content $stampFile | ForEach-Object { if ($_ -match '^(\w+)=(.*)$') { $stamp[$Matches[1]] = $Matches[2] } }
    if ($stamp['commit'] -ne $pinCommit) {
        "build_apk.ps1 -Release: the Android SDK install was built from $($stamp['commit']), the PC pin $($pins[-1].id) is $pinCommit. Rebuild the Android SDK from the pinned commit (build_sdk_android.ps1) and the game library (build_all.ps1)."; exit 2
    }
    if ([int]$stamp['dirty_tracked_files'] -ne 0) {
        "build_apk.ps1 -Release: the Android SDK install was built with $($stamp['dirty_tracked_files']) uncommitted tracked edits in the SDK checkout; rebuild from a clean tree."; exit 2
    }
    "release pin check: Android SDK install = $pinCommit (pin $($pins[-1].id)), clean"
}

# -- Native libraries ----------------------------------------------------------------------------------------------------
$libs = [ordered]@{
    'libc++_shared.so'   = "$Llvm\..\sysroot\usr\lib\aarch64-linux-android\libc++_shared.so"
    'librexruntime.so'   = "$($AndroidDirs.SdkInstall)\lib\librexruntime.so"
    'librexgpu-xenos.so' = "$($AndroidDirs.SdkInstall)\lib\librexgpu-xenos.so"
    'libmain.so'         = "$gameDir\libmain.so"
    'liblauncher.so'     = "$($AndroidDirs.Launcher)\liblauncher.so"
    # libadrenotools' hook libraries, built with the game (the exact output folder under the game build is not
    # pinned yet: search the game build tree for them instead of assuming a path).
    'libhook_impl.so'    = (Get-ChildItem $gameDir -Recurse -Filter 'libhook_impl.so' -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty FullName)
    'libmain_hook.so'    = (Get-ChildItem $gameDir -Recurse -Filter 'libmain_hook.so' -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty FullName)
}
foreach ($k in $libs.Keys) { if (-not $libs[$k] -or -not (Test-Path $libs[$k])) { "build_apk.ps1: missing $k ($($libs[$k]))"; exit 2 } }
# A release needs the launcher library newer than its CMakeCache (a failed launcher build after a reconfigure
# leaves the new cache with the old liblauncher.so).
$launcherCache = "$($AndroidDirs.Launcher)\CMakeCache.txt"
if ($Release -and (Test-Path $launcherCache) -and ((Get-Item $libs['liblauncher.so']).LastWriteTime -lt (Get-Item $launcherCache).LastWriteTime)) {
    "build_apk.ps1: liblauncher.so is older than its CMakeCache.txt (a launcher build failed after a reconfigure?): run build_launcher.ps1 -Target android again"; exit 2
}
# The custom Vulkan drivers built from source (tools\android\drivers\build_drivers.ps1, not written yet); optional.
if ($BundleDrivers) {
    foreach ($d in @(Get-ChildItem "$AndroidOut\drivers" -Filter 'libvulkan_*.so' -ErrorAction SilentlyContinue)) {
        $libs[$d.Name] = $d.FullName
    }
    if (-not (Get-ChildItem "$AndroidOut\drivers" -Filter 'libvulkan_*.so' -ErrorAction SilentlyContinue)) {
        "build_apk.ps1: -BundleDrivers but no libvulkan_*.so under $AndroidOut\drivers (build them first: tools\android\drivers\build_drivers.ps1 does not exist yet)"; exit 2
    }
}

function Run([string]$What, [scriptblock]$Cmd) {
    $out = & $Cmd 2>&1
    if ($LASTEXITCODE -ne 0) { "build_apk.ps1: $What failed (exit $LASTEXITCODE)"; $out | Select-Object -Last 30; exit 1 }
}

$t0 = Get-Date
if (Test-Path $obj) { Remove-Item $obj -Recurse -Force }
foreach ($d in 'classes', 'dex', 'zip\lib\arm64-v8a', 'assets', 'res') { [void](New-Item -ItemType Directory -Force "$obj\$d") }

# 1. Java -> classes -> dex
$sources = @(Get-ChildItem $sdl, $ours -Recurse -Filter *.java | ForEach-Object FullName)
$sources | Set-Content "$obj\sources.txt" -Encoding ascii
Run 'javac' { & "$Jdk\bin\javac.exe" --release 11 -encoding UTF-8 -nowarn -classpath $AndroidJar -d "$obj\classes" "@$obj\sources.txt" }
Run 'jar' { & "$Jdk\bin\jar.exe" cf "$obj\classes.jar" -C "$obj\classes" . }
Run 'd8' { & "$BuildTools\d8.bat" --release --min-api $MinApi --lib $AndroidJar --output "$obj\dex" "$obj\classes.jar" }

# 2. Manifest (+ assets, + the icon) -> base APK
if (Test-Path "$ProjectRoot\db\shaders\shader_list.txt") { Copy-Item "$ProjectRoot\db\shaders\shader_list.txt" "$obj\assets\" }
Copy-Item "$ProjectRoot\assets\launcher\wwe2k17_logo.png" "$obj\assets\"  # the launcher's logo (SDL reads assets)
if (Test-Path "$ProjectRoot\THIRD_PARTY.md") { Copy-Item "$ProjectRoot\THIRD_PARTY.md" "$obj\assets\" }
# The seed files (tools\make_shader_seed.ps1, out\shader_seed.bin + the two pipeline seeds): the
# launcher installs them into saves/cache/ before PLAY. Without the shader seed the game picture
# stays black on the phone, so a release APK refuses to build without one; a dev APK only warns.
$seed = "$ProjectRoot\out\shader_seed.bin"
if (Test-Path $seed) { Copy-Item $seed "$obj\assets\"; "seed: shader_seed.bin ({0:N0} bytes)" -f (Get-Item $seed).Length }
elseif ($Release) { "build_apk.ps1 -Release: no $seed (run tools\make_shader_seed.ps1 on the PC first): a release without the shader seed shows a black picture."; exit 2 }
else { "build_apk.ps1: WARNING: no $seed (run tools\make_shader_seed.ps1): the game picture stays black on the phone." }
foreach ($s in 'pipelines_seed.w12p', 'declarations_seed.w12d') {
    $p = "$ProjectRoot\out\$s"
    if (Test-Path $p) { Copy-Item $p "$obj\assets\"; "seed: $s ({0:N0} bytes)" -f (Get-Item $p).Length }
    else { "build_apk.ps1: no $p (run tools\make_shader_seed.ps1): the first start stutters more." }
}
# The Indonesian payload (tools\indonesian\build_payload.py,
# assets\launcher\indonesian_strings.bin): the launcher installs it into
# saves/cache/ before PLAY, and the game reads it when the language is
# "id". A missing one is never a refusal - the game just plays in
# English - so a release without it only warns, unlike the shader seed.
$payload = "$ProjectRoot\assets\launcher\indonesian_strings.bin"
if (Test-Path $payload) { Copy-Item $payload "$obj\assets\"; "indonesian: indonesian_strings.bin ({0:N0} bytes)" -f (Get-Item $payload).Length }
else { "build_apk.ps1: WARNING: no $payload (run tools\indonesian\build_payload.py): the game plays in English even when the language is Indonesian." }
# The music slot table (round 61, assets/launcher/music_slots.txt): the proven theme
# list the staged-music player (src/music_player.h) reads from saves/cache/.
# A missing one is never a refusal -- the player just has no allowlist, so
# every theme plays stock -- but a copied file that is not the slot table
# (wrong first line) stops the build: the player trusts it as the allowlist.
$slots = "$ProjectRoot\assets\launcher\music_slots.txt"
if (Test-Path $slots) {
  $first = Get-Content -Path $slots -TotalCount 1 -ErrorAction Stop
  if (-not ($first -like "# WWE 2K17 music slot map*")) { throw "music_slots.txt has the wrong content (expected the WWE 2K17 music slot map, got: $first)" }
  Copy-Item $slots "$obj\assets\"; "music: music_slots.txt ({0:N0} bytes)" -f (Get-Item $slots).Length
}
else { "build_apk.ps1: WARNING: no $slots (expected assets/launcher/music_slots.txt): staged entrance music stays off." }
# The launcher icon in Android's five densities, from assets\launcher\wwe2k17_icon_1024.png (the Brock Lesnar cover, 1024x1024).
Add-Type -AssemblyName System.Drawing
$icon = [System.Drawing.Image]::FromFile("$ProjectRoot\assets\launcher\wwe2k17_icon_1024.png")
try {
    foreach ($d in @(@('mdpi', 48), @('hdpi', 72), @('xhdpi', 96), @('xxhdpi', 144), @('xxxhdpi', 192))) {
        [void](New-Item -ItemType Directory -Force "$obj\res\mipmap-$($d[0])")
        $bmp = [System.Drawing.Bitmap]::new($d[1], $d[1])
        $g = [System.Drawing.Graphics]::FromImage($bmp)
        $g.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
        $g.PixelOffsetMode = [System.Drawing.Drawing2D.PixelOffsetMode]::HighQuality
        $g.DrawImage($icon, 0, 0, $d[1], $d[1])
        $g.Dispose()
        $bmp.Save("$obj\res\mipmap-$($d[0])\ic_launcher.png", [System.Drawing.Imaging.ImageFormat]::Png)
        $bmp.Dispose()
    }
} finally { $icon.Dispose() }
# The app label carries the version ("WWE 2K17 1.0.0-dev"): the manifest source keeps the plain "WWE 2K17" and the
# versioned label is staged here, so the launcher icon always names the build that is installed. aapt2 link has no
# label flag, so the staged manifest is a copy with every android:label replaced; the link step below uses it.
$appLabel = "WWE 2K17 $versionName"
$stagedManifest = "$obj\AndroidManifest.xml"
$manifestText = Get-Content $manifest -Raw
$labelCount = ([regex]::Matches($manifestText, [regex]::Escape('android:label="WWE 2K17"'))).Count
if ($labelCount -eq 0) { "build_apk.ps1: no android:label=`"WWE 2K17`" in $manifest (the label staging cannot run)"; exit 2 }
$manifestText.Replace('android:label="WWE 2K17"', "android:label=`"$appLabel`"") | Set-Content $stagedManifest -NoNewline
"app label: $appLabel ($labelCount labels staged)"
Run 'aapt2 compile' { & "$BuildTools\aapt2.exe" compile --dir "$obj\res" -o "$obj\res.zip" }
$aaptArgs = @('link', '--manifest', $stagedManifest, '-I', $AndroidJar, '--min-sdk-version', "$MinApi",
              '--target-sdk-version', "$ApiLevel", '--version-code', "$versionCode", '--version-name', $versionName,
              '-A', "$obj\assets", '-R', "$obj\res.zip", '--auto-add-overlay',
              '-o', "$obj\base.apk")
if (-not $NoDebuggable) { $aaptArgs += '--debug-mode' }
Run 'aapt2 link' { & "$BuildTools\aapt2.exe" @aaptArgs }

# 3. classes.dex + the native libraries (debug info stripped; the unstripped copies stay in out\android\symbols)
Copy-Item "$obj\dex\classes.dex" "$obj\zip\classes.dex"
foreach ($k in $libs.Keys) {
    Run "llvm-strip $k" { & "$Llvm\llvm-strip.exe" --strip-debug -o "$obj\zip\lib\arm64-v8a\$k" $libs[$k] }
}
Copy-Item $libs['librexruntime.so'], $libs['librexgpu-xenos.so'] $AndroidDirs.Symbols -Force
Add-Type -AssemblyName System.IO.Compression, System.IO.Compression.FileSystem
$zip = [System.IO.Compression.ZipFile]::Open("$obj\base.apk", [System.IO.Compression.ZipArchiveMode]::Update)
try {
    foreach ($f in Get-ChildItem "$obj\zip" -Recurse -File) {
        $name = $f.FullName.Substring("$obj\zip\".Length).Replace('\', '/')
        [void][System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile($zip, $f.FullName, $name,
            [System.IO.Compression.CompressionLevel]::Optimal)
    }
} finally { $zip.Dispose() }

# 4. Align (16 KB for .so files) and sign
Run 'zipalign' { & "$BuildTools\zipalign.exe" -f -P 16 4 "$obj\base.apk" "$obj\aligned.apk" }
# Every library's LOAD segments 16 KB-aligned (phones with 16 KB pages refuse to load the rest), checked before
# signing so a bad library fails here instead of shipping.
Run '16 KB alignment' { & py "$ProjectRoot\tools\android\check_page_align.py" "$obj\aligned.apk" --expect @($libs.Keys) }
if (-not (Test-Path $keystore)) {
    if ($env:WWE2K17_KEYSTORE) {
        "build_apk.ps1: the release key $keystore is missing (WWE2K17_KEYSTORE). The release keystore was not restored."
        exit 1
    }
    if ($env:CI) {
        "build_apk.ps1: no keystore on CI and WWE2K17_KEYSTORE is not set: the signing-key step did not restore the release key. Refusing to sign with a throwaway debug key -- a build signed that way cannot update the previous build."
        exit 1
    }
    # The fingerprint file names the RELEASE key (tools\android\signing_fingerprint.txt), not this debug key:
    # a missing local debug key is made once here (its fingerprint is not pinned; only a local build with it is
    # checked with --no-signature). A missing release key is never remade — see the branch above.
    [void](New-Item -ItemType Directory -Force (Split-Path $keystore))
    Run 'keytool' { & "$Jdk\bin\keytool.exe" -genkeypair -keystore $keystore -storepass android -keypass android `
        -alias wwe2k17-debug -keyalg RSA -keysize 2048 -validity 10000 -dname "CN=wwe2k17 debug, O=wwe2k17" }
    "created the debug key $keystore"
}
Run 'apksigner' { & "$BuildTools\apksigner.bat" sign --ks $keystore --ks-pass pass:$keystorePass --ks-key-alias $keyAlias --key-pass pass:$keyPass `
    --v1-signing-enabled true --v2-signing-enabled true --v3-signing-enabled true `
    --out $apk "$obj\aligned.apk" }
# The manifest's flags, the version, the label, the libraries, the seed assets and the key's fingerprint, read back from
# the APK (prints the SHA-256). The signature is verified whenever the release key signed the APK (every CI build); only a
# local build with the debug key skips it (--no-signature below). A release APK must never skip it.
$checkArgs = @("$ProjectRoot\tools\android\check_apk.py", $apk, '--build-tools', $BuildTools)
if ($Release) { $checkArgs += '--release' }
elseif (-not $env:WWE2K17_KEYSTORE) { $checkArgs += '--no-signature' }  # local build with the debug key only
& py @checkArgs
if ($LASTEXITCODE -ne 0) {
    # A failed release check must not leave a signed, release-named APK that could be shipped.
    if ($Release -and (Test-Path $apk)) { Move-Item $apk ($apk -replace '\.apk$', '.FAILED.apk') -Force; "renamed the failed APK to *.FAILED.apk" }
    "build_apk.ps1: the APK check failed (exit $LASTEXITCODE)"; exit 1
}
"apk: {0:N1} MB  {1}  ({2} s)" -f ((Get-Item $apk).Length / 1MB), $apk, [int]((Get-Date) - $t0).TotalSeconds

if ($Install) {
    "installing on the phone (confirm on the phone if ColorOS asks)..."
    & $Adb install -r $apk
    exit $LASTEXITCODE
}
