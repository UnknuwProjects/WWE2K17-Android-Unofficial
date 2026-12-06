// Host-test stub for <rex/logging.h> (tools/test_music_player.cpp only).
// The test asserts behaviour, not log lines, so the log macros are
// no-ops. (The real SDK formats the {} placeholders with fmt.)
#pragma once

#define REXLOG_INFO(...) (void)0
#define REXLOG_WARN(...) (void)0
