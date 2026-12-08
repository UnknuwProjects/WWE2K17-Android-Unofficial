#!/usr/bin/env python3
"""What a built WWE 2K17 APK must say, read back from the APK itself.

  py tools\\android\\check_apk.py <apk> --build-tools <folder>

Checks (exit 1 and one FAIL line each when wrong):
  - every activity's configChanges holds all the bits a running game must survive (SDL cannot rebuild its activity);
  - android:hasFragileUserData is on: uninstalling asks to keep the data (the saves live in the app's files folder);
  - versionCode is the one android\\VERSION gives and above 0 (no WWE 2K17 APK has shipped yet, so the floor is
    0: any valid code installs; the first shipped code becomes the floor);
  - versionName is the one android\\VERSION gives (android-vMAJOR.MINOR.PATCH[.HOTFIX][-dev] -> MAJOR.MINOR.PATCH[.HOTFIX][-dev]);
  - the app label (application and every activity) is "WWE 2K17 <versionName>": the name on the phone always says
    which beta is installed (build_apk.ps1 stages the versioned label from android\\VERSION at pack time);
  - the native libraries the activities load are in lib/arm64-v8a;
  - the launcher's logo is in assets (the launcher reads it);
  - the shader seed is in assets for a release APK: without it the game picture stays black on the phone. A dev APK
    only gets a warning (a dev build is how the chain is first proven, before any PC run has produced a seed);
  - the signing key's SHA-256 is tools\\android\\signing_fingerprint.txt (the RELEASE key): an APK from another key
    fails to install as an update, and the only way out for a player is to uninstall. --no-signature skips this
    one (a local build with the debug key only — every CI build is signed with the release key; a release APK must
    never skip it).

Deliberately not checked, and why:
  - No stream-free build check: 2K17 has one game library and no stream variants.
  - No libmain.so version-string check: 2K17 has no release flag that stamps the PC version into the library.
  - No shader_list.txt check: 2K17 has no db\\shaders\\shader_list.txt; the shader seed above is its equivalent.

The version rule is the same one tools\\android\\build_apk.ps1 computes inline (same regex, same sum); the checker
re-derives both values independently from android\\VERSION, so a drift between packer and checker fails the build
instead of shipping a wrong version. `check_apk.py --version-code android-vX.Y.Z[.H][-dev]` prints the versionCode
(exit 0); exit 2 = not a version, exit 3 = not above the highest shipped code.
"""
import argparse
import re
import subprocess
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
# No WWE 2K17 APK has shipped yet (the first release is v1.0.0). The floor
# becomes the first shipped code the moment one exists.
LAST_SHIPPED_CODE = 0
ACTIVITIES = ('QuickStartActivity', 'LauncherActivity', 'GameActivity', 'TouchEditActivity')
# The native libraries build_apk.ps1 packs into every APK (its $libs table).
LIBRARIES = ('libc++_shared.so', 'librexruntime.so', 'librexgpu-xenos.so', 'libmain.so', 'liblauncher.so',
             'libhook_impl.so', 'libmain_hook.so')
# android.content.pm.ActivityInfo CONFIG_* (the values aapt writes for the manifest's names).
CONFIG_BITS = {
    'mcc': 0x1, 'mnc': 0x2, 'locale': 0x4, 'touchscreen': 0x8, 'keyboard': 0x10, 'keyboardHidden': 0x20, 'navigation': 0x40,
    'orientation': 0x80, 'screenLayout': 0x100, 'uiMode': 0x200, 'screenSize': 0x400, 'smallestScreenSize': 0x800,
    'density': 0x1000, 'layoutDirection': 0x2000, 'colorMode': 0x4000, 'grammaticalGender': 0x8000,
    'fontWeightAdjustment': 0x10000000, 'fontScale': 0x40000000,
}
# build_apk.ps1 packs these assets; the logo is always there, the seed is
# what makes the game show a picture, the pipeline seeds only soften the
# first start (their absence is reported, never a failure).
LOGO_ASSET = 'assets/wwe2k17_logo.png'
SHADER_SEED_ASSET = 'assets/shader_seed.bin'
PIPELINE_SEED_ASSETS = ('assets/pipelines_seed.w12p', 'assets/declarations_seed.w12d')

