#!/usr/bin/env python3
"""Static verify for the 38 round-53 preflight functions in the WWE 2K17 TU 1.04 image.

    python3 tools/match_preflight_tu_2k17.py [IMAGE] [verify] [--out FILE]

Round 56. The 38 host-referenced addresses in config/functions.toml
(section "Round 53 preflight") are disc-image addresses; the TU 1.04
image is a rebuild, so every one was re-hunted in TU by the round-46
method (function-body signatures: instruction order, constants,
lis/addi patterns, enclosing-function cross-check) -- see
work/2K17-CHEAT-HUNT-56-PREFLIGHT.md for the hunt evidence behind
each address. This tool locks the map: per entry it verifies
signature fragments at the TU address and the .pdata status
(enclosing start + offset, START/INTERIOR/GAP).

Findings the map carries (see the report for detail):
  * 38/38 found; 0 NOT FOUND. All 38 are covered by a .pdata entry;
    37 are INTERIOR and 1 (CreatePixelShader) is a .pdata START in TU.
  * All 38 have 0 direct bl/b callers in TU, as on disc -- they are
    reached through vtables / dispatch, like the round-53 preflight
    found for the disc image.
  * The D3D vertex-transform code exists twice in TU: a second copy
    of the same template functions sits at 0x82c1.... (e.g. the
    BeginVertices twin at 0x82c1f7e0). The map lists the 0x82be....
    copy, which carries the disc twin-discriminator words (the
    mr r10,r21 / mr r10,r27 pair at +0x374/+0x390 of the enclosing
    function) and sits at the same shift as its neighbours
    (Swap/Clear +0x37b18). The twin is documented in the report,
    not silently dropped.
  * TU merged some .pdata functions the disc kept separate: Resolve
    sits +0x28 into the function starting at CreatePixelShader,
    SetVertexDeclaration + CreateVertexDeclaration share one
    enclosing function (0x82be3508), and End/BeginVertices +
    CreateVertexShader share another (0x82be3b98).

Reads the image only; writes nothing except the optional report file.
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import match_cheats_2k17 as m  # noqa: E402
from xex_dis_2k17 import Image  # noqa: E402

disas_linear = m.disas_linear

# ---------------------------------------------------------------------------
# verify: the proven round-56 TU matches. Each entry is
#   (name, disc_pe, tu_pe, [(offset, mnemonic, op_str fragment), ...])
# or, when the fragments reach past 0x200,
#   (name, disc_pe, tu_pe, [(offset, mnemonic, op_str fragment), ...], nbytes)
# All fragments must appear in the disassembly starting at tu_pe. Run:
#   python3 tools/match_preflight_tu_2k17.py IMAGE verify
# ---------------------------------------------------------------------------
VERIFY_TU = [
    ('ZlibDecompress', 0x82b4a208, 0x82b821f0, [(0x0, 'lwz', 'r12, -8(r1)'), (0x30, 'lwz', 'r10, 0xc(r10)'), (0x5c, 'slwi', 'r10, r7, 2'), (0x84, 'rotlwi', 'r7, r9, 6'), (0xb8, 'slwi', 'r9, r10, 2'), (0xe4, 'lwz', 'r8, 4(r4)')]),
    ('GetMenuItemDesc', 0x827ade28, 0x827d5bf8, [(0x4, 'addi', 'r28, r31, -0x2c'), (0x3c, 'mr', 'r3, r29'), (0x70, 'mr', 'r3, r29'), (0xa0, 'mr', 'r3, r31'), (0xc8, 'addi', 'r3, r3, -0x2c'), (0xf0, 'stwu', 'r1, -0xc0(r1)')]),
    ('CheckMenuItemVisible', 0x827af0a0, 0x827d6e70, [(0x0, 'lwz', 'r29, 0x10c(r31)'), (0x28, 'mr', 'r3, r31'), (0x5c, 'li', 'r4, 0x4d'), (0x8c, 'mr', 'r3, r30'), (0xb4, 'cmplwi', 'cr6, r3, 0'), (0xdc, 'lhz', 'r10, 0x36(r30)')]),
    ('ResolveMenuAction', 0x827af8a0, 0x827d7670, [(0x0, 'ori', 'r9, r24, 0x7c0'), (0x34, 'stwx', 'r30, r31, r8'), (0x64, 'ori', 'r10, r16, 0x7e0'), (0x84, 'li', 'r29, 3'), (0xa8, 'addi', 'r28, r28, 0x220'), (0xfc, 'ori', 'r8, r8, 0x107c')]),
    ('ConfirmCheckAndPopup', 0x827afb80, 0x827d7950, [(0x4, 'cmplwi', 'cr6, r3, 0'), (0x40, 'mr', 'r3, r30'), (0x70, 'cmpwi', 'cr6, r11, 0'), (0xa0, 'lwzx', 'r6, r11, r10'), (0xc4, 'cmpwi', 'cr6, r9, 0'), (0xec, 'lwz', 'r4, 0x10c(r31)')]),
    ('InitDialogReq', 0x8287c738, 0x828b2c20, [(0x4, 'mr', 'r30, r3'), (0x30, 'lhz', 'r26, 0x1a(r3)'), (0x54, 'stw', 'r27, 0x50(r1)'), (0x7c, 'lwz', 'r11, 0xc(r31)'), (0xac, 'li', 'r5, 0xe'), (0xe0, 'cmplwi', 'r3, 0')]),
    ('ShowDialog', 0x8287cfc8, 0x828b34b0, [(0x4, 'li', 'r25, 0'), (0x38, 'li', 'r5, 0xbb4'), (0x68, 'cmpwi', 'cr6, r11, 0x64'), (0x98, 'addi', 'r3, r1, 0x60'), (0xcc, 'li', 'r4, 0'), (0xf4, 'addi', 'r27, r1, 0x60')]),
    ('EnsureDialogManager', 0x8287ed20, 0x828b5240, [(0x4, 'lwz', 'r11, 0x20(r3)'), (0x3c, 'mr', 'r3, r11'), (0x60, 'mtctr', 'r11'), (0x80, 'stw', 'r27, 0x340(r31)'), (0xb0, 'cmpwi', 'cr6, r11, 0'), (0xe8, 'lwz', 'r11, 0x18(r3)')]),
    ('PollDialogResult', 0x8287e1d0, 0x828b46b8, [(0x0, 'bctrl', ''), (0x24, 'bctrl', ''), (0x48, 'std', 'r31, -0x10(r1)'), (0x7c, 'mr', 'r3, r31'), (0xac, 'cmpwi', 'cr6, r11, 0'), (0xd8, 'ld', 'r31, -0x10(r1)')]),
    ('DialogUpdate', 0x8287e2b8, 0x828b47a0, [(0x0, 'std', 'r31, -0x10(r1)'), (0x30, 'lwz', 'r11, 0x88(r11)'), (0x50, 'mflr', 'r12'), (0x78, 'li', 'r11, 0'), (0xb4, 'lwz', 'r4, 0(r10)'), (0xe4, 'lwz', 'r11, 0xc(r11)')]),
    ('GetDialogResult', 0x8287db48, 0x828b4030, [(0x0, 'stw', 'r10, 0x340(r11)'), (0x28, 'cmpwi', 'cr6, r11, 0'), (0x54, 'stw', 'r12, -8(r1)'), (0x84, 'or.', 'r31, r3, r3'), (0xb4, 'mr', 'r3, r31'), (0xf0, 'ld', 'r30, -0x18(r1)')]),
    ('ResetDialog', 0x8287c790, 0x828b2c78, [(0x0, 'li', 'r5, 0xe'), (0x28, 'li', 'r30, 0'), (0x5c, 'lwz', 'r3, 0x50(r1)'), (0x90, 'li', 'r10, 8'), (0xb4, 'mr', 'r3, r27'), (0xec, 'li', 'r5, 0x24')]),
    ('IsStoryPlayed', 0x82a59590, 0x82a91448, [(0x4, 'cmpwi', 'cr6, r3, 0'), (0x38, 'mr', 'r4, r29'), (0x68, 'rlwinm', 'r10, r11, 0x1a, 0x1f, 0x1f'), (0x98, 'mr', 'r4, r30'), (0xcc, 'li', 'r4, 0xb'), (0xf8, 'stw', 'r3, 0xc(r28)')]),
    ('story+2', 0x82a595f0, 0x82a914a8, [(0x4, 'lbz', 'r11, 0xb3(r11)'), (0x34, 'li', 'r5, 3'), (0x68, 'li', 'r5, 0'), (0x90, 'mr', 'r3, r31'), (0xb8, 'cmplwi', 'cr6, r10, 0xa'), (0xe8, 'mr', 'r3, r27')]),
    ('story+3', 0x82a596d8, 0x82a91590, [(0x0, 'mr', 'r3, r27'), (0x24, 'stb', 'r22, 0x3461(r31)'), (0x4c, 'lwz', 'r10, 0x1c(r28)'), (0x80, 'mr', 'r26, r3'), (0xb4, 'clrlwi', 'r11, r3, 0x18'), (0xdc, 'cmpwi', 'cr6, r3, 0')]),
    ('framerate30', 0x82a94aa8, 0x82acca58, [(0x0, 'lwz', 'r9, 0x170(r1)'), (0x28, 'addi', 'r5, r1, 0x90'), (0x54, 'cmpwi', 'cr6, r11, 2'), (0x98, 'lwz', 'r11, 0(r5)'), (0xc4, 'lwz', 'r11, 4(r30)'), (0xe8, 'stw', 'r10, 0x470(r1)')]),
    ('framerate60', 0x82a94b48, 0x82accaf8, [(0x0, 'cmpw', 'cr6, r11, r10'), (0x34, 'addi', 'r3, r1, 0x460'), (0x58, 'add', 'r4, r31, r11'), (0x84, 'cmplwi', 'cr6, r4, 0xffff'), (0xc0, 'clrlwi', 'r6, r6, 0x10'), (0xf0, 'cmpwi', 'cr6, r11, 2')]),
    ('shadowPass', 0x82acf100, 0x82b06fb8, [(0x0, 'li', 'r4, 0'), (0x34, 'stw', 'r11, 0x20(r3)'), (0x60, 'stw', 'r29, 0x20(r3)'), (0x8c, 'addic.', 'r11, r9, 1'), (0xb8, 'bctrl', ''), (0xec, 'mr', 'r31, r3')]),
    ('inflateStep', 0x82b5d9b8, 0x82b95908, [(0x0, 'cmplwi', 'cr6, r11, 0x31'), (0x34, 'slwi', 'r11, r11, 0'), (0x64, 'rlwinm.', 'r11, r8, 0x1c, 0x15, 0x1f'), (0xa4, 'li', 'r11, 0'), (0xcc, 'slwi', 'r9, r9, 0xb'), (0xf8, 'slwi', 'r9, r9, 1')]),
    ('ringPoll', 0x82bb0c18, 0x82be8730, [(0x4, 'lbz', 'r10, 2(r11)'), (0x28, 'lfd', 'f12, 0x58(r1)'), (0x4c, 'fcfid', 'f12, f12'), (0x78, 'subf', 'r4, r11, r6'), (0xa8, 'blr', ''), (0xd0, 'mullw', 'r11, r8, r5')]),
    ('VB_Unlock', 0x82ba5c10, 0x82bdddf8, [(0x0, 'lwz', 'r11, 0(r3)'), (0x20, 'lwz', 'r11, 0(r3)'), (0x44, 'lwz', 'r9, 0x70(r11)'), (0x80, 'stwu', 'r1, -0xa0(r1)'), (0xac, 'lwz', 'r10, 0x68(r6)'), (0xd4, 'lwz', 'r9, 0x70(r6)')]),
    ('IB_Unlock', 0x82ba6dc0, 0x82bdefa8, [(0x0, 'fmuls', 'f8, f7, f11'), (0x20, 'stfs', 'f13, 8(r10)'), (0x44, 'lwz', 'r3, 4(r31)'), (0x64, 'lwz', 'r11, 4(r31)'), (0x9c, 'mr', 'r3, r19'), (0xe8, 'addi', 'r12, r1, -0x98')]),
    ('SetTexture', 0x82ba8e58, 0x82be1020, [(0x0, 'lwz', 'r7, 8(r11)'), (0x30, 'subfe', 'r11, r11, r11'), (0x64, 'and', 'r5, r11, r10'), (0x94, 'subf', 'r10, r10, r21'), (0xbc, 'lwz', 'r6, 0x9c(r1)'), (0xe4, 'stw', 'r7, 0x18(r29)')]),
    ('Resolve', 0x82baab70, 0x82be2688, [(0x0, 'stfd', 'f5, 0x58(r1)'), (0x30, 'lfd', 'f2, 0x70(r1)'), (0x5c, 'fmuls', 'f8, f8, f0'), (0x88, 'fmul', 'f5, f8, f10'), (0xb4, 'addi', 'r7, r11, 0x10'), (0xe0, 'stfs', 'f8, 0x14(r11)')]),
    ('SetPixelShader', 0x82bab998, 0x82be34b0, [(0x0, 'addi', 'r12, r1, -0x48'), (0x34, 'mr', 'r27, r6'), (0x64, 'mr', 'r27, r3'), (0x84, 'lwz', 'r6, 0x20(r31)'), (0xac, 'fmr', 'f29, f31'), (0xd0, 'li', 'r30, 1')]),
    ('SetVertexShader', 0x82babba0, 0x82be2258, [(0x0, 'frsp', 'f3, f3'), (0x30, 'fsubs', 'f7, f7, f4'), (0x60, 'lfs', 'f3, 0x10(r10)'), (0x90, 'lwz', 'r10, 0x5c(r31)'), (0xc0, 'stfs', 'f4, 0x14(r10)'), (0xf0, 'addi', 'r7, r10, 0x18')]),
    ('SetVertexDeclaration', 0x82babdb8, 0x82be38d0, [(0x4, 'li', 'r10, 0xf'), (0x34, 'slwi', 'r10, r10, 4'), (0x5c, 'addi', 'r1, r1, 0xf0'), (0x90, 'mr', 'r27, r6'), (0xc4, 'lwz', 'r11, 0x68(r31)'), (0xe8, 'mullw', 'r9, r9, r4')]),
    ('CreateVertexDeclaration', 0x82babec0, 0x82be39d8, [(0x0, 'add', 'r28, r10, r6'), (0x30, 'mr', 'r4, r27'), (0x58, 'slwi', 'r6, r11, 4'), (0xa8, 'lwz', 'r9, 0x5c(r31)'), (0xcc, 'extsw', 'r8, r9'), (0xec, 'addi', 'r8, r11, 0x1c')]),
    ('CreatePixelShader', 0x82bac1d0, 0x82be2660, [(0x0, 'fmuls', 'f7, f7, f6'), (0x2c, 'lwz', 'r4, 0x54(r1)'), (0x5c, 'fcfid', 'f5, f5'), (0x88, 'fsubs', 'f7, f7, f5'), (0xb4, 'fmuls', 'f9, f9, f0'), (0xe0, 'lwz', 'r11, 0x5c(r31)')]),
    ('CreateVertexShader', 0x82bac3b8, 0x82be3ed0, [(0x4, 'cmpwi', 'cr6, r6, 0xf'), (0x30, 'or', 'r11, r11, r6'), (0x60, 'mflr', 'r12'), (0x90, 'mr', 'r4, r6'), (0xc0, 'addi', 'r9, r11, -1'), (0xe4, 'clrlwi', 'r8, r29, 0x1e')]),
    ('EndVertices', 0x82bac4f8, 0x82be4010, [(0x0, 'mr', 'r3, r31'), (0x5c, 'slwi', 'r11, r29, 4'), (0x88, 'rlwinm', 'r7, r26, 2, 0x1c, 0x1d'), (0xa8, 'fadds', 'f6, f6, f28'), (0xc8, 'fadds', 'f26, f7, f2'), (0xe8, 'stfd', 'f1, 0x58(r1)'), (0x36c, 'or', 'r10, r10, r5'), (0x388, 'or', 'r10, r10, r3')], 0x400),
    ('BeginVertices', 0x82bac508, 0x82be4020, [(0x0, 'cmplwi', 'r11, 0'), (0x8, 'add', 'r10, r30, r29'), (0xc, 'lis', 'r7, -0x7df8'), (0x10, 'slwi', 'r8, r10, 4'), (0x14, 'lis', 'r10, -0x7e00'), (0x18, 'lis', 'r6, -0x7dfe'), (0x35c, 'or', 'r10, r10, r5'), (0x378, 'or', 'r10, r10, r3')], 0x400),
    ('DrawIndexedVertices', 0x82bac9c8, 0x82be2180, [(0x4, 'slwi', 'r25, r30, 2'), (0x40, 'cmplwi', 'cr6, r6, 0'), (0x6c, 'fmuls', 'f6, f6, f5'), (0x98, 'stfd', 'f3, 0x58(r1)'), (0xc8, 'std', 'r28, 0x70(r1)'), (0xf4, 'std', 'r28, 0x80(r1)')]),
    ('SetScissorRect', 0x82baf3f0, 0x82be6c78, [(0x0, 'mr', 'r10, r6'), (0x38, 'cmpwi', 'cr6, r10, -0x7f'), (0x68, 'add', 'r9, r30, r9'), (0x9c, 'stfd', 'f31, -0x48(r1)'), (0xc8, 'mr', 'r25, r3'), (0xf4, 'lwz', 'r10, 0x60(r31)')]),
    ('SetRenderTarget', 0x82bafe68, 0x82be22d0, [(0x0, 'add', 'r10, r9, r10'), (0x2c, 'stfs', 'f4, 0x14(r10)'), (0x58, 'fmul', 'f8, f8, f10'), (0x84, 'fmadds', 'f8, f9, f12, f8'), (0xb0, 'frsp', 'f8, f8'), (0xdc, 'lwz', 'r10, 0x5c(r31)')]),
    ('SetDepthStencilSurface', 0x82bb01f8, 0x82be7d10, [(0x0, 'mflr', 'r12'), (0x30, 'lwz', 'r11, 0x60(r31)'), (0x54, 'add', 'r11, r11, r10'), (0x88, 'mflr', 'r12'), (0xb8, 'lwz', 'r11, 0x60(r31)'), (0xdc, 'add', 'r10, r11, r10')]),
    ('Swap', 0x82bb2488, 0x82be9fa0, [(0x0, 'subf', 'r4, r11, r6'), (0x38, 'mflr', 'r12'), (0x64, 'add', 'r11, r11, r9'), (0x98, 'ldu', 'r11, 8(r5)'), (0xc0, 'cntlzw', 'r7, r7'), (0xe8, 'clrlwi', 'r7, r30, 0x10')]),
    ('Clear', 0x82bb3f80, 0x82beba98, [(0x0, 'mr', 'r27, r6'), (0x38, 'rlwinm', 'r10, r26, 0, 0, 0x1d'), (0x68, 'mullw', 'r9, r9, r8'), (0x90, 'mr', 'r30, r11'), (0xbc, 'addi', 'r29, r29, 0x100'), (0xe8, 'add', 'r10, r10, r11')]),
]


# (name, tu_pe, enclosing .pdata start, offset, status) -- status is
# START when tu_pe is the enclosing start itself, else INTERIOR.
# GAP would mean no .pdata entry covers the address; none occurs here.
PDATA_TU = [
    ('ZlibDecompress', 0x82b821f0, 0x82b821d0, 0x20, 'INTERIOR'),
    ('GetMenuItemDesc', 0x827d5bf8, 0x827d58d0, 0x328, 'INTERIOR'),
    ('CheckMenuItemVisible', 0x827d6e70, 0x827d6e58, 0x18, 'INTERIOR'),
    ('ResolveMenuAction', 0x827d7670, 0x827d7608, 0x68, 'INTERIOR'),
    ('ConfirmCheckAndPopup', 0x827d7950, 0x827d7830, 0x120, 'INTERIOR'),
    ('InitDialogReq', 0x828b2c20, 0x828b2be0, 0x40, 'INTERIOR'),
    ('ShowDialog', 0x828b34b0, 0x828b3480, 0x30, 'INTERIOR'),
    ('EnsureDialogManager', 0x828b5240, 0x828b51a8, 0x98, 'INTERIOR'),
    ('PollDialogResult', 0x828b46b8, 0x828b4668, 0x50, 'INTERIOR'),
    ('DialogUpdate', 0x828b47a0, 0x828b4758, 0x48, 'INTERIOR'),
    ('GetDialogResult', 0x828b4030, 0x828b3ff0, 0x40, 'INTERIOR'),
    ('ResetDialog', 0x828b2c78, 0x828b2be0, 0x98, 'INTERIOR'),
    ('IsStoryPlayed', 0x82a91448, 0x82a913f8, 0x50, 'INTERIOR'),
    ('story+2', 0x82a914a8, 0x82a913f8, 0xb0, 'INTERIOR'),
    ('story+3', 0x82a91590, 0x82a913f8, 0x198, 'INTERIOR'),
    ('framerate30', 0x82acca58, 0x82acc580, 0x4d8, 'INTERIOR'),
    ('framerate60', 0x82accaf8, 0x82acc580, 0x578, 'INTERIOR'),
    ('shadowPass', 0x82b06fb8, 0x82b06f38, 0x80, 'INTERIOR'),
    ('inflateStep', 0x82b95908, 0x82b95850, 0xb8, 'INTERIOR'),
    ('ringPoll', 0x82be8730, 0x82be86d8, 0x58, 'INTERIOR'),
    ('VB_Unlock', 0x82bdddf8, 0x82bddd78, 0x80, 'INTERIOR'),
    ('IB_Unlock', 0x82bdefa8, 0x82bdea60, 0x548, 'INTERIOR'),
    ('SetTexture', 0x82be1020, 0x82be0f90, 0x90, 'INTERIOR'),
    ('Resolve', 0x82be2688, 0x82be2660, 0x28, 'INTERIOR'),
    ('SetPixelShader', 0x82be34b0, 0x82be3378, 0x138, 'INTERIOR'),
    ('SetVertexShader', 0x82be2258, 0x82be2128, 0x130, 'INTERIOR'),
    ('SetVertexDeclaration', 0x82be38d0, 0x82be3508, 0x3c8, 'INTERIOR'),
    ('CreateVertexDeclaration', 0x82be39d8, 0x82be3508, 0x4d0, 'INTERIOR'),
    ('CreatePixelShader', 0x82be2660, 0x82be2660, 0x0, 'START'),
    ('CreateVertexShader', 0x82be3ed0, 0x82be3b98, 0x338, 'INTERIOR'),
    ('EndVertices', 0x82be4010, 0x82be3b98, 0x478, 'INTERIOR'),
    ('BeginVertices', 0x82be4020, 0x82be3b98, 0x488, 'INTERIOR'),
    ('DrawIndexedVertices', 0x82be2180, 0x82be2128, 0x58, 'INTERIOR'),
    ('SetScissorRect', 0x82be6c78, 0x82be6be8, 0x90, 'INTERIOR'),
    ('SetRenderTarget', 0x82be22d0, 0x82be22a8, 0x28, 'INTERIOR'),
    ('SetDepthStencilSurface', 0x82be7d10, 0x82be7af8, 0x218, 'INTERIOR'),
    ('Swap', 0x82be9fa0, 0x82be9f78, 0x28, 'INTERIOR'),
    ('Clear', 0x82beba98, 0x82beb9a0, 0xf8, 'INTERIOR'),
]


def run_verify(img):
    """Check every VERIFY_TU entry and its .pdata status.

    Returns (passed, failed, lines)."""
    passed, failed, lines = [], [], []
    pdata = {name: (start, off, status)
             for name, _va, start, off, status in PDATA_TU}
    for entry in VERIFY_TU:
        name, disc_va, va, frags = entry[0], entry[1], entry[2], entry[3]
        nbytes = entry[4] if len(entry) > 4 else 0x200
        got = disas_linear(img, va, nbytes)
        missing = []
        for off, mn, frag in frags:
            mm, o = got.get(off, (None, None))
            if mm != mn or (o is not None and frag not in o):
                missing.append((off, mn, frag, mm, o))
        func = img.func_of(va)
        start, size = func if func else (None, None)
        want_start, want_off, want_status = pdata[name]
        pdata_ok = (start == want_start and va - start == want_off
                    and (("START" if va == start else "INTERIOR")
                         == want_status))
        if missing or not pdata_ok:
            failed.append(name)
            lines.append("FAIL %-24s disc %#x -> TU %#x"
                         % (name, disc_va, va))
            for off, mn, frag, mm, o in missing:
                lines.append("     +%#x want %s %s, got %s %s"
                             % (off, mn, frag, mm, o))
            if not pdata_ok:
                lines.append("     .pdata got start %#x off %#x, want %#x %#x %s"
                             % (start, va - start if start is not None else -1,
                                want_start, want_off, want_status))
        else:
            passed.append(name)
            lines.append("PASS %-24s disc %#x -> TU %#x (%s +0x%x)"
                         % (name, disc_va, va, want_status, want_off))
    return passed, failed, lines


def main(argv):
    image_path = argv[1] if len(argv) > 1 else os.path.join(
        os.path.dirname(HERE), "out", "wwe2k17_tu_unpacked.bin")
    out_path = None
    if "--out" in argv:
        out_path = argv[argv.index("--out") + 1]
    img = Image(image_path)
    if len(argv) > 2 and argv[2] == "verify":
        passed, failed, lines = run_verify(img)
        lines.append("verify: %d passed, %d failed"
                     % (len(passed), len(failed)))
        text = "\n".join(lines) + "\n"
        if out_path:
            with open(out_path, "w") as fh:
                fh.write(text)
        sys.stdout.write(text)
        return 1 if failed else 0

    lines = ["# Preflight map -- WWE 2K17 TU 1.04 image",
             "image: %s" % image_path,
             ".text: %#x..%#x (%d functions)"
             % (img.text_va, img.text_va + img.text_size, len(img.funcs)),
             ""]
    for name, disc_va, va, _frags, *_rest in VERIFY_TU:
        func = img.func_of(va)
        start, size = func if func else (None, None)
        bl = img.scan_branch_to(va, link=True)
        b = img.scan_branch_to(va, link=False)
        lines.append("%-24s disc %#x -> TU %#x  %s +0x%x size 0x%x  bl=%d b=%d"
                     % (name, disc_va, va,
                        "START" if va == start else "INTERIOR",
                        va - start, size, len(bl), len(b)))
    text = "\n".join(lines) + "\n"
    if out_path:
        with open(out_path, "w") as fh:
            fh.write(text)
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
