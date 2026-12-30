"""Compares the translator with this computer's own CPU: random32.py <node> <run.mjs> <host> <helpers.wasm> [programs] [seed] [kinds] [run.mjs options]

Random 32-bit programs of integer, MMX, SSE and string instructions. Each hashes its registers and memory at the end. For one that differs, the first step after
which it does is shown. Needs an x86 Linux with nasm and ld. x87_random.py is for x87 code."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os
import random
import re
import subprocess
import sys
import tempfile

STEPS, SIZE = 40, 1024
GPR = ["eax", "ebx", "ecx", "edx", "esi", "edi"]
R16 = ["ax", "bx", "cx", "dx", "si", "di"]
R8 = ["al", "bl", "cl", "dl", "ah", "bh", "ch", "dh"]
CONDITIONS = {"c": "C", "nc": "C", "z": "Z", "nz": "Z", "s": "S", "ns": "S", "o": "O", "no": "O", "p": "P", "np": "P", "be": "CZ", "a": "CZ", "l": "SO", "ge": "SO", "le": "ZSO", "g": "ZSO"}
BOTH = """paddb paddw paddd paddq psubb psubw psubd psubq paddsb paddsw paddusb paddusw psubsb psubsw psubusb psubusw pmullw pmulhw pmulhuw pmuludq pmaddwd psadbw pavgb pavgw
pminub pmaxub pminsw pmaxsw pand pandn por pxor pcmpeqb pcmpeqw pcmpeqd pcmpgtb pcmpgtw pcmpgtd packsswb packssdw packuswb punpcklbw punpcklwd punpckldq punpckhbw punpckhwd punpckhdq
pshufb phaddw phaddd phaddsw phsubw phsubd phsubsw pmaddubsw pmulhrsw psignb psignw psignd pabsb pabsw pabsd""".split()
ONLY_XMM = """punpcklqdq punpckhqdq pminsb pmaxsb pminuw pmaxuw pminud pmaxud pminsd pmaxsd pmulld pmuldq packusdw pcmpeqq pcmpgtq phminposuw
pmovsxbw pmovsxbd pmovsxbq pmovsxwd pmovsxwq pmovsxdq pmovzxbw pmovzxbd pmovzxbq pmovzxwd pmovzxwq pmovzxdq unpcklps unpckhps unpcklpd unpckhpd andps andnps orps xorps andpd andnpd orpd xorpd""".split()
HALF = {"bw": 8, "wd": 8, "dq": 8, "bd": 4, "wq": 4, "bq": 2}
SHIFTS = "psllw pslld psllq psrlw psrld psrlq psraw psrad".split()


class Program:
    def __init__(self, r, kinds):
        self.r, self.flags, self.label = r, set(), 0
        self.steps = []
        makers = [getattr(self, k) for k in kinds]
        while len(self.steps) < STEPS:
            self.lines = []
            r.choice(makers)()
            self.steps.append(self.lines)
        self.data = bytes(r.choice([0, 0xFF, 0x7F, 0x80, 1]) if r.random() < 0.25 else r.getrandbits(8) for _ in range(SIZE))
        self.floats = [r.choice([0.0, 1.0, -1.0, 0.5, 2147483648.0, -2147483648.0, 1e10, 32767.5, 2.5, -1.5]) if r.random() < 0.3 else r.uniform(-1000, 1000) for _ in range(32)]

    def out(self, *lines):
        self.lines += lines

    def memory(self, size, aligned=False):
        r = self.r
        at = r.randrange(0, SIZE - 80)
        at = at & ~(size - 1) if aligned or r.random() < 0.5 else at
        way = r.random()
        if way < 0.4:
            return f"[data + {at}]"
        if way < 0.7 or aligned:
            return f"[ebp + {at}]"
        i = r.choice(GPR)
        self.out(f"and {i}, 7")
        self.flags = set("CZSOP")
        return f"[ebp + {i} * {r.choice([1, 2, 4, 8])} + {at}]"

    def source(self, size, registers):
        if self.r.random() < 0.4:
            return {8: "byte ", 16: "word ", 32: "dword "}[size] + self.memory(size // 8)
        return self.r.choice(registers)

    def sized(self):
        size = self.r.choice([32, 32, 32, 16, 8])
        return size, {32: GPR, 16: R16, 8: R8}[size]

    def number(self, size):
        r = self.r
        return r.choice([0, 1, -1, 1 << (size - 1), (1 << (size - 1)) - 1, r.getrandbits(size), r.getrandbits(size), r.randrange(-128, 128)])

    def integer(self):
        r = self.r
        k = r.randrange(23)
        size, registers = self.sized()
        a = r.choice(registers)
        if k < 5:
            op = r.choice(["add", "sub", "and", "or", "xor", "cmp", "test", "add", "sub"] + ["adc", "sbb"] * ("C" in self.flags))
            if r.random() < 0.25:
                m = {8: "byte ", 16: "word ", 32: "dword "}[size] + self.memory(size // 8)
                if op in ("adc", "sbb") and "C" not in self.flags:
                    op = "add"
                self.out(f"{op} {m}, {r.choice([a, self.number(size)])}")
            else:
                b = self.source(size, registers) if r.random() < 0.7 else self.number(size)
                self.out(f"{op} {a}, {b}" if op != "test" or "[" not in str(b) else f"test {b}, {a}")
            self.flags = set("CZSOPA") if op not in ("and", "or", "xor", "test") else set("CZSOP")
        elif k == 5:
            op = r.choice(["inc", "dec", "neg", "not"])
            self.out(f"{op} {a}")
            if op == "neg":
                self.flags = set("CZSOPA")
            elif op != "not":
                self.flags |= set("ZSOPA")
        elif k < 9:
            op = r.choice(["shl", "shr", "sar", "rol", "ror"] + ["rcl", "rcr"] * ("C" in self.flags))
            by = r.randrange(1, size)
            if r.random() < 0.4:
                a = r.choice([x for x in registers if x[-1] != "l" or x[0] != "c"][:2])
                self.out(f"mov cl, {by}")
                by_text = "cl"
            else:
                by_text = by
            self.out(f"{op} {a}, {by_text}")
            if op in ("shl", "shr", "sar"):
                self.flags = set("CZSP") | ({"O"} if by == 1 else set())
            else:
                self.flags = (self.flags | {"C"}) - {"O"} | ({"O"} if by == 1 else set())
        elif k == 9:
            a, b = r.choice(GPR), r.choice(GPR)
            by = r.randrange(1, 32)
            self.out(f"{r.choice(['shld', 'shrd'])} {a}, {b}, {by}")
            self.flags = set("CZSP")
        elif k == 10:
            size, registers = r.choice([(32, GPR), (16, R16)])
            a = r.choice(registers)
            self.out(f"imul {a}, {self.source(size, registers)}" if r.random() < 0.5 else f"imul {a}, {r.choice(registers)}, {self.number(size)}")
            self.flags = set("CO")
        elif k == 11:
            self.out(f"{r.choice(['mul', 'imul'])} {self.source(size, registers)}")
            self.flags = set("CO")
        elif k == 12:
            b = r.choice(["ebx", "ecx", "esi", "edi"])
            if r.random() < 0.5:
                self.out(f"or {b}, 1", "xor edx, edx", f"div {b}")
            else:
                self.out(f"and {b}, 0x7fff", f"inc {b}", "cdq", f"idiv {b}")
            self.flags = set()
        elif k == 13:
            small, names = r.choice([("byte", R8), ("word", R16)])
            b = r.choice(names) if r.random() < 0.6 else f"{small} {self.memory(2)}"
            self.out(f"{r.choice(['movzx', 'movsx'])} {r.choice(GPR)}, {b}")
        elif k == 14:
            self.out(r.choice(["cdq", "cwde", "cbw", "cwd", f"bswap {r.choice(GPR)}", f"xchg {a}, {r.choice(registers)}", f"xadd {a}, {r.choice(registers)}", "cmc", "stc", "clc"]))
            if self.lines[-1].startswith("xadd"):
                self.flags = set("CZSOPA")
            elif self.lines[-1] in ("stc", "clc"):
                self.flags |= {"C"}
            elif self.lines[-1] == "cmc" and "C" not in self.flags:
                self.lines[-1] = "stc"
                self.flags |= {"C"}
        elif k == 15:
            self.out(f"{r.choice(['bt', 'bts', 'btr', 'btc'])} {r.choice(GPR)}, {r.choice([r.randrange(32), r.choice(GPR)])}")
            self.flags = {"C"}
        elif k == 16:
            b = r.choice(GPR)
            self.out(f"or {b}, {1 << r.randrange(31)}", f"{r.choice(['bsf', 'bsr'])} {r.choice(GPR)}, {b}")
            self.flags = {"Z"}
        elif k < 20:
            ready = [c for c, need in CONDITIONS.items() if set(need) <= self.flags]
            if not ready:
                self.out(f"cmp {a}, {self.source(size, registers)}")
                self.flags = set("CZSOPA")
                ready = list(CONDITIONS)
            c = r.choice(ready)
            if k == 17:
                self.out(f"set{c} {r.choice(R8)}")
            elif k == 18:
                self.out(f"cmov{c} {r.choice(GPR)}, {r.choice(GPR)}")
            else:
                self.label += 1
                self.out(f"j{c} l{self.label}", f"lea {r.choice(GPR)}, [{r.choice(GPR)} + {r.choice(GPR)} * {r.choice([1, 2, 4, 8])} + {self.number(16)}]", f"not {r.choice(GPR)}", f"l{self.label}:")
        elif k == 20:
            m = self.memory(size // 8)
            self.out(f"mov {m}, {a}" if r.random() < 0.5 else f"mov {a}, {m}")
        elif k == 21:
            self.out(f"mov {a}, {self.number(size)}")
            self.out(f"cmpxchg {self.source(size, registers)}, {r.choice(registers)}")
            self.flags = set("CZSOPA")
        else:
            a, b = r.choice(GPR), r.choice(GPR)
            self.out(f"push {a}", f"push word {self.number(16)}", "pop " + r.choice(R16), f"pop {b}")

    def string(self):
        r = self.r
        size, letter = r.choice([(1, "b"), (2, "w"), (4, "d")])
        n = r.randrange(0, 40)
        back = r.random() < 0.2
        at = lambda: r.randrange(200, SIZE - 400) if back else r.randrange(0, SIZE - 240)
        self.out(f"mov esi, data + {at()}", f"mov edi, data + {at()}", f"mov ecx, {n}")
        if back:
            self.out("std")
        op = r.choice(["rep movs", "rep movs", "rep stos", "repe cmps", "repne scas", "lods", "movs", "stos"])
        self.out(op + letter)
        if back:
            self.out("cld")
        self.flags = set("CZSOPA") if op[:4] == "repe" and n else set()

    def wide(self, name):  # "mm" or "xmm"
        r, x = self.r, name == "xmm"
        reg = lambda: name + str(r.randrange(8))
        size = 16 if x else 8
        k = r.randrange(20)
        if k < 9:
            op = r.choice(BOTH + ONLY_XMM * x)
            m = re.match("pmov[sz]x(..)", op)
            loads = HALF[m[1]] if m else size
            self.out(f"{op} {reg()}, {self.memory(loads, x and not m) if r.random() < 0.4 else reg()}")
        elif k < 12:
            op = r.choice(SHIFTS)
            by = r.choice([0, 1, r.randrange(1, 16), r.randrange(64), 200])
            if r.random() < 0.6:
                self.out(f"{op} {reg()}, {by}")
            else:
                n = r.randrange(8)
                self.out(f"mov eax, {by}", f"movd {name}{n}, eax", f"{op} {reg()}, {name}{n}")
        elif k == 12:
            i = r.getrandbits(8)
            self.out(r.choice([f"pshufd {reg()}, {reg()}, {i}", f"pshuflw {reg()}, {reg()}, {i}", f"pshufhw {reg()}, {reg()}, {i}", f"pslldq {reg()}, {i % 18}", f"psrldq {reg()}, {i % 18}", f"shufps {reg()}, {reg()}, {i}",
                               f"shufpd {reg()}, {reg()}, {i & 3}", f"pblendw {reg()}, {reg()}, {i}", f"mpsadbw {reg()}, {reg()}, {i & 7}", f"insertps {reg()}, {reg()}, {i}", f"blendps {reg()}, {reg()}, {i & 15}"]
                              if x else [f"pshufw {reg()}, {reg()}, {i}"]))
        elif k == 13:
            self.out(f"palignr {reg()}, {reg()}, {r.randrange(size * 2 + 2)}")
        elif k == 14:
            i = r.randrange(size // 2)
            self.out(r.choice([f"pextrw {r.choice(GPR)}, {reg()}, {i}", f"pinsrw {reg()}, {r.choice(GPR)}, {i}", f"pmovmskb {r.choice(GPR)}, {reg()}"]
                              + [f"movmskps {r.choice(GPR)}, {reg()}", f"movmskpd {r.choice(GPR)}, {reg()}", f"pextrb {r.choice(GPR)}, {reg()}, {i}", f"pinsrd {reg()}, {r.choice(GPR)}, {i & 3}", f"pextrd {r.choice(GPR)}, {reg()}, {i & 3}"] * x))
        elif k < 18:
            if x:
                load = r.random() < 0.5
                op, n, aligned = r.choice([("movdqa", 16, True), ("movaps", 16, True), ("movdqu", 16, False), ("movups", 16, False), ("lddqu", 16, False), ("movq", 8, False), ("movd", 4, False), ("movss", 4, False), ("movsd", 8, False),
                                           ("movlps", 8, False), ("movhps", 8, False), ("movlpd", 8, False), ("movhpd", 8, False), ("movntdq", 16, True)])
                load = load if op not in ("movntdq", "lddqu") else op == "lddqu"
                m = self.memory(n, aligned)
                self.out(f"{op} {reg()}, {m}" if load else f"{op} {m}, {reg()}")
            else:
                op, n = r.choice([("movq", 8), ("movq", 8), ("movd", 4), ("movntq", 8)])
                m = self.memory(n)
                self.out(f"{op} {reg()}, {m}" if r.random() < 0.5 and op != "movntq" else f"{op} {m}, {reg()}")
        elif k == 18:
            self.out(r.choice([f"movd {reg()}, {r.choice(GPR)}", f"movd {r.choice(GPR)}, {reg()}", f"movq {reg()}, {reg()}"] + ([f"movhlps {reg()}, {reg()}", f"movlhps {reg()}, {reg()}", f"movss {reg()}, {reg()}", f"movsd {reg()}, {reg()}"] if x
                               else [f"movq2dq xmm{r.randrange(8)}, {reg()}", f"movdq2q {reg()}, xmm{r.randrange(8)}"])))
        else:
            self.out(f"mov edi, data + {r.randrange(SIZE - 64)}", f"{'maskmovdqu' if x else 'maskmovq'} {reg()}, {reg()}")

    def mmx(self):
        self.wide("mm")

    def sse(self):
        self.wide("xmm")

    def real(self):  # numbers only: the bits of a NaN are free in WebAssembly
        r = self.r
        a, b = r.sample(range(8), 2)
        double = r.random() < 0.5
        p, table, scalar = ("d", "f64", 8) if double else ("s", "f32", 4)
        self.out(f"movaps xmm{a}, [{table} + {r.randrange(8) * 16}]", f"movaps xmm{b}, [{table} + {r.randrange(8) * 16}]")
        k = r.randrange(10)
        kind = r.choice(["p", "s"])
        if k < 4:
            self.out(f"{r.choice(['add', 'sub', 'mul', 'min', 'max'])}{kind}{p} xmm{a}, " + (f"xmm{b}" if r.random() < 0.7 else f"[{table} + {r.randrange(8) * 16}]"))
        elif k == 4:
            self.out(f"cmp{r.choice(['eq', 'lt', 'le', 'neq', 'nlt', 'nle', 'ord', 'unord'])}{kind}{p} xmm{a}, xmm{b}")
        elif k == 5:
            self.out(f"andp{p} xmm{b}, [size{p}]", f"sqrt{kind}{p} xmm{a}, xmm{b}")
        elif k == 6:
            self.out(f"{r.choice(['comis', 'ucomis'])}{p} xmm{a}, xmm{b}", f"set{r.choice(['c', 'z', 'a', 'be', 'p'])} {r.choice(R8)}")
            self.flags = set("CZSOPA")
        elif k == 7:
            self.out(r.choice([f"cvtts{p}2si {r.choice(GPR)}, xmm{a}", f"cvts{p}2si {r.choice(GPR)}, xmm{a}", f"cvtsi2s{p} xmm{a}, {r.choice(GPR)}", f"cvtps2pi mm{b}, xmm{a}", f"cvttps2pi mm{b}, xmm{a}", f"cvtpi2p{p} xmm{a}, mm{b}"]
                              if not double else [f"cvttsd2si {r.choice(GPR)}, xmm{a}", f"cvtsd2si {r.choice(GPR)}, xmm{a}", f"cvtpd2dq xmm{b}, xmm{a}", f"cvttpd2dq xmm{b}, xmm{a}", f"cvtdq2pd xmm{a}, xmm{b}", f"cvtsi2sd xmm{a}, {r.choice(GPR)}"]))
        elif k == 8:
            self.out(r.choice([f"cvtps2pd xmm{b}, xmm{a}", f"cvtps2dq xmm{b}, xmm{a}", f"cvttps2dq xmm{b}, xmm{a}", f"cvtdq2ps xmm{a}, xmm{b}", f"cvtss2sd xmm{b}, xmm{a}"] if not double else [f"cvtpd2ps xmm{b}, xmm{a}", f"cvtsd2ss xmm{b}, xmm{a}"]))
        else:
            self.out(r.choice([f"haddp{p} xmm{a}, xmm{b}", f"hsubp{p} xmm{a}, xmm{b}", f"addsubp{p} xmm{a}, xmm{b}", f"roundp{p} xmm{a}, xmm{b}, {r.randrange(4)}", f"rounds{p} xmm{a}, xmm{b}, {r.randrange(4)}", f"dpp{p} xmm{a}, xmm{b}, {r.getrandbits(8)}"]))

    def text(self, count, native):
        done = ["mov eax, 4", "mov ebx, 1", "mov ecx, answer", "mov edx, 4", "int 0x80", "mov eax, 1", "xor ebx, ebx", "int 0x80"] if native else ["mov ebx, [answer]", "hlt"]
        lines = ["finit", "mov ebp, data", "mov dword [rounds], 3"]
        for i, x in enumerate(GPR):
            lines.append(f"mov {x}, [data + {i * 4}]")
        for i in range(8):
            lines += [f"movdqa xmm{i}, [data + {i * 16 + 32}]", f"movq mm{i}, [data + {i * 8 + 200}]"]
        lines.append("again:")
        for s in self.steps[:count]:
            lines += s
        lines += ["dec dword [rounds]", "jnz near again"]
        lines += [f"mov [save + {i * 4}], {x}" for i, x in enumerate(GPR)]
        for i in range(8):
            lines += [f"movdqu [save + {i * 16 + 32}], xmm{i}", f"movq [save + {i * 8 + 160}], mm{i}"]
        lines += ["emms", "xor ebx, ebx", "mov esi, data", f"mov ecx, {(SIZE + 224) // 4}", "hash:", "rol ebx, 5", "xor ebx, [esi]", "imul ebx, ebx, 0x01000193", "add esi, 4", "dec ecx", "jnz hash", "mov [answer], ebx", *done]
        lines += ["align 8192", "data: db " + ", ".join(map(str, self.data)), "save: times 224 db 0", "f32: dd " + ", ".join(map(repr, self.floats)), "f64: dq " + ", ".join(map(repr, self.floats[:16])),
                  "sizes: times 4 dd 0x7fffffff", "sized: times 2 dq 0x7fffffffffffffff", "answer: dd 0", "rounds: dd 0"]
        return "\n".join(lines)


def native(folder, name, text):
    asm, obj, exe = (folder / (name + e) for e in (".s", ".o", ".elf"))
    asm.write_text("BITS 32\nglobal _start\nsection .program exec write align=8192\n_start:\n" + text + "\n")
    subprocess.run(["nasm", "-w-all", "-f", "elf32", asm, "-o", obj], check=True)
    subprocess.run(["ld", "-m", "elf_i386", "-T", folder / "script", obj, "-o", exe], check=True, capture_output=True)
    got = subprocess.run([exe], capture_output=True)
    if len(got.stdout) != 4:
        raise SystemExit(f"{name} ended with {got.returncode} on this computer's CPU")
    return int.from_bytes(got.stdout, "little")


def compare(command, options, programs):  # programs: (Program, steps). Gives the numbers of those that differ, with what was said.
    with tempfile.TemporaryDirectory() as t, ThreadPoolExecutor(os.cpu_count() // 2) as pool:
        root = Path(t)
        tests, own = root / "unittests/32Bit_ASM", root / "native"
        tests.mkdir(parents=True)
        own.mkdir()
        (own / "script").write_text("ENTRY(_start) SECTIONS { . = 0x10000; .program : { *(.program) } }")
        (root / "unittests/ASM/Includes").mkdir(parents=True)
        want = list(pool.map(lambda x: native(own, f"r{x[0]}", x[1][0].text(x[1][1], True)), enumerate(programs)))
        for i, (p, steps) in enumerate(programs):
            (tests / f"r{i}.asm").write_text(f'%ifdef CONFIG\n{{ "RegData": {{ "RBX": "{hex(want[i])}" }} }}\n%endif\n{p.text(steps, False)}\n')
        said = subprocess.run([*command, str(root), *options], capture_output=True, text=True).stdout
        if not re.search(r"\d+ passed", said):
            raise SystemExit(said[-2000:])
        return {int(i): why for i, why in re.findall(r"FAIL \S*/r(\d+)\.asm: (.*)", said)}


def main():
    command = sys.argv[1:5]
    command = [command[0], command[1], command[2], command[3]]
    count, seed = int((sys.argv[5:6] or ["400"])[0]), int((sys.argv[6:7] or ["1"])[0])
    kinds = (sys.argv[7:8] or ["integer,string,mmx,sse,real"])[0].split(",")
    options = sys.argv[8:]
    r = random.Random(seed)
    programs = [Program(r, kinds) for _ in range(count)]
    bad = compare(command, options, [(p, STEPS) for p in programs])
    print(f"{count - len(bad)} of {count} programs agree with this CPU")
    shown = {}
    for i in list(bad)[:12]:
        p = programs[i]
        parts = compare(command, options, [(p, n) for n in range(1, STEPS + 1)])
        if not parts:
            print(f"program {i}: {bad[i]}, but no part of it differs")
            continue
        n = min(parts)
        step = "; ".join(p.steps[n])
        shown.setdefault(re.sub(r"\d+", "#", p.steps[n][-1]), f"program {i}, step {n}: {step}    ({parts[n]})")
    print("\n".join(shown.values()))
    raise SystemExit(bool(bad))


if __name__ == "__main__":
    main()
