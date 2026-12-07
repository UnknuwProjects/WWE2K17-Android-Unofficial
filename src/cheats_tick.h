// wwe2k17 - the CHEATS tab's tick + the Auto Reverse probe (round 59).
//
// The two infinite cheats ride the game's own momentum tick, and Auto
// Reverse is a probe only in this round -- it never forces a return.
//
// How the tick works (all addresses TU 1.04, work/2K17-CHEAT-HUNT-55.md):
// the momentum update function is sub_82557CE8 (TU flat) / TU PE
// 0x825650E8 / TU flat 0x82557CE8. It takes the match object in r3 (the
// X object), is called once per update from 0x82566A94 inside the
// match-update function 0x825664D8 (TU PE), and does four timers -1 per
// call plus the stock/meter writes -- everything a per-frame tick should
// do. Its caller chain goes one level shallower and stops at runtime
// dispatch (0x825664D8 has exactly 5 direct bl callers, all vtable
// methods), so per-frame cadence on the game thread is NOT proven
// statically: the probe below (wwe2k17_cheat_probe) counts invocations
// so the first phone run proves it. The hook always calls the original
// first, then tops up after it -- the game's own update runs, then the
// cheat refills, so the refill wins for the frame.
//
// How the setters are called: the stock setter (TU flat 0x82553B18,
// symbol sub_82553B18) and the meter setter (TU flat 0x82553D60,
// symbol sub_82553D60) both take r3 = the X object itself -- the same
// object the tick receives in ctx.r3 -- and r4 = the stock count /
// f1 = the meter fraction. They do their own validation, role gating
// and worker-vs-direct resolution internally (read from the TU image,
// round 59): cap-clamp the stock to [0, 3], validator first, then the
// worker path when role [comp+0x1020] == 3, else the direct field
// ([comp+0x7E4] stock, [X+0x4C] meter). The tick therefore never
// resolves the CHP data object itself; it passes ctx.r3 straight
// through. The stock increment (TU flat 0x82556910) is NOT called:
// setter(3) sets full stock idempotently in one call, and the
// increment only adds one at a time. Its config entry stays for the
// game itself.
//
// The seat rule (what the tick checks before calling a setter):
//   comp = [X+0x20] must be non-null;
//   role [comp+0x1020] == 3 (TU; disc was 0xFB0) -- the game's own gate
//     for the stock/meter family, read from the setters themselves;
//   latch [X+0x50] == 0 -- the game's own "just reset, don't grant
//     stock yet" guard (round 48: it is a reset latch, not a team gate);
//   team refusal: another non-null entry in the first 6 slots of the
//     character table (TU PE 0x83526120, 9 slots x 4 bytes) with the
//     same index [comp+0x5FC] shares one CHP entry, so the seat is
//     skipped -- team matches refuse both infinites. The
//     game's own teammate search adds a type-0x16F check; the index
//     alone already means one shared CHP entry, so the refusal does
//     not need it.
//
// What is NOT proven, stated plainly:
// - The human-vs-CPU flag. No flag was found (round 59: role writers,
//   [comp+0xF8C] stores, singleton writers all exhausted). The tick
//   therefore tops up EVERY role-3 seat the game ticks -- a CPU
//   wrestler's meter fills too. The probe logs each seat's fields
//   (slot, role, index, [comp+0xF8C], bitset [comp+0x54], [X+0x88])
//   when first seen, so the phone run can name the flag; the panel
//   says so in one line. Do not ship a "player only" claim until P2
//   proves it.
// - The in-match gate. There is no separate gate: the tick IS the
//   gate -- it only fires when the game updates momentum. The probe
//   shows whether it fires outside a match; if it does, a gate round
//   follows. Sequence tests A/B and the singleton flag-byte writers
//   were not found (round 55/59).
// - The tick's CONFIG sealing. The tick is INTERIOR +0x110 into flat
//   entry 0x82557BD8 (size 0x248), and its body ends at flat
//   0x82557EE8 -- 0xC8 past the entry's end. Interior entries seal
//   at link time when their bodies fit the entry; this spanning
//   shape is unproven until the first codegen run (same caveat class
//   as the round-58 music formatter). If the link fails on
//   __imp__sub_82557CE8, that shape is the first suspect.
// - Role-setup and the sequence tests: not found (round 59), not used.
//
// Auto Reverse (probe only): the interaction test sub_825CC098 (TU PE
// 0x825D9498 / flat 0x825CC098) is hooked and the original is always
// called first. Only when ctx.lr is an executor return (TU PE
// 0x8257030C or 0x82570444 -- the instruction after the bl to the test
// in executor sites 1/2, TU PE 0x825702E0/0x82570418) and the probe
// cvar is on does it log the raw arguments and the result. Nothing is
// forced: forcing the test can start move 1250 in a context the game
// did not expect, and only the phone trace proves the path. There is
// no Auto Reverse toggle, no settings key and no cvar for it until
// the force round.
//
// Cvars (all default false): wwe2k17_cheat_inf_finisher,
// wwe2k17_cheat_inf_signature (the toggles), wwe2k17_cheat_probe
// (tick probe), wwe2k17_cheat_reverse_probe (reversal probe). The
// toggles are the live flags: the launcher passes --wwe2k17_cheat_*
// at start and the panel flips them with SetFlagByName -- there is no
// separate atomics layer, because the cvar is
// already the single source of truth. Nothing changes while both
// toggles are off: the hook returns right after the original call.
//
// Include from exactly one .cpp (src/main.cpp, via src/wwe2k17_app.h):
// the REX_HOOK_RAW lines below register the hooks once.

