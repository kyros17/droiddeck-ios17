// Answers translation requests from run.mjs over two pipes.
#include "translate.h"
#include <FEXCore/Core/CoreState.h>
#include <cstddef>
#include <cstdio>
#include <cstring>
#include <sys/mman.h>

using State = FEXCore::Core::CPUState;
static std::vector<fexwasm::Range> regions;
static uintptr_t current;
static bool checked;
static fexwasm::Ranges quiet;
static std::vector<std::pair<uint64_t, uint64_t>> made;

static bool get(void *p, size_t n) { return fread(p, 1, n, stdin) == n; }
template <class T> static T get() { T v{}; if (!get(&v, sizeof v)) exit(0); return v; }
static void put(const void *p, size_t n) { fwrite(p, 1, n, stdout); }
static void put32(uint32_t v) { put(&v, 4); }

int main() {
    std::unique_ptr<fexwasm::Translator> t;
    const auto window = uintptr_t(mmap(nullptr, 1ull << 33, PROT_NONE, MAP_PRIVATE | MAP_ANONYMOUS | MAP_NORESERVE, -1, 0));
    for (;;) {
        switch (get<uint8_t>()) {
        case 'N': { // a new program
            fexwasm::Config c;
            const auto flags = get<uint32_t>();
            c.is64 = flags & 1;
            c.multiblock = !(flags & 2);
            c.reducedX87 = flags & 4;
            checked = flags & 8;
            c.warm = flags >> 8;
            quiet.clear();
            made.clear();
            c.storeMap = get<uint32_t>();
            c.blocks = get<uint32_t>();
            c.instructions = get<uint32_t>();
            // 64-bit code is read at its own address, 32-bit code in the window.
            c.window = c.is64 ? 0 : window;
            for (auto &r : regions) mmap(reinterpret_cast<void *>(current + r.base), r.size, PROT_NONE, MAP_PRIVATE | MAP_ANONYMOUS | MAP_NORESERVE | MAP_FIXED, -1, 0);
            regions.clear();
            current = c.window;
            t = std::make_unique<fexwasm::Translator>(c, [](void *, uint64_t pc) -> fexwasm::Range {
                for (auto &r : regions) if (pc >= r.base && pc - r.base < r.size) return r;
                return {};
            }, nullptr);
            std::vector<uint8_t> gdt;
            auto s = fexwasm::Translator::initialState(c.is64, get<uint32_t>(), gdt);
            put32(s.size()); put(s.data(), s.size());
            put32(gdt.size()); put(gdt.data(), gdt.size());
            break;
        }
        case 'T': { // the memory that holds code, then what to translate
            for (auto n = get<uint32_t>(); n--;) {
                const uint64_t base = get<uint32_t>(), size = get<uint32_t>();
                auto p = reinterpret_cast<uint8_t *>(current + base);
                bool known = false;
                for (auto &r : regions) known |= r.base == base;
                if (!known) {
                    if (mmap(p, size + 4096, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED, -1, 0) == MAP_FAILED) return 2;
                    regions.push_back({base, size, false, checked});
                }
                get(p, size);
            }
            const auto pc = get<uint64_t>();
            if (getenv("FEXWASM_IR")) fprintf(stderr, "%s\n", t->ir(pc).c_str());
            auto r = t->translate(pc, nullptr, [](uint64_t at) { return !quiet.contains(at); });
            made.insert(made.end(), r.ranges.begin(), r.ranges.end());
            if (!r.error.empty()) {
                put32(~0u); put32(r.error.size()); put(r.error.data(), r.error.size());
                break;
            }
            put32(r.wasm.size()); put(r.wasm.data(), r.wasm.size());
            put32(r.entries.size()); put(r.entries.data(), r.entries.size() * 8);
            break;
        }
        case 'W': { const auto at = get<uint64_t>(); for (auto &[low, high] : made) if (low <= at && at < high) quiet.add(low, high); continue; } // has run often without a change
        case 'C': { const auto f = get<uint32_t>(); uint32_t v[4]; t->cpuid(f, get<uint32_t>(), v); put(v, 16); break; }
        case 'X': { uint32_t v[2]; t->xgetbv(get<uint32_t>(), v); put(v, 8); break; }
        case 'L': // field offsets for run.mjs
            for (uint32_t v : {offsetof(State, rip), offsetof(State, gregs), offsetof(State, xmm), offsetof(State, mm),
                               offsetof(State, fs_cached), offsetof(State, gs_cached), offsetof(State, flags), offsetof(State, FCW)}) put32(v);
            break;
        default: return 1;
        }
        fflush(stdout);
    }
}
