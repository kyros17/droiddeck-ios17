"""Builds helpers.wasm from helpers.cpp and FEX's fallback code: helpers.py <fex source> <fex build> <out>"""
from pathlib import Path
import re
import subprocess
import sys

BASE = 0xF7000000  # the helpers' own data, above anything a 32-bit program may allocate
STACK = 1 << 20
here = Path(__file__).resolve().parent


def run(*args):
    subprocess.run([str(a) for a in args], check=True)


def shims(source, build, out):
    """Small stand-ins for the FEX headers that only make sense in a native build."""
    enum = (build / "include/FEXCore/IR/IRDefines.inc").read_text()
    ops = re.search(r"enum IROps[^{]*\{.*?\n\};", enum, re.S)[0]
    probe = out / "layout.cpp"
    probe.write_text(
        "#include <FEXCore/Core/CoreState.h>\n#include <FEXCore/Core/X86Enums.h>\n#include <cstddef>\n#include <cstdio>\n"
        "using S = FEXCore::Core::CPUState;\nint main() { printf(\"%zu %zu %d\", offsetof(S, flags), offsetof(S, FCW), int(FEXCore::X86State::X87FLAG_IE_LOC)); }\n")
    run("clang++-18", "-std=c++20", "-DARCHITECTURE_x86_64=1", "-I", source / "FEXCore/include", "-I", build / "include",
        "-I", build / "FEXCore/include", "-I", source / "External/fmt/include", "-o", out / "layout", probe)
    flags, fcw, ie = map(int, subprocess.check_output([out / "layout"], text=True).split())
    files = {
        "Common/VectorRegType.h": """#pragma once
#include <cstdint>
#include <wasm_simd128.h>
namespace FEXCore {
struct VectorScalarF64Pair { double val[2]; };
using VectorRegType = __attribute__((vector_size(16))) uint8_t;
struct VectorRegPairType { VectorRegType val[2]; };
static inline VectorRegPairType MakeVectorRegPair(VectorRegType low, VectorRegType high) { return {low, high}; }
}
""",
        "Interface/IR/IR.h": "#pragma once\n#include <cstdint>\nnamespace FEXCore::IR {\nconstexpr uint8_t FCMP_FLAG_EQ = 0, FCMP_FLAG_LT = 1, FCMP_FLAG_UNORDERED = 2;\n" + ops + "\n}\n",
        "FEXCore/Debug/InternalThreadState.h": f"""#pragma once
#include <cstdint>
namespace FEXCore::X86State {{ constexpr int X87FLAG_IE_LOC = {ie}; }}
namespace FEXCore::Core {{
struct CpuStateFrame {{
  void *Thread() const;
  struct {{
    uint8_t before[{flags}];
    uint8_t flags[48];
    uint8_t between[{fcw - flags - 48}];
    uint16_t FCW;
  }} State;
}};
}}
""",
        "FEXCore/Utils/SHMStats.h": "#pragma once\n#define FEXCORE_PROFILE_INSTANT_INCREMENT(...) do {} while (0)\n",
        "FEXCore/Utils/LogManager.h": """#pragma once
#define LOGMAN_MSG_A_FMT(...) do {} while (0)
#define LOGMAN_THROW_A_FMT(...) do {} while (0)
#define FEX_UNREACHABLE __builtin_unreachable()
#define FEX_PACKED __attribute__((packed))
""",
        "FEXCore/fextl/string.h": "#pragma once\n#include <string>\nnamespace fextl { using std::string; }\n",
        "FEXCore/fextl/sstream.h": "#pragma once\n#include <sstream>\nnamespace fextl { using std::ostringstream; using std::stringstream; }\n",
    }
    for name, text in files.items():
        path = out / "shim" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)


def leb(data, i):
    v = shift = 0
    while True:
        b = data[i]
        i += 1
        v |= (b & 127) << shift
        shift += 7
        if b < 128:
            return v, i


