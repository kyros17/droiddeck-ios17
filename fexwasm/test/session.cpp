// The native side of session.mjs: guest threads that share memory with each other and with native code.
#include "emit.h"
#include "runtime.h"
#include "code.h"
#include <FEXCore/Core/CoreState.h>
#include <atomic>
#include <chrono>
#include <csignal>
#include <cstdio>
#include <fcntl.h>
#include <mutex>
#include <string>
#include <sys/mman.h>
#include <thread>
#include <unistd.h>

using namespace fexwasm;
using State = FEXCore::Core::CPUState;
constexpr uint32_t kCode = 0x10000, kShared = 0x400000, kPrivate = 0x1000000, kGdt = 0x20000, kGuard = 0x80000, kMoving = 0x90000, kRare = 0xa0000, kRead = 0xc0000;
static uint8_t *window;
static Runtime *runtime;
static std::string folder;
static std::atomic<uint64_t> faults, bad, remaps;
static std::recursive_mutex memory;
static bool doubled; // SECOND=1: the web's changes are written at another address
static bool pinning; // PINNED=1: some memory is never watched, and some never sent
constexpr uint32_t kOwn = 0xb0000;
static bool pinned(uint32_t a) { // one that changes all the time, and those that seldom do
    a &= ~(kUnit - 1);
    return pinning && (a == kShared || (a >= kPrivate && (a & 0xfffff) == kRare));
}
static bool pausing; // PAUSE=1: threads are stopped at any time, and must not change anything then
struct Stop : Pause {
    std::atomic<bool> stopped, over;
    uint32_t registers[3]; // ebp, esi, esp
};
static Stop stops[kMostThreads];
static uint8_t access_[kUnits]; // the protection the "system" wants: 0 none, 1 read, 3 read and write

static void protect(uint32_t unit, bool watch) {
    const int p = access_[unit];
    mprotect(window + (uint64_t(unit) << kUnitBits), kUnit, watch ? p & PROT_READ : p);
}
static void setAccess(uint32_t address, uint64_t size, uint8_t p) {
    std::lock_guard g(memory);
    for (uint32_t u = address >> kUnitBits; u < (address + size) >> kUnitBits; u++) {
        access_[u] = p;
        protect(u, false);
        runtime->access(u, p & 1);
    }
}

static void onFault(int, siginfo_t *info, void *) {
    const uint64_t at = uint64_t(info->si_addr) - uint64_t(window);
    if (at < 1ull << 32 && pinned(uint32_t(at))) { fprintf(stderr, "a pinned unit was protected\n"); _exit(3); }
    if (at < 1ull << 32 && runtime->fault(uint32_t(at))) { faults++; return; }
    fprintf(stderr, "fault at guest 0x%lx\n", at);
    _exit(3);
}
static void relax(uint32_t, uint32_t) { for (int i = 0; i < 50; i++) __builtin_ia32_pause(); static thread_local int n; if (!(++n & 255)) std::this_thread::yield(); }

