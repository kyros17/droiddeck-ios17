// Arguments of the calls from the CPU module (Windows) to host.mm (iOS). Both are ARM64 with the same layout.
#pragma once
#include "../port.h"
#include <cstdint>

namespace fexwasm {
enum WebCpuCall : uint32_t { kInit, kOpen, kRun, kAnswer, kInstall, kForget, kClose, kPause, kDump };
struct WebCpuInit { uint64_t window, process; uint32_t storeMap, unixCall; }; // unixCall: where guest code calls native libraries
struct WebCpuOpen { uint64_t process, link; uint32_t index; uint64_t pause; }; // pause: the thread's Pause
struct WebCpuRun { uint64_t process, link, state; uint32_t index, size, rip; uint32_t values[4]; Step step; };
struct WebCpuInstall { uint64_t process, link, entries, wasm; uint32_t index, unit, count, size; };
struct WebCpuDump { uint64_t process; uint32_t registers[9]; }; // eip, eax, ecx, edx, ebx, esp, ebp, esi, edi
struct WebCpuForget { uint64_t process, link, units; uint32_t count; };
}
