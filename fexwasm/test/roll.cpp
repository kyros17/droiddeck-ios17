// clang++ -O2 -std=c++20 -I fexwasm fexwasm/runtime.cpp fexwasm/test/roll.cpp -o roll
#include "runtime.h"
#include <cassert>
#include <cstdio>
#include <cstdlib>
using namespace fexwasm;
int main(int argc, char **) {
    Hooks hooks{};
    hooks.lock = [](bool) {};
    hooks.protect = [](uint32_t, bool) {};
    hooks.ready = [](uint32_t) { return true; };
    hooks.pause = [](uint32_t, uint32_t) { puts("unexpected wait"); exit(2); };
    uint8_t src[kUnit]{}, dst[kUnit]{}, wire[kMaxChunk];
    auto a = std::make_unique<Runtime>(src, hooks), b = std::make_unique<Runtime>(dst, hooks);
    auto &s = a->memory(), &d = b->memory();
    assert(s.touch(0));
    s.issued = d.applied = UINT32_MAX - 1;
    for (int i = 0; i < 3; ++i) {
        if (i && argc == 1) d.apply(nullptr, 0, 0, 0); // a control message
        ++src[0];
        auto batch = s.collect(wire, sizeof wire);
        d.apply(wire, batch.length, batch.ticket, batch.after);
        printf("ticket=%u after=%u value=%u expected=%u\n", batch.ticket, batch.after, dst[0], src[0]);
        if (dst[0] != src[0] || !batch.ticket) return 1;
        auto empty = s.collect(wire, sizeof wire);
        assert(!empty.ticket && empty.after == batch.ticket);
        d.apply(wire, 0, 0, empty.after);
    }
}