def without_data(module):
    """Instantiating a module sets its variables again. Workers join a memory in use, so theirs leaves them alone."""
    kept, i = bytearray(module[:8]), 8
    while i < len(module):
        size, body = leb(module, i + 1)
        if module[i] not in (8, 11, 12):  # start, which clears the variables, data and its count
            kept += module[i:body + size]
        i = body + size
    return bytes(kept)


def share_memory(path):
    """The libraries are built without threads, so the linker refuses shared memory. Only the import's flag differs."""
    data = bytearray(path.read_bytes())
    i = 8
    while i < len(data):
        kind = data[i]
        size, body = leb(data, i + 1)
        if kind == 2:
            n, j = leb(data, body)
            for _ in range(n):
                for _ in range(2):
                    k, j = leb(data, j)
                    j += k
                what = data[j]
                j += 1
                if what == 0:
                    _, j = leb(data, j)
                elif what == 2:
                    if data[j] != 1:
                        raise ValueError("expected a memory with a maximum")
                    data[j] = 3
                    path.write_bytes(data)
                    return
                else:
                    raise ValueError("unexpected import")
        i = body + size
    raise ValueError("no memory import")


def build(source, build_dir, out):
    out.mkdir(parents=True, exist_ok=True)
    shims(source, build_dir, out)
    float_root = source / "External/SoftFloat-3e"
    cmake = (float_root / "CMakeLists.txt").read_text()
    files = [float_root / name for name in re.findall(r"src/\w+\.c", cmake)]
    defines = re.search(r'list\(APPEND DEFINES "(-DSOFTFLOAT_[^"]+)"', cmake)[1].split(";")
    cephes = source / "External/cephes"
    files += sorted((cephes / "src/128bit").glob("*.c*"))
    strings = source / "FEXCore/Source/Interface/Core/Interpreter/Fallbacks/StringCompareFallbacks.cpp"
    common = ["--target=wasm32-wasi", "--sysroot=/usr", "-O2", "-msimd128", "-matomics", "-mbulk-memory", "-fno-strict-aliasing",
              "-DARCHITECTURE_arm64=1", "-DFEXCORE_PRESERVE_ALL_ATTR=", "-DFEXCORE_HAS_PRESERVE_ALL_ATTR=0", "-w", *defines,
              "-I", out / "shim", "-I", float_root / "include", "-I", float_root / "include/SoftFloat-3e",
              "-I", cephes / "include", "-I", source / "FEXCore/Source", "-I", here]
    objects, jobs = [], []
    for f in files + [strings, here / "helpers.cpp"]:
        obj = out / "obj" / (f.name + ".o")
        obj.parent.mkdir(exist_ok=True)
        objects.append(obj)
        if f.name != "helpers.cpp" and obj.exists():
            continue
        cc = ["clang++-18", "-std=c++20", "-fno-exceptions", "-isystem", "/usr/include/wasm32-wasi/c++/v1"] if f.suffix == ".cpp" else ["clang-18"]
        jobs.append(subprocess.Popen([str(a) for a in [*cc, *common, *(["-UARCHITECTURE_arm64"] if f == strings else ["-fno-builtin"] if cephes in f.parents else []), "-c", f, "-o", obj]]))
        if len(jobs) >= 12:
            if jobs.pop(0).wait():
                raise SystemExit(1)
    if any([j.wait() for j in jobs]):
        raise SystemExit(1)
    wasm = out / "helpers.wasm"
    run("wasm-ld-18", "--no-entry", "--import-memory", "--max-memory=4294967296", "--initial-memory=4294967296",
        f"--global-base={BASE}", "-z", f"stack-size={STACK}", "--export=__stack_pointer", "--export=__wasm_call_ctors", "--strip-all",
        "--gc-sections", "-o", wasm, *objects, "-L/usr/lib/wasm32-wasi", "-lc", "-lm",
        "/usr/lib/llvm-18/lib/clang/18/lib/wasi/libclang_rt.builtins-wasm32.a")
    share_memory(wasm)
    (out / "helpers-worker.wasm").write_bytes(without_data(wasm.read_bytes()))
    print("helpers.wasm", wasm.stat().st_size, "bytes")


if __name__ == "__main__":
    build(*(Path(a).resolve() for a in sys.argv[1:4]))
