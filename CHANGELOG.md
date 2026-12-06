# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
The release notes for a version come from its section here, so the
what's-new is written for players, not copied from commit subjects.

## [v1.0.0] - Unreleased

First release. No Android build has gone green in CI yet and nothing in
this list has run on a phone: what follows is what the code does, not
what a phone has proved. The widescreen menu stretch is wired but not
matched to Hor+ yet, and the shader seed's coverage is unproven until
the first picture appears.

### Added

- WWE 2K17 (Xbox 360) with Title Update 1.04, natively recompiled to
  ARM64 with ReXGlue v0.10.1 and rendered with Vulkan 1.2. Android 9
  to 16 (minSdk 28, targetSdk 36), package
  com.unknuw.wwe2k17.unofficial.
- Indonesian in the game. All 20,309 strings are translated and
  audited, and load straight from the app at PLAY — no ISO extract,
  no string.pac repack — so Indonesian works from a disc image too.
  The launcher follows the LANGUAGE setting as well.
- An Android launcher of its own: pick the game file, install DLC,
  import and export saves as zip, check for updates from the GitHub
  releases, and pick a custom Vulkan driver pack (Turnip for Adreno,
  MaliSX2 and PanVK for Mali, and more) from the driver feed.
- Touch controls. The full Xbox 360 pad drawn over the game — sticks,
  d-pad, triggers, bumpers, face buttons, VIEW and START — with an
  editable layout, and every control wired to a real input.
- An in-game settings panel (GRAPHICS, DRIVER, LANGUAGE, CONTROLS,
  PERFORMANCE) in the game's own black, red and gold style, opened
  from the gear button while the game keeps running behind it.
- A performance overlay (FPS HUD) fed by the present hook, with an
  FPS lock and performance presets.
- A mod system. The launcher MODS page installs songs, logos, videos,
  DLC and superstars by moving the picked files, not copying them, and
  the game reads texture packs itself.
- A shader seed. The game's shaders are converted once on the PC and
  shipped preconverted in the APK, so the game can draw without a
  shader compiler — there is none on a phone.