VERSION_RE = re.compile(r'android-v(\d+)\.(\d+)\.(\d+)(?:\.(\d+))?(-dev)?$')


def parse_version(version: str):
    """android\\VERSION -> (versionName, versionCode), exactly as build_apk.ps1 derives them."""
    m = VERSION_RE.fullmatch(version.strip())
    if not m:
        raise ValueError(f'android\\VERSION is not android-vMAJOR.MINOR.PATCH[.HOTFIX][-dev]: {version!r}')
    major, minor, patch = (int(g) for g in m.groups()[:3])
    hotfix = int(m.group(4) or 0)
    is_dev = bool(m.group(5))
    name = f'{major}.{minor}.{patch}'
    if hotfix:
        name += f'.{hotfix}'
    if is_dev:
        name += '-dev'
    return name, major * 100000 + minor * 1000 + patch * 10 + hotfix


def version_code(version: str) -> int:
    return parse_version(version)[1]


def parse_manifest(text: str):
    """aapt's xmltree dump -> [(element, {attribute: raw value})] in file order."""
    elements = []
    for line in text.splitlines():
        s = line.strip()
        m = re.match(r'E: (\S+)', s)
        if m:
            elements.append((m.group(1), {}))
            continue
        m = re.match(r'A: (?:http://schemas\.android\.com/apk/res/)?(?:android:)?([A-Za-z]+)(?:\(0x[0-9a-f]+\))?=(.*)', s)
        if m and elements:
            elements[-1][1][m.group(1)] = m.group(2)
    return elements


def int_value(raw: str):
    m = re.search(r'\(type 0x[0-9a-f]+\)(0x[0-9a-f]+)', raw)
    return int(m.group(1), 16) if m else None


def str_value(raw: str):
    m = re.match(r'"([^"]*)"', raw)
    return m.group(1) if m else None


def known_fingerprint() -> str:
    path = HERE / 'signing_fingerprint.txt'
    if not path.is_file():
        return ''
    for line in path.read_text(encoding='ascii').splitlines():
        line = line.strip().lower()
        if re.fullmatch(r'[0-9a-f]{64}', line):
            return line
    return ''


def check_manifest(text: str, version: str) -> list:
    fails = []
    elements = parse_manifest(text)
    manifest = next((a for e, a in elements if e == 'manifest'), {})
    application = next((a for e, a in elements if e == 'application'), {})
    want_name, want_code = parse_version(version)
    code = int_value(manifest.get('versionCode', ''))
    if code != want_code:
        fails.append(f'versionCode is {code}, android\\VERSION gives {want_code}')
    if code is None or code <= LAST_SHIPPED_CODE:
        fails.append(f'versionCode {code} is not above {LAST_SHIPPED_CODE}: it would not install as an update')
    name = str_value(manifest.get('versionName', ''))
    if name != want_name:
        fails.append(f'versionName is {name}, android\\VERSION says {want_name}')
    want_label = f'WWE 2K17 {want_name}'
    label = str_value(application.get('label', ''))
    if label != want_label:
        fails.append(f'application label is {label!r}, want {want_label!r}')
    if int_value(application.get('hasFragileUserData', '')) in (None, 0):
        fails.append('android:hasFragileUserData is not on')
    want_bits = 0
    for bit in CONFIG_BITS.values():
        want_bits |= bit
    for activity in ACTIVITIES:
        found = [a for e, a in elements if e == 'activity' and (str_value(a.get('name', '')) or '').endswith('.' + activity)]
        if len(found) != 1:
            fails.append(f'{activity}: {len(found)} activities in the manifest')
            continue
        bits = int_value(found[0].get('configChanges', '')) or 0
        missing = [n for n, b in CONFIG_BITS.items() if not bits & b]
        if missing:
            fails.append(f'{activity}: configChanges lacks {"|".join(missing)}')
        alabel = str_value(found[0].get('label', ''))
        if alabel != want_label:
            fails.append(f'{activity}: label is {alabel!r}, want {want_label!r}')
    return fails


def check_libraries(apk: str) -> list:
    with zipfile.ZipFile(apk) as z:
        names = set(z.namelist())
    return [f'lib/arm64-v8a/{n} is not in the APK' for n in LIBRARIES if f'lib/arm64-v8a/{n}' not in names]


