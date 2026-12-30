// node fexwasm/test/messages.mjs
import assert from "node:assert/strict";
import { run } from "../worker.mjs";

// Empty Wasm helpers, no memory changes. Exercise the actual worker loop
// with a channel that records the bytes visible before each sequence write.
const helpers = new WebAssembly.Module(Uint8Array.of(
    0,97,115,109,1,0,0,0, 1,4,1,96,0,0, 3,2,1,0, 6,6,1,127,1,65,0,11,
    7,51,5, 15,...Buffer.from("__stack_pointer"),3,0, 5,...Buffer.from("apply"),0,0,
    5,...Buffer.from("begin"),0,0, 3,...Buffer.from("end"),0,0, 7,...Buffer.from("collect"),0,0,
    10,4,1,2,0,11));
const memory = new WebAssembly.Memory({ initial: 65536, maximum: 65536, shared: true });
const views = new Map();
const kinds = [17, 21, 18, 20, 16, 16, 19]; // Install miss, Forget, Part, Query, two Runs, Quit
const request = new Uint32Array(16), replies = [];
let index = 0, input, polls = 0;
await run(0, memory, helpers, {
    idle(spins) { assert.equal(spins, 0); },
    shared: { drop() {} },
    read(view, at) {
        if (!view.length) return;
        if (at === 64) {
            assert.equal(kinds[index], 16);
            assert.equal(view.length, 3168);
            if (input) assert.ok(input === view);
            input = view;
            view.fill(index === 4 ? 42 : 87, 0, 3001);
            return;
        }
        assert.equal(at, 0);
        if (view.length === 4) {
            // One stale poll before each publication.
            new Uint32Array(view.buffer, view.byteOffset, 1)[0] = polls++ % 2 ? index + 1 : index;
            return;
        }
        assert.equal(view.length, 64);
        request[0] = index + 1;
        request[1] = kinds[index];
        view.set(new Uint8Array(request.buffer));
    },
    write(view, at) {
        assert.equal(at, 4 << 20);
        if (views.has(view.length)) assert.equal(view, views.get(view.length));
        views.set(view.length, view);
        const [seq, kind] = new Uint32Array(view.buffer, 0, 2);
        if (view.length === 4) {
            assert.equal(replies.length, ++index);
            assert.equal(seq, index);
        } else {
            assert.equal(seq, index);
            replies.push([kind, view.length]);
            assert.equal(new Uint32Array(view.buffer)[9], 0); // no deferred calls or evictions
            if (kind === 0) {
                assert.equal(view[64], index === 4 ? 42 : 87);
                assert.equal(view[64 + 3000], view[64]);
            }
        }
    }
});
assert.deepEqual(replies, [[17,64], [21,64], [18,64], [20,64], [0,3232], [0,3232]]);
assert.equal(polls, kinds.length * 2);
