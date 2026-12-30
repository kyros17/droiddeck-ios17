// Several guest threads at once through the real runtime: session.mjs <session> <helpers.wasm> [threads] [rounds]
import { execFileSync, spawn } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { createInterface } from "node:readline";
import { Worker, isMainThread, parentPort, workerData } from "node:worker_threads";
import { fileURLToPath } from "node:url";
import { borrower, pollAt, run, shelf, shelfFlags } from "../worker.mjs";

const program = `
BITS 32
org 10000h
again:
  mov ebx, ecx
  imul ebx, ebx, 0x01000193
  xor ebx, ebp
  push ecx
  push edi
  mov ecx, 256
  mov eax, ebx
  test ebx, 1
  jz slow
  rep stosd
  jmp filled
slow:
  mov [edi], eax
  add edi, 4
  dec ecx
  jnz slow
filled:
  pop edi
  lock inc dword [esi]
  mov [esi + 64 + ebp * 2], bl
  mov [edi + 0x90000], ebx
  mov dword [edi + 0x90004], 0
  lea eax, [ebp + 1]
  mov [edi + 0x80000], eax
  int 0x2e
  mov eax, ebx
  not eax
  xor ecx, ecx
check:
  cmp [edi + ecx * 4], eax
  jne wrong
  inc ecx
  cmp ecx, 256
  jne check
  cmp [esi + 64 + ebp * 2 + 1], al
  jne wrong
  cmp [edi + 0x90004], eax
  jne wrong
  mov eax, [edi + 0x90008]
  cmp [edi + 0xa0000], eax
  jne wrong
  mov eax, [edi + 0x90010]
  cmp [edi + 0xc0000], eax
  jne wrong
  mov eax, ebp
  shl eax, 4
  add eax, 18000h
  call eax
  cmp [edi + 0x9000c], edx
  jne wrong
  pop ecx
  dec ecx
  jnz again
  mov eax, 0x600d
  hlt
wrong:
  mov edx, [edi + ecx * 4]
  mov eax, 0xbad
  hlt
`;

if (!isMainThread) {
    const { thread, memory, helpers, file, pauses, flags } = workerData;
    const shared = borrower(flags, data => parentPort.postMessage(data));
    parentPort.on("message", data => shared.message(data));
    const fd = fs.openSync(file, "r+"), sleep = new Int32Array(new SharedArrayBuffer(4));
    await run(thread, memory, helpers, {
        shared,
        paused: () => Atomics.load(pauses, thread) && Atomics.exchange(pauses, thread, 0),
        read: (view, at) => fs.readSync(fd, view, 0, view.length, at),
        write: (view, at) => fs.writeSync(fd, view, 0, view.length, at),
        idle: spins => { if (spins > 200) Atomics.wait(sleep, 0, 0, 0.05); },
    });
} else {
    const [host, helpersPath, threads = "4", rounds = "2000"] = process.argv.slice(2);
    const dir = fs.mkdtempSync("/dev/shm/fexwasm-");
    fs.writeFileSync(path.join(dir, "p.asm"), program);
    execFileSync("nasm", [path.join(dir, "p.asm"), "-o", path.join(dir, "p.bin")]);
    const memory = new WebAssembly.Memory({ initial: 65536, maximum: 65536, shared: true });
    const web = new WebAssembly.Instance(new WebAssembly.Module(fs.readFileSync(helpersPath)), { env: { memory } }).exports;
    const helpers = new WebAssembly.Module(fs.readFileSync(helpersPath.replace(".wasm", "-worker.wasm")));
    web.watchAll();
    const flags = shelfFlags(), modules = shelf(flags);
    const counts = { made: 0, borrowed: 0 };
    const pauses = new Int32Array(new SharedArrayBuffer(256)), words = new Int32Array(memory.buffer);
    const child = spawn(host, [dir, path.join(dir, "p.bin"), threads, rounds, String(web.map() >>> 0)], { stdio: ["ignore", "pipe", "inherit"] });
    const limit = Number(process.env.LIMIT ?? 20);
    const timer = setTimeout(() => { console.log(`done FAILED: no end after ${limit} s`); child.kill("SIGKILL"); }, limit * 1000);
    createInterface({ input: child.stdout }).on("line", line => {
        const pause = line.match(/^pause (\d+)/);
        if (pause) { Atomics.store(pauses, Number(pause[1]), 1); Atomics.store(words, pollAt(Number(pause[1])), 1); return; }
        const open = line.match(/^open (\d+)/);
        if (!open) return console.log(line);
        const thread = Number(open[1]), w = new Worker(fileURLToPath(import.meta.url), { workerData: { thread, memory, helpers, pauses, flags, file: path.join(dir, open[1]) } });
        w.on("message", data => {
            if (data.unit) counts.made++;
            modules.message(thread, data, answer => { if (answer.module) counts.borrowed++; w.postMessage(answer); });
        })
            .on("error", e => { console.log("worker " + open[1] + ": " + (e.stack ?? e)); child.kill("SIGKILL"); });
    });
    child.on("close", code => { console.log(`${counts.made} modules compiled, ${counts.borrowed} borrowed`); clearTimeout(timer); fs.rmSync(dir, { recursive: true }); process.exit(code ?? 1); });
}
