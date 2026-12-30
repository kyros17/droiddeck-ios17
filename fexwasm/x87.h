// x87's 80-bit numbers as doubles, for the emitter and the helpers.
#pragma once
#include <cstdint>

namespace fexwasm {
// The double with exactly this value, or NaN.
inline double exactDouble(uint64_t significand, uint16_t top) {
    const uint64_t sign = uint64_t(top >> 15) << 63;
    const uint32_t exponent = top & 0x7fff;
    uint64_t bits = 0x7ff8000000000000;
    if (!exponent && !significand) bits = sign;
    else if (significand >> 63 && !(significand & 0x7ff) && exponent - 15361 < 0x7fe) bits = sign | uint64_t(exponent - 15360) << 52 | (significand << 1 >> 12);
    return __builtin_bit_cast(double, bits);
}
}
