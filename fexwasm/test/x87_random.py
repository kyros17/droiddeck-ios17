"""Compares x87 results of two builds: x87_random.py <node> <run.mjs> <host A> <helpers A> <host B> <helpers B> [programs] [seed]

Random programs over awkward numbers, in every precision and rounding mode. Each hashes all the bits it stores; build A's hashes are what B must reach."""
from pathlib import Path
import random
import re
import subprocess
import sys
import tempfile

DATA, STEPS = 0x20000000, 120
F32 = [0, 0x80000000, 1, 0x007FFFFF, 0x00800000, 0x3F800000, 0xBF800000, 0x3F800001, 0x34000000, 0x7F7FFFFF, 0x7F800000, 0xFF800000, 0x7FC00000, 0x7F800001, 0x4B800001]
F64 = [0, 1 << 63, 1, 0xFFFFFFFFFFFFF, 1 << 52, 0x3FF0000000000000, 0x3FF0000000000001, 0x3FF0000010000000, 0x3FF0000010000001, 0x3FEFFFFFFFFFFFFF, 0x7FEFFFFFFFFFFFFF,
       0x7FF0000000000000, 0x7FF8000000000000, 0x7FF0000000000001, 0x47EFFFFFF0000000, 0x3810000000000000, 0x3CA0000000000000, 0x43E0000000000000, 0x41DFFFFFFFC00000,
       0x3B90000000000000, 0xBB90000000000000, 0x3FF0000030000000, 0x4000000010000000, 0xC000000030000000]
F80 = [(0, 0), (0, 0x8000), (1 << 63, 0x3FFF), ((1 << 63) | 1, 0x3FFF), ((1 << 63) | 0x400, 0x3FFF), ((1 << 63) | 0x800, 0x3FFF), (1 << 63, 0x7FFF), (3 << 62, 0x7FFF),
       (1 << 63, 1), (1 << 62, 0), (0xFFFFFFFFFFFFF800, 0x43FE), (1 << 63, 0x43FF), (1 << 63, 0x3C00), (1 << 63, 0x3C01), (0xFFFFFFFFFFFFFFFF, 0x7FFE)]


