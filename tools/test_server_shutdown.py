# SPDX-License-Identifier: GPL-3.0-only
"""Exercise the injected Wine stop loop with a clock crossing during a pass."""
import ast
from pathlib import Path
import subprocess
import tempfile

def program(source):
    # Extract the actual edits without running the container build.
    files = {}
    for node in ast.parse(source).body:
        if not isinstance(node, ast.Expr) or not isinstance(node.value, ast.Call):
            continue
        call = node.value
        if isinstance(call.func, ast.Name) and call.func.id == 'swap' and \
                getattr(call.args[0], "value", None) == 'build/wineserver/fd_ios.c':
            for old, new in ast.literal_eval(call.args[1]):
                files[old] = new
    loop = """        while (active_users)
        {
            /* Check stop flag */
            if (g_wineserver_should_stop)
            {
                break;
            }
            tick();
        }"""
    for old, new in files.items():
        loop = loop.replace(old, new)
    assert 'end_all_programs(' in loop
    return """
#include <stdio.h>
#define CLOCK_MONOTONIC 1
#define clock_gettime_nsec_np(clock) fake_ns
static unsigned long long fake_ns;
static int passes, finals, flushed, skipped, starting;
static int g_wineserver_should_stop = 1, active_users = 1;
volatile int stop_programs_wanted;
void stop_programs(void) {}
void end_all_programs(int last) {
    ++passes;
    if (last) { ++finals; starting = 0; }
    fake_ns += 2000000;
}
void flush_registry(void) { ++flushed; skipped += starting; }
static void tick(void) {
    fake_ns += passes == 1 ? 497000000 : 1000000;
    if (passes > 4) active_users = 0;
}
static void shutdown_loop(void) {
""" + loop + """
}
int main(void) {
    int errors = 0;
    for (int i = 0; i < 2; ++i) {
        fake_ns += 1000000000;
        passes = finals = flushed = skipped = 0;
        starting = 1;
        shutdown_loop();
        printf("session %d: passes=%d terminal=%d flushes=%d skipped=%d\\n",
               i+1, passes, finals, flushed, skipped);
        errors += passes != 3 || finals != 1 || flushed != 1 || skipped;
    }
    return errors;
}
"""

if __name__ == '__main__':
    text = (Path(__file__).resolve().parents[1] / 'wine/changes.py').read_text()
    with tempfile.TemporaryDirectory() as directory:
        exe = Path(directory) / 'stop'
        subprocess.run(['cc', '-std=c11', '-Wall', '-Werror', '-x', 'c', '-', '-o', exe],
                       input=program(text), text=True, check=True)
        subprocess.run([exe], timeout=5, check=True)
