// node fexwasm/test/collect.mjs
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";

// A fresh WeakRef or a successful deref keeps the target alive for this
// turn. Model that rule without relying on the timing of a real GC.
const text = readFileSync(new URL("../wine/web/thread.mjs", import.meta.url), "utf8");
const collect = text.slice(text.indexOf("async count =>"), text.indexOf("},\n            read:") + 1);
for (const goal of [1, 2, Infinity]) {
    let held = true, live = true, attempts = 0, places = 0, turns = 0;
    const run = runInNewContext(collect, {
        WeakRef: class { deref() { held = live; return live ? {} : undefined; } },
        ArrayBuffer: class {
            constructor(size) {
                assert.equal(size, 64 << 20);
                ++attempts;
                if (goal === Infinity) throw new RangeError();
                if (!held && turns >= goal) live = false;
            }
        },
        setTimeout(done, ms) {
            if (!ms) ++turns;
            held = false;
            done();
        },
        performance, bells: new Int32Array(4),
        WebAssembly: { Module: WebAssembly.Module, Instance: class { constructor() { ++places; } } },
    });
    await run(7);
    assert.equal(places, 7);
    assert.equal(attempts, goal === 1 ? 2 : goal === 2 ? 10 : 20);
    assert.equal(turns, Math.min(goal, 20));
}
