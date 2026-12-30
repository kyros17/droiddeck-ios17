# Runtime: running translated code beside native Wine

Wine, its drivers and FEX's frontend stay native in the app. Only translated guest code runs in a hidden web view. Each guest thread has one worker there, and the two sides take turns, so one guest thread never runs on both at once.

## Where it plugs in

`BTCpuSimulateImpl` in FEX's `Source/Windows/WOW64/Module.cpp` calls `CTX->ExecuteThread`. The runtime replaces that one call with a loop:

1. Send the registers and memory changes to the worker, which calls `enter`.
2. The worker returns with a reason (`emit.h`): `Syscall` goes to FEX's `HandleSyscallImpl`, `Continue` with an unknown `rip` asks the translator for a module, `Stale` drops the modules made from changed code, `Break` raises the exception.
3. Repeat.

Wine's Unix side reports each change of a page's protection in the window (`Runtime::access`), which also covers mapping, committing and guard pages, and passes it write faults. Its lock for memory guards the runtime too.

`wine/` holds this connection: `patch.py` adds the reports to Wine's memory code and calls to FEX's module, `WebCpu.inc` is the loop above, and `host.mm` serves the page, starts one hidden web view for each 32-bit process and maps the channels. A program uses it when `FEXWASM=1` is set for it; without that, FEX's JIT runs as before. `FEXWASM_TRACE=1` logs every thread's crossings each 5 seconds and the last ones before an exception.

## Memory

A guest address is the same offset in the native 4 GB window and in the shared WebAssembly memory. Both hold a full copy, kept equal in units of 16 KB, the page size of iOS.

- **Guest stores** test one state byte per unit. Stores of a block that are near each other share one test. The first store to a clean unit copies it (its twin) and lists it. When a worker returns, listed units are compared with their twins and only the changed bytes are sent.
- **Native writes** are found by write protection. The fault handler, in Wine's Unix side, makes a twin and unprotects the unit. Units that keep changing stay unprotected and are compared at each crossing; the others are protected again.
- **Guest loads are not tested**, so whatever native code writes or maps is sent before the guest resumes.
- A change record is a 16-byte block with a mask of the bytes that changed. Both sides may therefore write different bytes of one unit at the same time.
- Batches of changes are numbered in each direction, and a side applies them in order before it continues. Without this a thread could run before it sees data that another thread's crossing picked up.
- Guard pages and protection are enforced when the change is applied natively, where Wine's own fault handling grows stacks. Such an access violation is reported late, at the next crossing.

- **Shared sections and files** are mapped at several addresses, by several processes and by Wine itself, for example the table of GDI handles. On iOS all of them are in one process, so all addresses of a page are write-protected together. A page is writable only while every web view that has it compares it.
- **What the GPU writes** no protection reports. So a Metal buffer is compared at every crossing from the first command on that lets the GPU write to it. A
  game can have thousands of buffers that it only reads.
- After a run of faults on neighbouring units, the next ones are opened ahead.
- What the guest changed is written through a second mapping of the page, so that the page itself stays protected. iOS counts such memory twice, so only the
  last 4096 of them are kept.
- **Pinned units** are compared at every crossing and never protected: thread and process data, which the fault handler itself needs, and the clock page. **Private units**, the signal stacks, are never sent.
- Threads that cross at the same time share one comparison: a thread that waited while a complete one began only waits for its batch.

The guest may not use `0xF0000000` and above, so a 32-bit program has at most 3.75 GB: twins, state bytes, lookup tables, thread states and the helpers' data live there. Wine keeps that range free.

## Channel

One file per thread in the web view's private storage, which the app maps shared. A worker reads and writes it with a `FileSystemSyncAccessHandle`. A round trip takes 4 to 5 microseconds on an iPhone 15 Plus. A side that waits spins briefly, then sleeps in short steps; after a long wait the app wakes the worker through the page.

## Modules

`helpers.wasm` holds the helpers' data and is instantiated once, by the page. Workers use `helpers-worker.wasm`, the same code without the data, because instantiating the data again would reset the state bytes that other threads rely on.

The workers of a process share compiled modules, so WebKit keeps their machine code once: the page holds them (`shelf` in `worker.mjs`) as long as a worker uses them. Function tables cannot be shared, so each worker has its own, with its own instances and lookup table from guest address to a way in: a table slot and the block to begin with.

Each module has a number. When guest code changes or its memory goes away, only the modules made from it are dropped: a worker gets their numbers before its next run and reuses their table slots. A block is translated once and belongs to one module; others jump to it through the lookup table. The address after a call is an entry of its own, because FEX decodes past calls and every return would otherwise translate the rest of the function again.

