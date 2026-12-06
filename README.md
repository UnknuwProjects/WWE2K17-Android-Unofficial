<p align="center"><img src="assets/launcher/wwe2k17_logo.png" alt="WWE 2K17" width="520"></p>

# WWE 2K17 Android

Unofficial Android port of **WWE 2K17 (Xbox 360)**, built by statically recompiling the game's PowerPC code with [ReXGlue](https://github.com/rexglue/rexglue-sdk) v0.10.1. It is based on [iMrBurn/wwe2k17-pc](https://github.com/iMrBurn/wwe2k17-pc) (GPL-3.0), the Windows PC port of the same game: the codegen config, the native renderer and the host hooks come from there, and the Android layer is built on top of it in this repo.

**No game data is in this repo, and none is linked.** You need your own copy of the Xbox 360 game and its Title Update 1.04. Please do not ask for game files in the issues.

> **Status: in development. No release yet** — the first CI build has not gone green.

## What it will be

- An APK (Android 9–16, Vulkan 1.2, SDL3) with its own launcher: pick the game file, install DLC, manage saves, check for updates, install GPU driver packs.
- Your files in `0/WWE2K17` on the phone (saves, mods, DLC, logs), or a folder you pick.
- Touch controls, an in-game settings panel, performance presets with an FPS lock, and a performance overlay.
- Full Indonesian translation of the game's text (20,309 strings).
- Mods: staged songs, logos, videos, DLC and superstars, installed by moving the files, not copying them.

## Building

The Android build runs on GitHub Actions (`.github/workflows/android.yml`, manual runs). It needs the encrypted game files in `ci/` and the `XEX_KEY` secret — see the workflow for the exact steps.

The PC host build (needed for codegen and the shader seed) runs on Windows 10/11 with Visual Studio 2022, LLVM/Clang 20+, CMake 3.25+, Ninja and Python 3:

```powershell
tools\build-sdk.ps1   # build the ReXGlue SDK v0.10.1 with this project's patches
tools\setup.ps1 -Iso "D:\WWE 2K17.iso" -TitleUpdate "D:\tu00000001_00000000"
tools\build.ps1       # translate and compile
tools\run.ps1         # run in a window
```

## Layout

- `wwe2k17_manifest.toml`: the ReXGlue project (code generated from the Title Update 1.04 image).
- `config/`: function entry points and hooks the recompiler needs.
- `src/`: the host app.
- `android/`: the Android port — manifest, Java launcher and game activities.
- `tools/`: setup and build scripts, plus the offline analysis tools.
- `ci/`: the encrypted game files codegen reads (`default.xex.enc`, `default.xexp.enc`).

## License

GPL-3.0 (see [LICENSE](LICENSE)). ReXGlue and its dependencies keep their own licenses. WWE 2K17 belongs to its owners; this project is not affiliated with them.
