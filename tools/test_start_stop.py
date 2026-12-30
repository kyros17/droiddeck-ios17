# SPDX-License-Identifier: GPL-3.0-only
"""Run the Windows.m startup handoff with controlled bridge failures."""
from pathlib import Path
import subprocess
import sys
import tempfile

def program(text):
    a = text.index('        int bad = wineserver_start(place);')
    b = text.index('        note("windows: %s in %s:', a)
    return r"""
#include <stdio.h>
#include <stdbool.h>
static int mode, starts, joins, waits, wineserver_ready;
static int wineserver_start(const char *path) {
    wineserver_ready = mode != 2;
    return mode == 1 ? -1 : 0;
}
static int wine_process_start(const char *path) {
    starts++;
    return mode == 3 ? -2 : 0;
}
static void wineserver_stop(void) { joins++; }
static void give_room(void) {}
static void note(const char *format, int status) {}
#define usleep(us) ((void)++waits)
static int start(const char *place) {
""" + text[a:b] + r"""
    return bad;
}
int main(void) {
    int failures = 0;
    for (mode = 0; mode < 4; ++mode) {
        starts = joins = waits = 0;
        int rc = start("test");
        printf("mode=%d rc=%d starts=%d stops=%d waits=%d\n", mode, rc, starts, joins, waits);
        failures += rc != (mode == 0 ? 0 : mode == 3 ? -2 : -1);
        failures += starts != (mode == 0 || mode == 3);
        failures += joins != (mode == 3);
    }
    return !!failures;
}
"""

if __name__ == '__main__':
    root = Path(__file__).resolve().parents[1]
    source = program((root / 'wine/Windows.m').read_text())
    if sys.argv[1:] == ['--emit']:
        print(source)
    else:
        with tempfile.TemporaryDirectory() as folder:
            exe = Path(folder) / 'handoff'
            subprocess.run(['cc', '-x', 'c', '-', '-o', exe], input=source, text=True, check=True)
            subprocess.run([exe], check=True, timeout=5)
