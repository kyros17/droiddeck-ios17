// clang++ -O2 -std=c++20 -I fexwasm fexwasm/test/empty.cpp -o empty
#include "sync.h"
#include <cassert>
using namespace fexwasm;
struct Side {
    static constexpr uint32_t kSlots = 2, kQuiet = 3, kMark = 1;
    uint8_t page[kUnit], copy[kUnit];
    void lock() {}
    void unlock() {}
    void watch(uint32_t) {}
    void unwatch(uint32_t) {}
    uint8_t *at(uint32_t) { return page; }
    uint8_t *twin(uint32_t) { return copy; }
    bool pinned(uint32_t) { return false; }
    uint32_t finished() { return 0; }
    uint32_t mark() { return 0; }
    void told(uint32_t) {}
    uint32_t fresh(uint8_t *, uint32_t, bool &) { return 0; }
};
int main() {
    static Sync<Side> s{};
    alignas(16) uint8_t wire[kMaxChunk];
    assert(s.touch(1));
    assert(s.collect(wire, 0).more);
    s.drop(1);
    if (s.collect(wire, 0).more) return 1;
    assert(s.touch(2));
    s.page[kUnit - 1] = 42;
    assert(s.collect(wire, sizeof wire).length);
}