def program(r):
    f32 = [r.choice(F32) if r.random() < 0.3 else r.randrange(0x3C000000, 0x44000000) | r.getrandbits(1) << 31 if r.random() < 0.8 else r.getrandbits(32) for _ in range(16)]
    f64 = [r.choice(F64) if r.random() < 0.3 else r.randrange(0x3FA << 52, 0x406 << 52) | r.getrandbits(1) << 63 if r.random() < 0.8 else r.getrandbits(64) for _ in range(16)]
    f80 = [r.choice(F80) if r.random() < 0.6 else ((1 << 63) | r.getrandbits(63), r.randrange(0x3FF0, 0x4010) | r.getrandbits(1) << 15) for _ in range(16)]
    ints = [r.choice([0, 1, -1 & 0xFFFFFFFF, 1 << 31, 0x7FFFFFFF, r.getrandbits(32), r.randrange(1000)]) for _ in range(16)]
    modes = [r.choice([0x27F, 0x27F, 0x07F, 0x37F]) | (r.choice([0, 0, 0, 1, 2, 3]) << 10) for _ in range(4)]
    out = ["fninit", f"mov edx, {STEPS // 40 + 1}", "xor ebx, ebx", f"mov ebp, {DATA}", "fldcw [modes]"]
    depth, label = 0, 0
    keep = ["mov eax, [ebp]", "rol ebx, 5", "xor ebx, eax", "mov eax, [ebp + 4]", "rol ebx, 7", "add ebx, eax", "movzx eax, word [ebp + 8]", "rol ebx, 3", "xor ebx, eax"]
    out.append("again:")
    for _ in range(STEPS):
        i = r.randrange(16)
        load = [f"fld dword [f32 + {i * 4}]", f"fld qword [f64 + {i * 8}]", f"fld tword [f80 + {i * 16}]", f"fild dword [ints + {i * 4}]", f"fild word [ints + {i * 4}]",
                f"fild qword [f64 + {i * 8}]", "fld1", "fldz", "fldpi"]
        if depth < 2 or (depth < 6 and r.random() < 0.35):
            out.append(r.choice(load[:2] * 4 + load))
            depth += 1
            continue
        k = r.random()
        if k < 0.04 and depth < 7:  # just beside the middle of two 24-bit numbers, which a double cannot tell
            out += [f"fld qword [beside + {r.randrange(4) * 8}]", f"fadd qword [beside + {r.randrange(4, 8) * 8}]"]
            depth += 1
        elif k < 0.35:
            out.append(r.choice(["fadd", "fsub", "fsubr", "fmul", "fdiv", "fdivr"]) + r.choice([f" dword [f32 + {i * 4}]", f" qword [f64 + {i * 8}]", f" st0, st{r.randrange(depth)}", f" st{r.randrange(depth)}, st0"]))
        elif k < 0.5:
            out.append(r.choice(["faddp", "fsubp", "fsubrp", "fmulp", "fdivp", "fdivrp"]) + " st1, st0")
            depth -= 1
        elif k < 0.6:
            out.append(r.choice(["fchs", "fabs", "fsqrt", "frndint", f"fxch st{r.randrange(1, depth)}", *[f"fld st{r.randrange(depth)}"] * (depth < 7)]))
            depth += out[-1].startswith("fld ")
        elif k < 0.7:
            out += [r.choice([f"fcom st{r.randrange(1, depth)}", f"fcom dword [f32 + {i * 4}]", "ftst", f"fucom st{r.randrange(1, depth)}"]), "fnstsw ax", "and eax, 0x4501", "rol ebx, 9", "xor ebx, eax"]
        elif k < 0.74:
            out += [f"fcomi st0, st{r.randrange(1, depth)}", "setb al", "setz ah", "setp cl", "movzx eax, ax", "movzx ecx, cl", "rol ebx, 2", "add ebx, eax", "add ebx, ecx"]
        elif k < 0.78:
            out.append(f"fldcw [modes + {r.randrange(4) * 2}]")
        elif k < 0.82:
            out += [f"test ebx, {1 << r.randrange(8)}", f"jz l{label}", "fchs", f"l{label}:"]
            label += 1
        else:
            size = r.choice(["dword", "dword", "qword", "tword", "int dword", "int word", "int qword"])
            out += ["mov dword [ebp]" + ", 0", "mov dword [ebp + 4], 0", "mov dword [ebp + 8], 0"]
            whole = size.startswith("int ")
            op = ("fisttp" if whole and r.random() < 0.3 else "fistp" if whole else "fstp") + " " + size.replace("int ", "") + " [ebp]"
            out += [op, *keep]
            depth -= 1
    while depth:
        out += ["fstp tword [ebp]", *keep]
        depth -= 1
    out += ["dec edx", "jnz again", "fnstsw ax", "and eax, 1", "rol ebx, 1", "xor ebx, eax", "xor eax, eax", "xor ecx, ecx", "hlt", "align 16"]
    out.append("f32: dd " + ", ".join(map(hex, f32)))
    out.append("f64: dq " + ", ".join(map(hex, f64)))
    out.append("beside: dq 0x3FF0000010000000, 0x3FF0000030000000, 0xC000000010000000, 0x4000000030000000, 0x3B90000000000000, 0xBB90000000000000, 0x3B80000000000000, 0")
    out.append("align 16\nf80:")
    out += [f"dq {hex(m)}\ndw {hex(e)}, 0, 0, 0" for m, e in f80]
    out.append("ints: dd " + ", ".join(map(hex, ints)))
    out.append("modes: dw " + ", ".join(map(hex, modes)))
    return "\n".join(out)


def write(folder, programs, want):
    for i, text in enumerate(programs):
        (folder / f"r{i}.asm").write_text(f'%ifdef CONFIG\n{{ "RegData": {{ "RBX": "{want[i]}" }}, "MemoryRegions": {{ "{hex(DATA)}": "4096" }} }}\n%endif\n{text}\n')


def main():
    node, runner, *builds = sys.argv[1:7]
    count, seed = int((sys.argv[7:8] or ["400"])[0]), int((sys.argv[8:9] or ["1"])[0])
    r = random.Random(seed)
    programs = [program(r) for _ in range(count)]
    with tempfile.TemporaryDirectory() as t:
        root = Path(t)
        folder = root / "unittests/32Bit_ASM"
        folder.mkdir(parents=True)
        (root / "unittests/ASM/Includes").mkdir(parents=True)
        run = lambda build: subprocess.run([node, runner, *build, str(root)], capture_output=True, text=True).stdout
        write(folder, programs, ["0x123456789"] * count)  # no 32-bit result
        first = run(builds[:2])
        got = {int(i): v for i, v in re.findall(r"r(\d+)\.asm: RBX\[0\] is (0x[0-9a-f]+)", first)}
        if len(got) != count:
            raise SystemExit(f"only {len(got)} of {count} programs ran:\n" + "\n".join(l for l in first.splitlines() if "RBX" not in l)[:1500])
        write(folder, programs, [got[i] for i in range(count)])
        second = run(builds[2:])
        print(second[-2000:].strip())
        for i in re.findall(r"FAIL \S*/r(\d+)\.asm", second)[:1]:
            Path("x87_random_failure.asm").write_text((folder / f"r{i}.asm").read_text())
        raise SystemExit("FAIL" in second)


if __name__ == "__main__":
    main()