#pragma once

#include <rex/cvar.h>
#include <rex/hook.h>
#include <rex/logging.h>
#include <rex/ppc.h>
#include <rex/ppc/context.h>

#include "reblue/core/memory_helpers.h"

#include <atomic>
#include <cstdint>
#include <cstring>
#include <initializer_list>
#include <mutex>

REXCVAR_DEFINE_BOOL(wwe2k17_cheat_inf_finisher, false, "WWE2K17",
                    "Infinite Finisher (src/cheats_tick.h): when on, the momentum tick keeps every eligible "
                    "wrestler's finisher stock at the cap of 3, so a finisher is always stored. Off by default.");
REXCVAR_DEFINE_BOOL(wwe2k17_cheat_inf_signature, false, "WWE2K17",
                    "Infinite Signature (src/cheats_tick.h): when on, the momentum tick keeps every eligible "
                    "wrestler's momentum meter at 1.0, so a signature is always ready. Off by default.");
REXCVAR_DEFINE_BOOL(wwe2k17_cheat_probe, false, "WWE2K17",
                    "Cheat tick probe (src/cheats_tick.h): log tick invocations and per-seat decisions, so the "
                    "first phone run proves the tick runs per frame and names the human-vs-CPU flag. Off by default.");
REXCVAR_DEFINE_BOOL(wwe2k17_cheat_reverse_probe, false, "WWE2K17",
                    "Auto Reverse probe (src/cheats_tick.h): log the reversal interaction test's arguments and "
                    "result at the two executor return sites, log-only. Off by default.");

