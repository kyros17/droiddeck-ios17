// node fexwasm/test/masks.mjs path/to/helpers.wasm
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const memory = new WebAssembly.Memory({ initial: 65536, maximum: 65536, shared: true });
const module = new WebAssembly.Module(readFileSync(process.argv[2]));
const w = new WebAssembly.Instance(module, { env: { memory } }).exports;
const page = 32 << 20, wire = 16 << 20, result = 12 << 20;
const bytes = new Uint8Array(memory.buffer), header = new Uint32Array(memory.buffer, wire, 4);
const fields = new Uint16Array(memory.buffer, wire + 16, 2);
const sizes = new Uint32Array(memory.buffer, result, 4);
w.watchAll();
w.dirty(page, 16);
w.collect(wire, result);
assert.equal(sizes[0], 0);
for (let mask = 1; mask <= 0xffff; ++mask) {
    for (let i = 0; i < 16; ++i) if (mask & (1 << i)) bytes[page + i] ^= 1;
    w.collect(wire, result);
    assert.equal(sizes[0], 48);
    assert.equal(header[1], 1);
    assert.equal(fields[0], 0);
    assert.equal(fields[1], mask);
}
// Change every byte except one. The peer's independent write must survive.
bytes.fill(42, page, page + 16384);
bytes[page + 63] = 0;
w.collect(wire, result);
bytes[page + 63] = 99;
bytes[page + 64] = 0;
w.apply(wire, sizes[0], 1, 0);
assert.equal(bytes[page + 63], 99);
assert.equal(bytes[page + 64], 42);
