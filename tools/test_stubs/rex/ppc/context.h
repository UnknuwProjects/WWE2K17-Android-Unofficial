// Host-test stub for <rex/ppc/context.h> (tools/test_music_player.cpp only).
// Models the real PPCContext's register file: every general-purpose
// register as a .u32 field, as the hooks read them (r3-r7 in the
// formatter hook, r29/r31 in the stop-dispatcher hook).
#pragma once

#include <cstdint>

namespace rex {

struct PPCContext {
  struct Reg {
    uint32_t u32 = 0;
  };
  Reg r0, r1, r2, r3, r4, r5, r6, r7, r8, r9, r10, r11, r12, r13, r14, r15;
  Reg r16, r17, r18, r19, r20, r21, r22, r23, r24, r25, r26, r27, r28, r29, r30, r31;
};

}  // namespace rex