namespace wwe2k17::cheats {

// --- Coordinates (round 56/57 rule, stated at every address) --------
// Code addresses for codegen/config are TU FLAT (TU flat = TU PE -
// 0xD400 for .text); absolute DATA addresses (the character table)
// are guest VAs as encoded in guest instructions = TU PE VAs; field
// offsets are relative and never converted.
inline constexpr uint32_t kCharacterTable = 0x83526120;  // TU PE (guest VA), 9 slots x 4 bytes
inline constexpr int kTableSlots = 9;
inline constexpr int kTeammateScanSlots = 6;  // the game's teammate search scans the first 6
inline constexpr uint32_t kCompOffset = 0x20;     // [X+0x20] = the comp object
inline constexpr uint32_t kRoleOffset = 0x1020;   // [comp+0x1020], TU (disc was 0xFB0)
inline constexpr uint32_t kIndexOffset = 0x5FC;   // [comp+0x5FC] = the CHP index (team = same index)
inline constexpr uint32_t kLatchOffset = 0x50;    // [X+0x50] reset latch (round 48)
inline constexpr uint32_t kStockCap = 3;
inline constexpr double kFullMeter = 1.0;

// The reversal executor return addresses the probe filters on (TU PE
// guest VAs: the instruction after the bl to the test).
inline constexpr uint32_t kExecutorLr1 = 0x8257030C;
inline constexpr uint32_t kExecutorLr2 = 0x82570444;

// Probe counters the panel reads (atomics: the hook runs on the game
// thread, the panel on the UI thread).
struct ProbeStats {
  uint64_t tick_calls = 0;
  uint64_t seats_seen = 0;
  uint64_t finisher_applied = 0;
  uint64_t signature_applied = 0;
  uint64_t reversal_hits = 0;
  int32_t last_reversal_result = -1;
};
inline std::atomic<uint64_t> g_tick_calls{0};
inline std::atomic<uint64_t> g_seats_seen{0};
inline std::atomic<uint64_t> g_finisher_applied{0};
inline std::atomic<uint64_t> g_signature_applied{0};
inline std::atomic<uint64_t> g_reversal_hits{0};
inline std::atomic<int32_t> g_last_reversal_result{-1};

inline ProbeStats Stats() {
  return ProbeStats{g_tick_calls.load(std::memory_order_relaxed),
                    g_seats_seen.load(std::memory_order_relaxed),
                    g_finisher_applied.load(std::memory_order_relaxed),
                    g_signature_applied.load(std::memory_order_relaxed),
                    g_reversal_hits.load(std::memory_order_relaxed),
                    g_last_reversal_result.load(std::memory_order_relaxed)};
}

// --- Calling a game function --------------------------------------
// Save the hook's context, set lr = 0 and the argument registers,
// call the function, read r3 back, restore the context. The caller
// owns the register values; the callee never sees the hook's own.
struct Caller {
  PPCContext& ctx;
  uint8_t* base;
  PPCContext saved;
  Caller(PPCContext& c, uint8_t* b) : ctx(c), base(b), saved(c) {}
  uint32_t Call(void (*fn)(PPCContext&, uint8_t*), std::initializer_list<uint64_t> args) {
    ctx = saved;
    ctx.lr = 0;
    uint64_t* regs[] = {&ctx.r3.u64, &ctx.r4.u64, &ctx.r5.u64, &ctx.r6.u64};
    size_t i = 0;
    for (uint64_t a : args) *regs[i++] = a;
    fn(ctx, base);
    const uint32_t r3 = ctx.r3.u32;
    ctx = saved;
    return r3;
  }
  // A call that also passes a float in f1 (the PowerPC float argument
  // register; the meter setter does `fmr f31,f1`). Same save/restore.
  uint32_t CallF1(void (*fn)(PPCContext&, uint8_t*), std::initializer_list<uint64_t> args,
                  double f1) {
    ctx = saved;
    ctx.lr = 0;
    ctx.f1.f64 = f1;
    uint64_t* regs[] = {&ctx.r3.u64, &ctx.r4.u64, &ctx.r5.u64, &ctx.r6.u64};
    size_t i = 0;
    for (uint64_t a : args) *regs[i++] = a;
    fn(ctx, base);
    const uint32_t r3 = ctx.r3.u32;
    ctx = saved;
    return r3;
  }
};

// --- Per-seat state (game thread only) -------------------------------
// One entry per table slot, keyed by the comp pointer. The read-back
// runs once per seat: if a setter does not stick, the seat is marked
// dead and never called again this match, so a wrong resolution is
// not hammered every frame. The entries clear when the seat's comp
// disappears (a new match) or when both toggles turn off.
struct SeatState {
  uint32_t comp = 0;
  bool stock_verified = false;
  bool meter_verified = false;
  bool stock_dead = false;
  bool meter_dead = false;
  bool saw_role3 = false;  // logged once per seat (the P2 human-flag data)
};
inline SeatState g_seats[kTableSlots];

inline int SlotOf(uint32_t comp) {
  for (int i = 0; i < kTableSlots; ++i) {
    if (bd::mem::load<uint32_t>(kCharacterTable + 4u * uint32_t(i)) == comp) return i;
  }
  return -1;
}

// True when another seat shares this comp's CHP index: one shared CHP
// entry means one team, so the infinites refuse the seat.
inline bool HasTeammate(uint32_t comp, uint32_t index) {
  for (int i = 0; i < kTeammateScanSlots; ++i) {
    const uint32_t other = bd::mem::load<uint32_t>(kCharacterTable + 4u * uint32_t(i));
    if (!other || other == comp) continue;
    if (bd::mem::load<uint32_t>(other + kIndexOffset) == index) return true;
  }
  return false;
}

}  // namespace wwe2k17::cheats

