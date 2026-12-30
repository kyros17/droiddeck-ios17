// Runs FEX's assembly tests through the translator: run.mjs <host> <helpers.wasm> <fex source> [--filter re] [--jobs n] [--blocks n] [--single] [-v]
import { spawn, execFileSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { Worker, isMainThread, workerData } from "node:worker_threads";
import { fileURLToPath } from "node:url";

const STATE = 0xfa000000, GDT = 0xfa002000, LOOKUP = 0xf9000000, EXTRA = STATE + 3072, CODE = 0x10000;
const GREGS = ["RAX", "RCX", "RDX", "RBX", "RSP", "RBP", "RSI", "RDI", "R8", "R9", "R10", "R11", "R12", "R13", "R14", "R15"];
const SUPPORTED = new Set(["SSE4.1", "SSSE3", "SSE4.2", "3DNOW", "SSE4A", "EMMI", "CLZERO", "MOVBE", "RAND"]);

const args = process.argv.slice(2);
const option = (name, fallback) => { const i = args.indexOf("--" + name); return i < 0 ? fallback : args[i + 1]; };

if (!isMainThread) {
    // Ends translated loops that run too long, by asking them to return.
    const { memory, beat } = workerData;
    const m = new Int32Array(memory), b = new Int32Array(beat);
    let last = -1;
    for (;;) {
        Atomics.wait(b, 1, 0, 4000);
        const now = Atomics.load(b, 0);
        if (now === last && Atomics.load(b, 2)) Atomics.store(m, (EXTRA + 4) / 4, 1);
        last = now;
    }
} else if (process.env.FEXWASM_SHARD) shard();
else main();

function list(source, filter) {
    const out = [];
    for (const [dir, is64] of [["ASM", true], ["32Bit_ASM", false]]) {
        const root = path.join(source, "unittests", dir);
        const skip = new Set(["Disabled_Tests", "Known_Failures"].flatMap(f => fs.existsSync(path.join(root, f)) ? fs.readFileSync(path.join(root, f), "utf8").split(/\r?\n/).filter(l => l && !l.startsWith("#")).map(l => l.replace(/^Test_(32Bit_)?/, "")) : []));
        const walk = d => {
            for (const e of fs.readdirSync(d, { withFileTypes: true })) {
                const p = path.join(d, e.name);
                if (e.isDirectory()) { if (e.name !== "Includes") walk(p); continue; }
                if (!e.name.endsWith(".asm")) continue;
                const rel = path.relative(root, p);
                if (skip.has(rel) || (filter && !filter.test(dir + "/" + rel))) continue;
                const text = fs.readFileSync(p, "utf8");
                const m = text.match(/%ifdef CONFIG\s*(\{[\s\S]*?\})\s*%endif/);
                if (!m) continue;
                let config;
                try { config = JSON.parse(m[1]); } catch { continue; }
                config = Object.fromEntries(Object.entries(config).map(([k, v]) => [k.toUpperCase(), v]));
                const features = config.HOSTFEATURES ?? [];
                if (features.some(f => !SUPPORTED.has(f.toUpperCase()))) continue;
                // Some need AVX without saying so, and the Linux system calls are not ours.
                if (/\bymm\d|^\s*v[a-z]+\s+xmm|VEX|\bsyscall\b|int 0x80|pclmul|aesenc|sha1/m.test(text + e.name)) continue;
                out.push({ name: dir + "/" + rel, file: p, config, is64, text });
            }
        };
        walk(root);
    }
    return out.sort((a, b) => a.name < b.name ? -1 : 1);
}

function main() {
    const n = Number(option("jobs", Math.min(10, os.cpus().length - 4)));
    const start = Date.now();
    let left = n, pass = 0;
    const failures = [];
    for (let i = 0; i < n; i++) {
        const p = spawn(process.execPath, [fileURLToPath(import.meta.url), ...args], { env: { ...process.env, FEXWASM_SHARD: i + "/" + n }, stdio: ["ignore", "pipe", "inherit"] });
        let text = "";
        p.stdout.on("data", d => text += d);
        p.on("close", code => {
            for (const line of text.split("\n")) {
                if (line.startsWith("ok ")) pass++;
                else if (line.startsWith("FAIL ")) failures.push(line.slice(5));
                else if (line) console.log(line);
            }
            if (code) failures.push("shard " + i + " ended with " + code);
            if (--left) return;
            for (const f of failures.sort()) console.log("FAIL " + f);
            console.log(`${pass} passed, ${failures.length} failed in ${((Date.now() - start) / 1000).toFixed(0)} s`);
            process.exit(failures.length ? 1 : 0);
        });
    }
}

function shard() {
    const [host, helpersPath, source] = args;
    const [index, total] = process.env.FEXWASM_SHARD.split("/").map(Number);
    const filter = option("filter"), verbose = args.includes("-v");
    const tests = list(source, filter && new RegExp(filter)).filter((_, i) => i % total === index);
    if (!tests.length) process.exit(0);
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), "fexwasm-"));
    const [to, from] = ["to", "from"].map(n => path.join(dir, n));
    execFileSync("mkfifo", [to, from]);
    const child = spawn("sh", ["-c", `exec "$0" < "$1" > "$2" 2> "$3"`, host, to, from, path.join(dir, "err")], { stdio: "ignore" });
    const out = fs.openSync(to, "w"), inp = fs.openSync(from, "r");
    const send = (...parts) => { for (const p of parts) for (let i = 0; i < p.length;) i += fs.writeSync(out, p, i); };
    const read = n => {
        const b = Buffer.alloc(n);
        for (let i = 0; i < n;) { const k = fs.readSync(inp, b, i, n - i, null); if (!k) throw new Error("the translator died"); i += k; }
        return b;
    };
    const u32 = (...v) => Buffer.from(new Uint32Array(v).buffer);
    const u64 = v => { const b = Buffer.alloc(8); b.writeBigUInt64LE(BigInt.asUintN(64, v)); return b; };
    const word = () => read(4).readUInt32LE();

    const memory = new WebAssembly.Memory({ initial: 65536, maximum: 65536, shared: true });
    const view = new DataView(memory.buffer), bytes = new Uint8Array(memory.buffer);
    const beat = new SharedArrayBuffer(16), pulse = new Int32Array(beat);
    new Worker(fileURLToPath(import.meta.url), { workerData: { memory: memory.buffer, beat } }).unref();
    const helpers = new WebAssembly.Instance(new WebAssembly.Module(fs.readFileSync(helpersPath)), new Proxy({}, {
        get: () => new Proxy({ memory }, { get: (t, k) => t[k] ?? (() => { throw new Error("helper import " + String(k)); }) }),
    }));
    helpers.exports.__wasm_call_ctors?.();
    const tracked = args.includes("--tracked"), poll = args.includes("--poll");
    const MAP = helpers.exports.map() >>> 0;
    const own = bytes.slice(0xf7000000, 0xf7000000 + 0x800), stack = helpers.exports.__stack_pointer.value;
    const damaged = () => {
        if (helpers.exports.__stack_pointer.value !== stack) return "the helpers' stack pointer moved";
        const i = own.findIndex((b, i) => b !== bytes[0xf7000000 + i]);
        if (i >= 0) { bytes.set(own, 0xf7000000); return "the helpers' data changed at +0x" + i.toString(16); }
    };
    const host32 = { // operations the native side answers
        cpuid: (at, f, l) => { send(Buffer.from("C"), u32(f, l)); bytes.set(read(16), at >>> 0); },
        xgetbv: (at, f) => { send(Buffer.from("X"), u32(f)); bytes.set(read(8), at >>> 0); },
        cycles: () => process.hrtime.bigint(),
        random: () => BigInt(Math.floor(Math.random() * 2 ** 52)),
    };
    const imports = { ...helpers.exports, ...host32 };
    const s = new WebAssembly.Global({ value: "i32" }, STATE | 0);
    send(Buffer.from("L"));
    const at = Object.fromEntries(["rip", "gregs", "xmm", "mm", "fs", "gs", "flags", "fcw"].map(k => [k, STATE + word()]));

    for (const t of tests) {
        let error;
        pulse[2] = 1;
        try { error = run(t) ?? damaged(); } catch (e) { error = String(e.message ?? e).split("\n")[0]; }
        pulse[2] = 0;
        Atomics.add(pulse, 0, 1);
        console.log(error ? "FAIL " + t.name + ": " + error : "ok " + t.name);
    }
    fs.closeSync(out);
    child.kill();
    fs.rmSync(dir, { recursive: true });
    process.exit(0);

    function run(t) {
        const asm = path.join(dir, "t.asm"), bin = path.join(dir, "t.bin");
        fs.writeFileSync(asm, (t.is64 ? "BITS 64\n" : "BITS 32\norg 10000h\nmov eax, 0x17\nmov ds, ax\nmov es, ax\n") + t.text + "\nret\n");
        execFileSync("nasm", ["-w-all", "-i", path.join(source, "unittests/ASM/Includes/"), "-i", path.dirname(t.file) + "/", asm, "-o", bin], { stdio: ["ignore", "ignore", "ignore"] });
        const code = fs.readFileSync(bin);
        const env = t.config.ENV ?? {};
        const flags = (t.is64 ? 1 : 0) | (args.includes("--single") ? 2 : 0) | (env.FEX_X87REDUCEDPRECISION === "1" ? 4 : 0) | (/SelfMod/.test(t.name) || args.includes("--checked") ? 8 : 0) | Number(option("warm", 200)) << 8;
        const size = (code.length + 4095) & ~4095;
        const wrap = a => Number(BigInt.asUintN(32, BigInt(a)));
        const used = [[0xe0000000, 0xa000], [0xe8000000 - 4096, 8192], [0xc0000000 - 4096, 12288], [CODE, size]];
        for (const [a, n] of Object.entries(t.config.MEMORYREGIONS ?? {})) used.push([wrap(a), Math.min((Number(n) + 4095) & ~4095, 0xf8000000 - wrap(a))]);
        for (const [a, n] of used) bytes.fill(0, a, a + n);
        bytes.fill(0, LOOKUP, LOOKUP + 0x80000);
        bytes.fill(0, STATE, STATE + 0x4000);
        if (option("poison")) bytes.fill(Number(option("poison")), 0xf7000000 + 0x1000, stack >>> 0);
        bytes.set(code, CODE);
        for (const [a, text] of Object.entries(t.config.MEMORYDATA ?? {})) {
            let p = wrap(a);
            for (let num of text.split(" ")) {
                if (text.startsWith("0x")) num = num.slice(2);
                num = num.replaceAll("_", "");
                for (; num.length; num = num.slice(0, -2)) bytes[p++] = parseInt(num.slice(-2), 16);
            }
        }
        send(Buffer.from("N"), u32(flags, tracked ? MAP : 0, Number(option("blocks", 16)), Number(option("instructions", 500)), GDT));
        bytes.set(read(word()), STATE);
        bytes.set(read(word()), GDT);
        view.setUint32(EXTRA + 20, LOOKUP, true);
        view.setBigUint64(at.rip, BigInt(CODE), true);
        if (!t.is64) view.setBigUint64(at.gregs + 4 * 8, 0xc0001000n, true);

        if (tracked) helpers.exports.watchAll();
        const before = tracked && [0xe0000000, CODE].map(a => [a, bytes.slice(a, a + 0x4000)]);
        const table = new WebAssembly.Table({ element: "anyfunc", initial: 65536 });
        const link = { e: { m: memory, t: table, s }, h: imports };
        const known = new Map();
        let next = 1, enter;
        for (let n = 0; ; n++) {
            const pc = view.getBigUint64(at.rip, true);
            if (n > 200000) return "too many returns to the dispatcher at 0x" + pc.toString(16);
            let slot = known.get(pc);
            if (slot === undefined) {
                const code = pc >= CODE && pc < CODE + size ? [[CODE, size]] : used;
                send(Buffer.from("T"), u32(code.length), ...code.flatMap(([a, n]) => [u32(a, n), bytes.slice(a, a + n)]), u64(pc));
                const length = word();
                if (length === 0xffffffff) return "translation: " + read(word()).toString();
                const made = read(length), entries = read(word() * 8), ways = entries.length / 8, wasm = made.subarray(ways * 4);
                if (verbose) fs.writeFileSync("/tmp/last.wasm", wasm);
                const instance = new WebAssembly.Instance(new WebAssembly.Module(wasm), { ...link, e: { ...link.e, b: new WebAssembly.Global({ value: "i32" }, next) } });
                enter = instance.exports.enter;
                let slots = 0;
                for (let i = 0; i < ways; i++) {
                    const e = entries.readBigUInt64LE(i * 8), way = next + made.readUInt32LE(i * 4);
                    slots = Math.max(slots, (way & 0xfffff) + 1);
                    if (!known.has(e)) {
                        known.set(e, way);
                        const key = Number(e & 0xffffffffn), h = ((key ^ (key >>> 16)) & 0xffff) >>> 0;
                        view.setUint32(LOOKUP + h * 8, key, true);
                        view.setUint32(LOOKUP + h * 8 + 4, way, true);
                    }
                }
                next = slots;
                slot = known.get(pc);
            }
            if (poll) view.setUint32(EXTRA + 4, 1, true); // --poll: return at every loop and exit
            enter(slot);
            const left = view.getUint32(EXTRA, true);
            if (left === 5) send(Buffer.from("W"), u64(view.getBigUint64(at.rip, true)));
            if (left === 4 || left === 5) { // changed code, or code to translate again: forget what was made from it
                known.clear();
                bytes.fill(0, LOOKUP, LOOKUP + 0x80000);
                continue;
            }
            const reason = view.getUint32(EXTRA, true);
            if (!poll && view.getUint32(EXTRA + 4, true)) return "ran for too long";
            if (reason === 3) break; // hlt
            if (reason) {
                const rip = Number(view.getBigUint64(at.rip, true) & 0xffffffffn);
                if (bytes[rip] === 0xf4) break;
                return `stopped for reason ${reason}, trap 0x${view.getUint32(EXTRA + 12, true).toString(16)} at 0x${rip.toString(16)}`;
            }
        }
        // With --tracked every write must have been announced.
        if (tracked) for (const [a, old] of before) {
            const now = bytes.subarray(a, a + 0x4000);
            if (bytes[MAP + (a >>> 14)] && Buffer.compare(old, now)) return "a write to 0x" + a.toString(16) + " was not announced";
        }
        return compare(t);
    }

    function compare(t) {
        const ignore = [t.config.IGNORE ?? []].flat();
        for (const [name, want] of Object.entries(t.config.REGDATA ?? {})) {
            if (ignore.includes(name)) continue;
            const values = [want].flat().map(v => BigInt.asUintN(64, BigInt(String(v).replaceAll("_", ""))));
            const key = name.toUpperCase();
            let base;
            if (GREGS.includes(key)) base = at.gregs + GREGS.indexOf(key) * 8;
            else if (key.startsWith("XMM")) base = at.xmm + Number(key.slice(3)) * 16;
            else if (key.startsWith("MM")) base = at.mm + Number(key.slice(2)) * 16;
            else if (key === "GS" || key === "FS") base = at[key.toLowerCase()];
            else return "unknown register " + name;
            for (let i = 0; i < Math.min(values.length, 2); i++) {
                const got = view.getBigUint64(base + i * 8, true);
                if (got !== values[i]) return `${name}[${i}] is 0x${got.toString(16)}, expected 0x${values[i].toString(16)}`;
            }
        }
    }
}
