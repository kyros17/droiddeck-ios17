// node fexwasm/test/owners.mjs
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";
import { shelf, shelfFlags } from "../worker.mjs";

// Run the page's actual startup handler without loading a WebView or an OPFS channel.
const page = readFileSync(new URL("../wine/web/page.mjs", import.meta.url), "utf8");
const flags = shelfFlags(), workers = [], window = {};
class Worker {
    constructor() { workers.push(this); }
    postMessage(data) { this.answer = data; }
    terminate() { this.closed = true; }
    send(data) { this.onmessage({ data }); }
}
runInNewContext(page.slice(page.indexOf("window.start ="), page.indexOf("const words =")), {
    Worker, window, flags, modules: shelf(flags), p: 1, memory: {}, helpers: {}, bells: {},
});
window.start(3);
const old = workers[0];
const module = new WebAssembly.Module(Uint8Array.of(0,97,115,109,1,0,0,0));
old.send({ unit: 7, module });
old.send({ unit: 8, module });
window.start(3);
const next = workers[1];
next.send({ want: 7 });
assert.equal(next.answer.module, module);
old.send("over");
assert.ok(old.closed);
assert.equal(flags[8], 0);
assert.equal(flags[7], 1);
window.start(4);
workers[2].send({ want: 7 });
assert.equal(workers[2].answer.module, module);
next.send({ drop: [7] });
assert.equal(flags[7], 1);
workers[2].send("over");
assert.equal(flags[7], 0);
next.send("over");
console.log("reused slot, late exit, explicit drop and last owner passed");