int main(int argc, char **argv) { // <folder> <program> <threads> <rounds> <address of the state bytes>
    folder = argv[1];
    pinning = getenv("PINNED");
    pausing = getenv("PAUSE");
    doubled = getenv("SECOND");
    static const int raw = ::open("/proc/self/mem", O_RDWR);
    const uint32_t threads = atoi(argv[3]), rounds = atoi(argv[4]);
    window = static_cast<uint8_t *>(mmap(nullptr, 1ull << 32, PROT_NONE, MAP_SHARED | MAP_ANONYMOUS | MAP_NORESERVE, -1, 0)); // shared, for mremap
    struct sigaction s{};
    s.sa_sigaction = onFault; s.sa_flags = SA_SIGINFO | SA_NODEFER;
    sigaction(SIGSEGV, &s, nullptr);
    runtime = new Runtime(window, {
        [](bool take) { take ? memory.lock() : memory.unlock(); },
        protect,
        [](uint32_t u) { // a guard page: the first write opens it
            if ((u << kUnitBits & 0xfffff) != kGuard) return false;
            setAccess(u << kUnitBits, kUnit, 3);
            return true;
        },
        nullptr,
        [](uint32_t u) {
            const uint32_t a = u << kUnitBits;
            return !pinning ? Unit::Normal : pinned(a) ? Unit::Pinned : a >= kPrivate && (a & 0xfffff) == kOwn ? Unit::Private : Unit::Normal;
        },
        [](uint32_t n) {
            const auto path = folder + "/" + std::to_string(n);
            const int fd = ::open(path.c_str(), O_RDWR | O_CREAT, 0600);
            if (ftruncate(fd, 2 * kHalf)) _exit(4);
            auto p = mmap(nullptr, 2 * kHalf, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
            ::close(fd);
            printf("open %u\n", n); fflush(stdout);
            return static_cast<uint8_t *>(p);
        },
        [](uint32_t) {}, relax,
        [](uint32_t u, uint8_t *old) -> uint8_t * {
            if (old) { munmap(old, kUnit); return nullptr; }
            if (!doubled || access_[u] != 3) return nullptr;
            void *p = mremap(window + (uint64_t(u) << kUnitBits), 0, kUnit, MREMAP_MAYMOVE);
            if (p == MAP_FAILED || mprotect(p, kUnit, PROT_READ | PROT_WRITE)) { bad++; perror("mremap"); return nullptr; }
            return static_cast<uint8_t *>(p);
        }});
    setAccess(kCode, 0x20000, 3);
    setAccess(kShared, 1 << 20, 3);
    for (uint32_t t = 0; t < threads; t++) {
        setAccess(kPrivate + (t << 20), 1 << 20, 3);
        setAccess(kPrivate + (t << 20) + kGuard, kUnit, 0);
    }
    FILE *f = fopen(argv[2], "rb");
    const size_t size = fread(window + kCode, 1, 65536, f);
    fclose(f);
    Config c;
    c.window = uintptr_t(window);
    c.storeMap = strtoul(argv[5], nullptr, 0);
    Code code(c, [](void *, uint64_t pc) -> Range { return pc >= kCode && pc < kCode + 65536 ? Range{kCode, 65536} : Range{}; }, nullptr);
    std::vector<uint8_t> gdt;
    auto initial = Translator::initialState(false, kGdt, gdt);
    memcpy(window + kGdt, gdt.data(), gdt.size());
    if (const char *most = getenv("MOST")) runtime->most = strtoull(most, nullptr, 0);
    std::vector<std::thread> all;
    std::atomic<uint64_t> calls{}, pauses{};
    const auto start = std::chrono::steady_clock::now();
    for (uint32_t t = 0; t < threads; t++) all.emplace_back([&, t] {
        struct Counting : Link {
            using Link::Link;
            uint32_t units = 0;
            Stop *stop = nullptr;
            bool paused() override { return stop->asked; }
            bool install(uint32_t u, const uint64_t *e, uint32_t c, const uint8_t *w, uint32_t s) override { units += !has(u); return Link::install(u, e, c, w, s); }
        } link(*runtime, t);
        link.stop = &stops[t];
        std::vector<uint8_t> state(kState + sizeof(Extra));
        memcpy(state.data(), initial.data(), initial.size());
        auto &cpu = *reinterpret_cast<State *>(state.data());
        const uint32_t own = kPrivate + (t << 20);
        if (pinning) runtime->shared(own, 1024, true);
        cpu.rip = kCode;
        cpu.gregs[4] = own + 0xffff0; // esp
        cpu.gregs[7] = own;           // edi
        cpu.gregs[6] = kShared;       // esi
        cpu.gregs[5] = t;             // ebp
        cpu.gregs[1] = rounds;        // ecx
        uint32_t returned = 0;
        for (uint32_t round = 0; ; round++) {
            const uint32_t reason = code.execute(link, state.data(), uint32_t(state.size()));
            if (reason == Paused) {
                stops[t].registers[0] = uint32_t(cpu.gregs[5]);
                stops[t].registers[1] = uint32_t(cpu.gregs[6]);
                stops[t].registers[2] = uint32_t(cpu.gregs[4]);
                stops[t].stopped = true;
                while (stops[t].asked) usleep(20);
                stops[t].stopped = false;
                round--;
                continue;
            }
            if (reason == Syscall) {
                calls++;
                // The guest filled its buffer with ebx, and its byte of every shared group too.
                const uint32_t v = uint32_t(cpu.gregs[3]);
                auto *mine = reinterpret_cast<uint32_t *>(window + own);
                for (int i = 0; i < 256; i++) if (mine[i] != v) { if (!bad++) fprintf(stderr, "thread %u round %u: word %d is %x, not %x\n", t, round, i, mine[i], v); break; }
                if (window[kShared + 64 + t * 2] != uint8_t(v)) if (!bad++) fprintf(stderr, "thread %u round %u: shared byte\n", t, round);
                if (pinning) { // as a GPU writes: past the protection
                    uint32_t values[256];
                    for (auto &x : values) x = ~v;
                    if (pwrite(raw, values, sizeof values, off_t(uintptr_t(mine))) != sizeof values) _exit(5);
                } else for (int i = 0; i < 256; i++) mine[i] = ~v;
                // The guest wrote v there as well. Native code then removes the memory, or makes it read-only, and brings it back.
                auto *moving = reinterpret_cast<uint32_t *>(window + own + kMoving);
                if (*moving != v) if (!bad++) fprintf(stderr, "thread %u round %u: moving memory is %x, not %x\n", t, round, *moving, v);
                if (round % 3 == 0) {
                    std::lock_guard g(memory);
                    setAccess(own + kMoving, kUnit, 0);
                    mmap(moving, kUnit, PROT_NONE, MAP_SHARED | MAP_ANONYMOUS | MAP_FIXED, -1, 0);
                    setAccess(own + kMoving, kUnit, 3);
                    remaps++;
                } else if (round % 3 == 1) {
                    setAccess(own + kMoving, kUnit, 1);
                    setAccess(own + kMoving, kUnit, 3);
                }
                moving[1] = ~v;
                // Only native code writes there, as when it reads files. Every other round the memory is a new one.
                auto *read = reinterpret_cast<uint32_t *>(window + own + kRead);
                if (round % 2) {
                    std::lock_guard g(memory);
                    setAccess(own + kRead, kUnit, 0);
                    mmap(read, kUnit, PROT_NONE, MAP_SHARED | MAP_ANONYMOUS | MAP_FIXED, -1, 0);
                    setAccess(own + kRead, kUnit, 3);
                } else *read = v | 1;
                moving[4] = *read;
                *reinterpret_cast<uint32_t *>(window + own + kOwn) = v;
                if (pinning && runtime->memory().state[(own + kOwn) >> kUnitBits] != Native::Unknown) if (!bad++) fprintf(stderr, "thread %u round %u: private memory was sent\n", t, round);
                // Written so seldom that it is watched again in between, across a change of its protection.
                moving[2] = round / 40 + 1;
                if (round % 40 == 0) {
                    if (!pinning) {
                        setAccess(own + kRare, kUnit, 1);
                        setAccess(own + kRare, kUnit, 3);
                    }
                    *reinterpret_cast<uint32_t *>(window + own + kRare) = moving[2];
                }
                if (round % 8 == 0) { // the thread's own function returns another value from now on
                    uint8_t *f = window + kCode + 0x8000 + t * 16;
                    const uint32_t value = ~v;
                    f[0] = 0xba; memcpy(f + 1, &value, 4); f[5] = 0xc3; // mov edx, value; ret
                    code.forget(kCode + 0x8000 + t * 16, kCode + 0x8000 + t * 16 + 6);
                    returned = value;
                }
                if (round % 5 == 0) code.forget(kCode, kCode + 0x1000); // unmapped and mapped again
                moving[3] = returned;
                if (*reinterpret_cast<uint32_t *>(window + own + kGuard) != t + 1) if (!bad++) fprintf(stderr, "thread %u round %u: guard page\n", t, round);
                window[kShared + 64 + t * 2 + 1] = uint8_t(~v);
                cpu.rip += 2; // int 2Eh
                continue;
            }
            const uint32_t eax = uint32_t(cpu.gregs[0]);
            if (eax != 0x600d) { bad++; fprintf(stderr, "thread %u ended: reason %u, eax %x, rip %lx %s\n", t, reason, eax, cpu.rip, code.error.c_str()); }
            break;
        }
        stops[t].over = true;
        link.quit();
        if (!getenv("MOST") && link.units > 40 + rounds / 8) { bad++; fprintf(stderr, "thread %u installed %u units\n", t, link.units); }
    });
    if (pausing) all.emplace_back([&] {
        for (uint32_t i = 0; ; i++) {
            uint32_t left = 0;
            for (uint32_t t = 0; t < threads; t++) left += !stops[t].over;
            if (!left) return;
            const uint32_t t = i * 7 % threads, own = kPrivate + (t << 20);
            auto &s = stops[t];
            if (s.over) continue;
            s.asked = 1;
            printf("pause %u\n", t); fflush(stdout);
            const auto from = std::chrono::steady_clock::now();
            while (!s.stopped && !s.over) {
                usleep(20);
                if (std::chrono::steady_clock::now() - from > std::chrono::seconds(5)) { fprintf(stderr, "thread %u did not stop\n", t); _exit(6); }
            }
            if (s.stopped) {
                pauses++;
                std::vector<uint8_t> before(window + own, window + own + 1024);
                const uint8_t mine = window[kShared + 64 + t * 2];
                usleep(500);
                if (memcmp(before.data(), window + own, 1024) || mine != window[kShared + 64 + t * 2]) if (!bad++) fprintf(stderr, "thread %u went on while it was stopped\n", t);
                if (s.registers[0] != t || s.registers[1] != kShared || s.registers[2] - own - 0xfff00 > 0x100) if (!bad++) fprintf(stderr, "thread %u: registers %x %x %x\n", t, s.registers[0], s.registers[1], s.registers[2]);
            }
            s.asked = 0;
            while (s.stopped) usleep(20);
        }
    });
    for (auto &t : all) t.join();
    const double us = std::chrono::duration<double, std::micro>(std::chrono::steady_clock::now() - start).count();
    const uint32_t total = *reinterpret_cast<uint32_t *>(window + kShared);
    if (total != threads * rounds) { bad++; fprintf(stderr, "counter is %u, not %u\n", total, threads * rounds); }
    printf("done %s: %lu system calls, %.1f us each per thread, %lu write faults, %lu mappings replaced, modules dropped %u times, %lu pauses\n", bad ? "FAILED" : "ok", calls.load(), us * threads / calls, faults.load(), remaps.load(), runtime->shrunk.load(), pauses.load());
    fflush(stdout);
    _exit(bad ? 1 : 0);
}
