// clang++ -O2 -std=c++20 -I fexwasm fexwasm/runtime.cpp fexwasm/test/budget.cpp -o budget
#include "runtime.h"
#include <cassert>
#include <cstdio>
using namespace fexwasm;
int main() {
    Hooks hooks{};
    hooks.lock = [](bool) {};
    hooks.kind = [](uint32_t) { return Unit::Normal; };
    hooks.protect = [](uint32_t, bool) {};
    uint8_t host[4 * kUnit]{}, wire[4 * kMaxChunk];
    auto r = std::make_unique<Runtime>(host, hooks);
    auto &s = r->memory();
    for (unsigned i = 0; i < 4; ++i) r->access(i, true);
    host[0] = 1;
    auto batch = s.collect(wire, sizeof wire);
    assert(batch.length == kUnit + sizeof(Chunk)); // the three other units are zero
    assert(r->room() == r->most - kUnit);
    assert(r->fault(kUnit));
    host[kUnit] = 1;
    assert(s.collect(wire, sizeof wire).length);
    Chunk c{2, 0, {}};
    memcpy(wire, &c, sizeof c);
    memset(wire + sizeof c, 1, kUnit);
    s.apply(wire, sizeof c + kUnit, 1, 0);
    r->replaced(0, kUnit);
    assert(s.collect(wire, sizeof wire).length);
    auto refresh = [&] {
        uint64_t n = 0;
        for (int i = 0; i < 64; i++) n = r->room();
        return n;
    };
    assert(refresh() == r->most - 3 * kUnit);
    r->spare = []() -> int64_t { return -1; };
    assert(refresh() == r->most / 4);
    puts("whole, delta, incoming, repeated and spare limit passed");
}