// The game functions the tick calls and reads back. Symbols keep the
// TU FLAT name (round 82 rule: src/ references sub_<TU flat>, the same
// address as the config key); the config entries are the TU flat addresses.
REX_EXTERN(__imp__sub_82557CE8);  // the momentum tick itself (TU flat 0x82557CE8)
REX_EXTERN(__imp__sub_82553B18);  // stock setter (r3 = X, r4 = count; TU flat 0x82553B18)
REX_EXTERN(__imp__sub_82553D60);  // meter setter (r3 = X, f1 = fraction; TU flat 0x82553D60)
REX_EXTERN(__imp__sub_82553AA0);  // stock getter (r3 = X; TU flat 0x82553AA0)
REX_EXTERN(__imp__sub_82553DD8);  // meter-full test (r3 = X, 1 iff meter >= 1.0; TU flat 0x82553DD8)
REX_EXTERN(__imp__sub_825CC098);  // reversal interaction test (TU flat 0x825CC098)

REX_HOOK_RAW(sub_82557CE8) {
  using namespace wwe2k17::cheats;
  __imp__sub_82557CE8(ctx, base);  // the game's own momentum update first, always
  const bool finisher = REXCVAR_GET(wwe2k17_cheat_inf_finisher);
  const bool signature = REXCVAR_GET(wwe2k17_cheat_inf_signature);
  const bool probe = REXCVAR_GET(wwe2k17_cheat_probe);
  if (!finisher && !signature && !probe) return;  // idle: nothing to do, nothing to give back

  g_tick_calls.fetch_add(1, std::memory_order_relaxed);
  const uint32_t x = ctx.r3.u32;  // the tick's X object
  if (!x) return;
  const uint32_t comp = bd::mem::load<uint32_t>(x + kCompOffset);
  if (!comp) return;
  const uint32_t role = bd::mem::load<uint32_t>(comp + kRoleOffset);
  const uint32_t latch = bd::mem::load<uint32_t>(x + kLatchOffset);
  const uint32_t index = bd::mem::load<uint32_t>(comp + kIndexOffset);
  const int slot = SlotOf(comp);
  const bool eligible = (role == 3) && (latch == 0) && !HasTeammate(comp, index);

  // A new wrestler in the slot (a new match) clears the old seat's
  // state first, so the dump below and the read-back below both run
  // for the new comp instead of trusting the old one's flags.
  if (slot >= 0 && g_seats[slot].comp != comp) g_seats[slot] = SeatState{comp};

  // The probe's per-seat dump, once per seat: the fields P2 needs to
  // name the human-vs-CPU flag (no claim yet about which one it is).
  if (probe && slot >= 0 && !g_seats[slot].saw_role3 && role == 3) {
    g_seats[slot].saw_role3 = true;
    g_seats_seen.fetch_add(1, std::memory_order_relaxed);
    REXLOG_INFO(
        "[wwe2k17][cheats] seat slot {} comp 0x{:08X} role {} index {} f8c 0x{:08X} bitset54 0x{:08X} "
        "x88 0x{:08X} latch {}",
        slot, comp, role, index, bd::mem::load<uint32_t>(comp + 0xF8C),
        bd::mem::load<uint32_t>(comp + 0x54), bd::mem::load<uint32_t>(x + 0x88), latch);
  }
  // Cadence: every 600 ticks, so the log's own timestamps give the
  // rate (600 ticks at 60 fps is 10 seconds).
  if (probe && (g_tick_calls.load(std::memory_order_relaxed) % 600 == 0)) {
    REXLOG_INFO("[wwe2k17][cheats] tick #{} (seats seen {}, finisher applied {}, signature applied {})",
                g_tick_calls.load(std::memory_order_relaxed),
                g_seats_seen.load(std::memory_order_relaxed),
                g_finisher_applied.load(std::memory_order_relaxed),
                g_signature_applied.load(std::memory_order_relaxed));
  }
  if (!eligible) return;  // not a role-3 seat, just reset, or a team match: leave the game alone
  if (slot < 0) return;   // the comp is not in the table: nothing to track, nothing to top up

  SeatState& seat = g_seats[slot];
  if (!finisher && !signature) {
    // Both toggles off: forget the dead flags, so the next time a
    // toggle turns on the seat is tried again.
    seat.stock_dead = seat.meter_dead = false;
    return;
  }
  Caller call(ctx, base);
  if (finisher && !seat.stock_dead) {
    call.Call(__imp__sub_82553B18, {x, kStockCap});
    g_finisher_applied.fetch_add(1, std::memory_order_relaxed);
    if (!seat.stock_verified) {
      seat.stock_verified = true;
      if (call.Call(__imp__sub_82553AA0, {x}) != kStockCap) {
        seat.stock_dead = true;  // the setter did not stick: stop calling it for this seat
        REXLOG_WARN("[wwe2k17][cheats] stock setter did not stick for slot {} (comp 0x{:08X})",
                    slot, comp);
      }
    }
  }
  if (signature && !seat.meter_dead) {
    call.CallF1(__imp__sub_82553D60, {x}, kFullMeter);
    g_signature_applied.fetch_add(1, std::memory_order_relaxed);
    if (!seat.meter_verified) {
      seat.meter_verified = true;
      if (call.Call(__imp__sub_82553DD8, {x}) == 0) {
        seat.meter_dead = true;  // the setter did not stick: stop calling it for this seat
        REXLOG_WARN("[wwe2k17][cheats] meter setter did not stick for slot {} (comp 0x{:08X})",
                    slot, comp);
      }
    }
  }
}