def check_assets(apk: str, release: bool) -> tuple:
    """(fails, notes): the logo is required; the shader seed is required for a release and a warning for a dev
    APK (a dev build proves the chain before any PC run has produced a seed); the pipeline seeds are notes only."""
    fails, notes = [], []
    with zipfile.ZipFile(apk) as z:
        names = set(z.namelist())
    if LOGO_ASSET not in names:
        fails.append(f'{LOGO_ASSET} is not in the APK (build_apk.ps1 packs assets\\launcher\\wwe2k17_logo.png)')
    if SHADER_SEED_ASSET not in names:
        msg = (f'{SHADER_SEED_ASSET} is not in the APK (run tools\\make_shader_seed.ps1 on the PC first): '
               'the game picture stays black on the phone')
        (fails if release else notes).append(msg)
    for asset in PIPELINE_SEED_ASSETS:
        if asset not in names:
            notes.append(f'{asset} is not in the APK: the first start stutters more')
    return fails, notes


def check_signature(apk: str, tools: Path) -> list:
    out = subprocess.run([str(tools / 'apksigner.bat'), 'verify', '--verbose', '--print-certs', apk],
                         capture_output=True, text=True, shell=False)
    m = re.search(r'certificate SHA-256 digest: ([0-9a-f]{64})', out.stdout)
    if out.returncode or not m:
        return [f'apksigner verify failed: {(out.stdout + out.stderr).strip()[:300]}']
    for line in out.stdout.splitlines():
        if line.startswith('Verified using v'):
            print(line.strip())
    actual = m.group(1)
    print(f'signing key SHA-256: {actual}')
    known = known_fingerprint()
    if not known:
        return ['tools\\android\\signing_fingerprint.txt has no fingerprint yet (the release keystore is not made): '
                'record the key first, or pass --no-signature for a dev build']
    if actual != known:
        return [f'signed with another key: {actual}, tools\\android\\signing_fingerprint.txt says {known}']
    return []


def code_command(version: str) -> int:
    """`check_apk.py --version-code android-vX.Y.Z[.H][-dev]` prints the versionCode (exit 0); exit 2 = not a
    version, exit 3 = not above LAST_SHIPPED_CODE (it would not install over a shipped APK)."""
    try:
        code = version_code(version)
    except ValueError as e:
        print(f'check_apk: {e}')
        return 2
    if code <= LAST_SHIPPED_CODE:
        print(f'check_apk: versionCode {code} from {version} is not above {LAST_SHIPPED_CODE}: it would not install as an update')
        return 3
    print(code)
    return 0


def main() -> int:
    if len(sys.argv) == 3 and sys.argv[1] == '--version-code':
        return code_command(sys.argv[2])
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('apk')
    ap.add_argument('--build-tools', required=True, help="the Android SDK's build-tools folder (aapt, apksigner)")
    ap.add_argument('--no-signature', action='store_true')
    ap.add_argument('--release', action='store_true', help='a release APK: the shader seed must be packed')
    ap.add_argument('--version-file', default=str(ROOT / 'android' / 'VERSION'))
    args = ap.parse_args()
    tools = Path(args.build_tools)
    dump = subprocess.run([str(tools / 'aapt.exe'), 'dump', 'xmltree', args.apk, 'AndroidManifest.xml'],
                          capture_output=True, text=True)
    if dump.returncode:
        print(f'check_apk: FAIL aapt: {dump.stderr.strip()[:300]}')
        return 1
    version = Path(args.version_file).read_text(encoding='ascii').strip()
    fails = check_manifest(dump.stdout, version)
    fails += check_libraries(args.apk)
    asset_fails, notes = check_assets(args.apk, args.release)
    fails += asset_fails
    for n in notes:
        print(f'check_apk: note {n}')
    if not args.no_signature:
        fails += check_signature(args.apk, tools)
    for f in fails:
        print(f'check_apk: FAIL {f}')
    if not fails:
        want_name, want_code = parse_version(version)
        print(f'check_apk: ok ({want_name}, versionCode {want_code}, label WWE 2K17 {want_name}, configChanges and hasFragileUserData as asked, '
              f'{len(LIBRARIES)} native libraries present, {LOGO_ASSET} packed)')
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
