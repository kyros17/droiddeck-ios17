// FEX's decoder and IR passes, ending in a WebAssembly module.
#pragma once
#include <cstdint>
#include <algorithm>
#include <functional>
#include <iterator>
#include <map>
#include <memory>
#include <string>
#include <utility>
#include <vector>

namespace fexwasm {
struct Config {
    bool is64 = false;
    uintptr_t window = 0;    // host address of guest address 0
    uint32_t storeMap = 0;   // see Options in emit.h
    bool reducedX87 = false; // 64-bit x87 arithmetic, as FEX's X87ReducedPrecision
    unsigned blocks = 16;    // most guest blocks in one module
    unsigned instructions = 500;
    bool multiblock = true;
    uint32_t warm = 200;     // how often code in a checked range runs before its instructions are no longer compared one by one
    bool embedded = false;   // in FEX's own module, which has set up its configuration
};
struct Range { uint64_t base = 0, size = 0; bool writable = false, checked = false; }; // checked: the code may change, compare it as it runs
struct Result {
    std::vector<uint8_t> wasm; // a word for each entry, its way (kSlotBits in emit.h), then the module
    std::vector<uint64_t> entries;
    std::vector<std::pair<uint64_t, uint64_t>> ranges; // guest code the module was made from
    std::string error;
};

// Addresses, as ranges that do not touch.
class Ranges {
public:
    bool contains(uint64_t at) const {
        auto it = all.upper_bound(at);
        return it != all.begin() && at < std::prev(it)->second;
    }
    void add(uint64_t low, uint64_t high) {
        auto it = all.upper_bound(low);
        if (it != all.begin() && std::prev(it)->second >= low) { --it; low = it->first; }
        for (; it != all.end() && it->first <= high; it = all.erase(it)) high = std::max(high, it->second);
        if (low < high) all[low] = high;
    }
    void remove(uint64_t low, uint64_t high) {
        auto it = all.upper_bound(low);
        if (it != all.begin()) --it;
        while (it != all.end() && it->first < high) {
            const auto [from, to] = *it;
            if (to <= low) { ++it; continue; }
            it = all.erase(it);
            if (from < low) all[from] = low;
            if (to > high) all[high] = to;
        }
    }
    void clear() { all.clear(); }

private:
    std::map<uint64_t, uint64_t> all;
};

class Translator {
public:
    // Reports the executable range around a guest address, or an empty one.
    using Query = Range (*)(void *ctx, uint64_t pc);
    Translator(const Config &config, Query query, void *ctx);
    ~Translator();
    // elsewhere: addresses with code in another module, which this one then jumps to.
    // careful: in checked ranges, where to compare each instruction until the code leaves with Warm, and not each block.
    using At = std::function<bool(uint64_t)>;
    Result translate(uint64_t pc, const At &elsewhere = nullptr, const At &careful = nullptr);
    std::string ir(uint64_t pc); // FEX's IR as text, for debugging
    void cpuid(uint32_t function, uint32_t leaf, uint32_t out[4]);
    void xgetbv(uint32_t function, uint32_t out[2]);
    // A CPUState as FEX starts a thread, with its segment table at a guest address.
    static std::vector<uint8_t> initialState(bool is64, uint32_t segments, std::vector<uint8_t> &table);

private:
    struct Impl;
    std::unique_ptr<Impl> impl;
};
}
