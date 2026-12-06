// Host-test stub for <SDL3/SDL.h> (tools/test_music_player.cpp only).
// The audio calls are no-ops that report success: the host test proves
// the lookup, the slot table, the WAV headers and the stop filter —
// never real playback, which needs a phone. The stream functions
// return a non-null dummy stream and report an empty queue, so the
// worker feeds a song straight through to its end in one pass.
#pragma once

#include <cstdint>

using SDL_AudioDeviceID = uint32_t;
using SDL_AudioFormat = uint16_t;

inline constexpr SDL_AudioFormat SDL_AUDIO_S16 = 0x8010;
inline constexpr uint32_t SDL_INIT_AUDIO = 0x00000010u;
inline constexpr SDL_AudioDeviceID SDL_AUDIO_DEVICE_DEFAULT_PLAYBACK = 0xFFFFFFFFu;

struct SDL_AudioStream {
  int dummy = 0;
};
struct SDL_AudioSpec {
  SDL_AudioFormat format = 0;
  int channels = 0;
  int freq = 0;
};
using SDL_AudioStreamCallback = void (*)(void*, SDL_AudioStream*, int, int);

inline bool SDL_InitSubSystem(uint32_t /*flags*/) { return true; }
inline SDL_AudioStream* SDL_OpenAudioDeviceStream(SDL_AudioDeviceID /*devid*/,
                                                  const SDL_AudioSpec* /*spec*/,
                                                  SDL_AudioStreamCallback /*cb*/,
                                                  void* /*userdata*/) {
  static SDL_AudioStream stream;
  return &stream;
}
inline bool SDL_SetAudioStreamGain(SDL_AudioStream* /*stream*/, float /*gain*/) { return true; }
inline bool SDL_PutAudioStreamData(SDL_AudioStream* /*stream*/, const void* /*buf*/, int /*len*/) {
  return true;
}
inline int SDL_GetAudioStreamQueued(SDL_AudioStream* /*stream*/) { return 0; }
inline int SDL_GetAudioStreamAvailable(SDL_AudioStream* /*stream*/) { return 0; }
inline bool SDL_FlushAudioStream(SDL_AudioStream* /*stream*/) { return true; }
inline bool SDL_ResumeAudioStreamDevice(SDL_AudioStream* /*stream*/) { return true; }
inline void SDL_DestroyAudioStream(SDL_AudioStream* /*stream*/) {}
inline const char* SDL_GetError() { return "stub SDL3 (host test)"; }
