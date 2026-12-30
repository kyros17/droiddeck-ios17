#include "Interface/Context/Context.h"
#include "Interface/Core/CPUBackend.h"
#include "Interface/Core/Dispatcher/Dispatcher.h"
#include "Interface/Core/Frontend.h"
#include "Interface/Core/JIT/Relocations.h"
#include "Interface/Core/LookupCache.h"
#include "Interface/Core/OpcodeDispatcher.h"
#include "Interface/IR/PassManager.h"
#include "Interface/IR/Passes.h"
#include <FEXCore/Core/HostFeatures.h>
#include <FEXCore/Core/X86Enums.h>
#include <FEXCore/Debug/InternalThreadState.h>
#include <FEXCore/HLE/SyscallHandler.h>
#include "emit.h"
#include "translate.h"

using State = FEXCore::Core::CPUState;

namespace fexwasm {
struct Translator::Impl final : FEXCore::HLE::SyscallHandler {
    Config config;
    Query query;
    void *user;
    fextl::unique_ptr<FEXCore::Context::ContextImpl> context;
    fextl::unique_ptr<FEXCore::Core::InternalThreadState> thread;
    State::gdt_segment gdt[32]{};
    Options options;

    // Only here for the constant tables that FEX's backends share.
    struct Tables : FEXCore::CPU::CPUBackend, FEXCore::CPU::CodeBufferManager {
        explicit Tables(FEXCore::Core::InternalThreadState *t) : CPUBackend(*this, t) {}
        CompiledCode CompileCode(uint64_t, uint64_t, bool, const FEXCore::IR::IRListView *, FEXCore::Core::DebugData *, bool) override { return {}; }
        fextl::vector<FEXCore::CPU::Relocation> TakeRelocations(uint64_t) override { return {}; }
    };

    uint64_t HandleSyscall(FEXCore::Core::CpuStateFrame *, FEXCore::HLE::SyscallArguments *) override { std::abort(); }
    std::optional<FEXCore::ExecutableFileSectionInfo> LookupExecutableFileSection(FEXCore::Core::InternalThreadState *, uint64_t) override { return std::nullopt; }
    FEXCore::HLE::ExecutableRangeInfo QueryGuestExecutableRange(FEXCore::Core::InternalThreadState *, uint64_t pc) override {
        auto r = query(user, pc);
        return {r.base, r.size, r.writable};
    }

    bool strict = true; // compare each instruction
    bool IsHotSMCCodePage(uint64_t pc) override { return strict && query(user, pc).checked; }

