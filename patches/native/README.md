# Patches for native-deps (the native renderer's dependencies)

`native-deps/` is not in Git (`.gitignore`). It holds:

- `plume/`: plume at e0c8871 ("add R11G11B10_FLOAT and D24_UNORM_S8_UINT render formats", the commit WWE '12 PC pins)
  with `plume.patch`: WWE '12 PC's plume changes (D3D11 backend from the SvR 2011 PC port, D3D12 fixes, render formats)
  merged with WWE 2K15 / 2K16 PC's Vulkan pipeline cache (`setVulkanPipelineCacheDirectory`).
- `reblue-XenosRecomp/`: re:Blue's XenosRecomp fork at 339af41 with `reblue-xenosrecomp.patch` (WWE '12 PC's
  REBLUE_RECOMP changes, including SVR_DXIL_DEPTH_FLIP for the D3D12 / D3D11 builds). Its `thirdparty/` submodules
  must be complete (zstd's `build/cmake` is needed to build the command-line tool used by `tools/dump_shaders.ps1`).

On this PC they were copied from WWE 2K16 PC's and WWE '12 PC's own `native-deps` / `recomp` folders (2026-11-13).

CI fetches them instead: the workflow's Fetch native-deps step clones
https://github.com/zolaware/plume (pinned commit
`e0c8871b930dc1a6544bf457f2348c456b9d7e13`) and
https://github.com/hedge-dev/XenosRecomp (pinned commit
`339af41df2c23dbe3256c1c377716b81a0e0fe6b`), checks out each pinned commit,
updates the thirdparty submodules, and applies the patch in this folder.
Neither pin is a branch tip, and 339af41 is not an ancestor of the fork's
main, so the step fetches each commit by its full SHA. The cache key hashes
this folder and the workflow file, so a changed patch or pin re-fetches.