REX_HOOK_RAW(sub_825CC098) {
  using namespace wwe2k17::cheats;
  // Captured before the original call: it may clobber them, and the probe logs the arguments.
  const uint32_t a3 = ctx.r3.u32, a4 = ctx.r4.u32, a5 = ctx.r5.u32, a6 = ctx.r6.u32,
                 a7 = ctx.r7.u32;
  const uint32_t lr = ctx.lr;
  __imp__sub_825CC098(ctx, base);  // the game's own test first, always
  const int32_t result = ctx.r3.s32;
  if (!REXCVAR_GET(wwe2k17_cheat_reverse_probe)) return;
  // Liveness (round 63 audit): one line on the first call, whatever the
  // caller, so silence in a log means no reversal happened -- not that
  // the probe is dead, or that every reversal went through another path
  // (log every path that calls the test). The lr-filtered lines below are
  // the actual probe data.
  static std::atomic<bool> g_reversal_probe_live{false};
  if (!g_reversal_probe_live.exchange(true))
    REXLOG_INFO("[wwe2k17][cheats] reversal probe live (first call lr 0x{:08X})", lr);
  if (lr != kExecutorLr1 && lr != kExecutorLr2) return;  // only the executor sites matter
  g_reversal_hits.fetch_add(1, std::memory_order_relaxed);
  g_last_reversal_result.store(result, std::memory_order_relaxed);
  // Logging only is deduplicated on consecutive repeats: the test can
  // fire every frame of a reversal window, and repeats add nothing.
  static std::mutex mutex;
  static uint64_t last_key = 0;
  const uint64_t key = (uint64_t(lr) << 32) | uint64_t(uint32_t(result));
  {
    std::lock_guard<std::mutex> lock(mutex);
    if (key == last_key) return;
    last_key = key;
  }
  REXLOG_INFO("[wwe2k17][cheats] reversal probe lr 0x{:08X} result {} (r3 0x{:08X} r4 0x{:08X} r5 "
              "0x{:08X} r6 0x{:08X} r7 0x{:08X})",
              lr, result, a3, a4, a5, a6, a7);
}