iOS ends a web page that takes about 2 GB, or earlier when the whole device runs short, which WebKit reports as a crash. Code that runs often takes about 8 bytes for each byte of WebAssembly. `Runtime::room` is what modules may take: what the guest's own memory leaves of 1.6 GB, and less when iOS has little left. A worker that needs more lets go of the modules it used least lately.

## Code that changes

Most code lies in memory that the program cannot write, and is translated once. Code in writable memory, which packed libraries and programs with a compiler of their own have, is compared with what was translated:

- At first before each instruction, as FEX does it for such pages. That is slow, but right for code that changes its own next instruction.
- After 200 blocks without a change the region leaves with `Warm` and is translated again. From then on each block compares all of its bytes once, when it begins.
- A difference leaves with `Stale`, and the region starts over.

Some games load and unload the same library for every shader. So a dropped unit keeps the bytes it was made from, up to 48 MB of units in all, and is used
again when the same bytes are back at the same address.

WebKit has a fixed amount of memory for compiled code and reports `Out of executable memory` when it is used up. The worker then drops everything it has, waits
for the garbage collector and gets the units again as it reaches them.

## x87

FEX computes x87 with 80 bits in software. Here a value is a double as long as a double holds it exactly, and the operation is one WebAssembly instruction when the result must be the same: with 53-bit precision and rounding to nearest, which is how Windows starts a thread, and a result in the normal range. Everything else goes to a helper, which still avoids the 80-bit code where it can. `test/x87_random.py` compares this with a build that only has the 80-bit code.

## Calls to OpenGL

Most OpenGL calls return nothing, so they wait in the worker and go along with the next crossing (`wine/later.py`, `wine/web/later.mjs`). Data that a call points to is copied into the queue. A buffer that is mapped for writing only keeps its address, so mapping it again, flushing and unmapping need no crossing; the written bytes are in the queue. A call that returns something, or that reads arrays from the program's own memory, crosses at once, after everything that waits.

## Stopping a loop

A unit goes back to being watched only when no worker still runs code that tested its state byte before. A worker in a long loop would hold that up, and all changed units would be compared at every crossing. So the others set its `poll` field, and loops and exits return to the worker's own dispatcher when it is set. FEX's loops inside one instruction, such as `rep movs`, have no guest address to go on from and are not stopped.

`run.mjs --poll` returns at every place where that can happen.

## Finding what is slow

With `FEXWASM_TRACE=1` the log has, every 5 seconds, a line for each thread with the time in guest code, in comparisons on both sides and in transfers, and one with the Windows calls that took longest. Numbers from 0x1000000 are functions of native libraries, in the order of the library's `unixlib.h` or thunks. A profile interrupts each thread every 5 ms and lists where it was, with the bytes of the code there. A file `Documents/windows/web/trace` on the phone turns
this on for every game. `wine/native_profile.py <log> <symbols> [call]` names the native functions in the log's samples.

## Without the unlock

The guest's x86 code never needs it, since WebKit compiles it. Wine's own ARM64 files, FEX's module and the app's libraries do not need it either when their
code comes from signed files (`wine/signed.py`):

- iOS runs a page only if it is an unchanged page of a signed file. A jump to any other page that exists ends the app at once, without a signal that Wine could
  catch. So nothing is copied and no jump is served: the code of each file is mapped from one signed library, `code.dylib`, to where the file lies, as on Windows.
- Such code can not be changed while it is loaded. It holds no addresses (`asm.h`), and it reads the thread block from thread slot 511, not x18, which iOS does
  not keep (`winnt.h`; `signed.py` changes what is left in assembly).
- FEX still makes its dispatcher, in ordinary memory. Nothing enters it.
- `code.dylib`, `libwindows.dylib` and `app.dylib` are signed on the computer with the certificate and the application identifier of the installed app.

iOS never unmaps code from a signed file once it was mapped to run. Those pages stay when a game ends (`Session.m`); the next game's files are mapped elsewhere.

Each file has a mark that has to match a library's. A file without one is loaded, but its code can not run, and the log says so.

Proton's files need no build of their own: `signed.py` takes `files/lib/wine/aarch64-windows` as Valve ships it, and the code goes to `proton.dylib`. The files
hold code for ARM64 programs and for x64 ones; the parts that are x64 code are left as they are. Only those of `wine/arm64.txt` are ours, as in the regular
start. On the phone both lie under `Documents/windows`: ours in `aarch64-windows`, Proton's in `prepared/lib/wine/aarch64-windows`.

Each program beside the first one (Steam's helper, services, the game itself) gets an image of ntdll of its own, with the same code pages and its own data.
Programs for x64 do not run this way yet: nothing in `arm64ec-windows` is prepared, so the helper programs are those for ARM64.