    Impl(const Config &c, Query q, void *u) : config(c), query(q), user(u) {
        OSABI = FEXCore::HLE::SyscallOSABI::OS_GENERIC;
        static const bool once = [&] { if (!c.embedded) { FEXCore::Config::Initialize(); FEXCore::Config::Load(); } return true; }();
        (void)once;
        namespace Conf = FEXCore::Config;
        Conf::Set(Conf::CONFIG_IS64BIT_MODE, c.is64 ? "1" : "0");
        Conf::Set(Conf::CONFIG_MULTIBLOCK, c.multiblock ? "1" : "0");
        Conf::Set(Conf::CONFIG_X87REDUCEDPRECISION, c.reducedX87 ? "1" : "0");
        Conf::Set(Conf::CONFIG_GUEST32BASE, std::to_string(c.window));
        Conf::Set(Conf::CONFIG_SMCCHECKS, "1"); // mtrack: only code in checked ranges is compared
        FEXCore::HostFeatures features{};
        features.CPUMIDRs.push_back(0);
        // Wine enters the native side with int 2Eh, which FEX knows only on Windows hosts.
        using Host = FEXCore::HostFeatures::HostTypeEnum;
        features.HostType = c.is64 ? Host::Arm64ec : Host::Wow64;
        features.SupportsFlagM = features.SupportsFlagM2 = true;
        features.SupportsAtomics = true;
        features.SupportsCRC = true;
        features.SupportsCLZERO = true;
        features.SupportsRAND = true;
        features.Supports3DNow = features.SupportsSSE4a = true;
        context = fextl::make_unique<FEXCore::Context::ContextImpl>(features);
        context->SetSyscallHandler(this);
        context->EnableExitOnHLT();
        thread.reset(new FEXCore::Core::InternalThreadState{.CTX = context.get()});
        auto &t = *thread;
        t.CurrentFrame->Thread = &t;
        auto &s = t.CurrentFrame->State;
        s.segment_arrays[State::SEGMENT_ARRAY_INDEX_GDT] = gdt;
        s.cs_idx = State::DEFAULT_USER_CS << 3;
        gdt[State::DEFAULT_USER_CS].L = c.is64;
        gdt[State::DEFAULT_USER_CS].D = !c.is64;
        t.OpDispatcher = fextl::make_unique<FEXCore::IR::OpDispatchBuilder>(context.get(), &t);
        t.OpDispatcher->SetMultiblock(c.multiblock);
        t.FrontendDecoder = fextl::make_unique<FEXCore::Frontend::Decoder>(&t);
        t.PassManager = fextl::make_unique<FEXCore::IR::PassManager>();
        t.PassManager->AddDefaultPasses(context.get());
        t.CPUBackend = fextl::make_unique<Tables>(&t);
        options.is64 = c.is64;
        options.storeMap = c.storeMap;
        options.warm = c.warm;
        const auto &p = t.CurrentFrame->Pointers;
        options.constants = [&p](unsigned i) {
            return i < FEXCore::IR::NamedVectorConstant::NAMED_VECTOR_CONST_POOL_MAX ? reinterpret_cast<const uint64_t *>(p.NamedVectorConstantPointers[i]) : nullptr;
        };
        options.indexed = [&p](unsigned i) { return reinterpret_cast<const uint8_t *>(p.IndexedNamedVectorConstantPointers[i]); };
    }
};

Translator::Translator(const Config &config, Query query, void *ctx) : impl(new Impl(config, query, ctx)) {}
Translator::~Translator() = default;

Result Translator::translate(uint64_t pc, const At &elsewhere, const At &careful) {
    Result out;
    auto &t = *impl->thread;
    Module m(impl->options);
    m.target(pc);
    unsigned instructions = 0;
    // Code that is compared instruction by instruction will be translated again, so it gets a module of its own.
    const auto strict = [&](uint64_t at) { return careful && impl->query(impl->user, at).checked && careful(at); };
    const unsigned most = strict(pc) ? 1 : impl->config.blocks;
    const auto apart = [&](uint64_t to) { return (elsewhere && elsewhere(to)) || strict(to); };
    for (unsigned n = 0; n < most && instructions < impl->config.instructions && m.next(pc, apart); n++) {
        Checks checks;
        checks.count = strict(pc);
        impl->strict = checks.count || !careful;
        auto block = impl->context->GenerateIR(&t, pc, false, impl->config.instructions);
        if (block.IRView && !impl->strict && impl->query(impl->user, pc).checked) {
            for (const auto &b : t.FrontendDecoder->GetDecodedBlockInfo()->Blocks) {
                auto &bytes = checks.blocks[b.Entry]; // those that were decoded, which memory may no longer have
                for (uint64_t i = 0; i < b.NumInstructions; i++) bytes.insert(bytes.end(), b.DecodedInstructions[i].InstBytes, b.DecodedInstructions[i].InstBytes + b.DecodedInstructions[i].InstSize);
                if (bytes.empty()) checks.blocks.erase(b.Entry);
            }
        }
        impl->strict = true;
        if (!block.IRView) {
            if (!n) { out.error = "no IR"; return out; }
            break;
        }
        if (!block.TotalInstructions && n) { t.OpDispatcher->DelayedDisownBuffer(); break; }
        m.add(pc, *block.IRView, checks);
        t.OpDispatcher->DelayedDisownBuffer();
        if (!m.error.empty()) { out.error = m.error; return out; }
        instructions += block.TotalInstructions;
        out.ranges.emplace_back(block.StartAddr, block.StartAddr + block.Length);
    }
    out.wasm = m.finish();
    out.entries = m.entries();
    return out;
}

std::string Translator::ir(uint64_t pc) {
    auto &t = *impl->thread;
    auto block = impl->context->GenerateIR(&t, pc, false, impl->config.instructions);
    if (!block.IRView) return {};
    fextl::stringstream s;
    FEXCore::IR::Dump(&s, &*block.IRView);
    t.OpDispatcher->DelayedDisownBuffer();
    return std::string(s.str());
}

void Translator::cpuid(uint32_t function, uint32_t leaf, uint32_t out[4]) {
    auto r = impl->context->RunCPUIDFunction(function, leaf);
    out[0] = r.eax; out[1] = r.ebx; out[2] = r.ecx; out[3] = r.edx;
}
void Translator::xgetbv(uint32_t function, uint32_t out[2]) {
    auto r = impl->context->RunXCRFunction(function);
    out[0] = r.eax; out[1] = r.edx;
}

std::vector<uint8_t> Translator::initialState(bool is64, uint32_t segments, std::vector<uint8_t> &table) {
    State s{};
    State::gdt_segment gdt[32]{};
    s.segment_arrays[State::SEGMENT_ARRAY_INDEX_GDT] = reinterpret_cast<State::gdt_segment *>(uintptr_t(segments));
    s.cs_idx = State::DEFAULT_USER_CS << 3;
    gdt[State::DEFAULT_USER_CS].L = is64;
    gdt[State::DEFAULT_USER_CS].D = !is64;
    s.mxcsr = 0x1f80;
    table.assign(reinterpret_cast<uint8_t *>(gdt), reinterpret_cast<uint8_t *>(gdt + 32));
    return {reinterpret_cast<uint8_t *>(&s), reinterpret_cast<uint8_t *>(&s + 1)};
}
}
