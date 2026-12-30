# SPDX-License-Identifier: GPL-3.0-only
"""Exercise crttest's exit status with a host C compiler and fake exports."""
from pathlib import Path
import os
import subprocess
import tempfile

source = Path(__file__).resolve().parents[1] / "wine/tests/crttest.c"
header = r"""
#include <string.h>
#include <stdlib.h>
typedef void *HMODULE;
static int count = 1;
static int fault(void) { return atoi(getenv("CRT_FAULT")); }
static int args(int *n, char ***a, char ***e, int expand, int *mode) {
    *n = 1;
    return fault() == 6 ? -1 : 0;
}
static HMODULE LoadLibraryA(const char *name) { return fault() == 1 ? NULL : &count; }
static void *GetProcAddress(HMODULE module, const char *name) {
    static void *stream = &count, *empty;
    if (!strcmp(name, "__argc")) return fault() == 4 ? NULL : &count;
    if (!strcmp(name, "__getmainargs")) return fault() == 5 ? NULL : (void *)args;
    if (!strncmp(name, "?cout@", 6)) {
        if (fault() == 2) return NULL;
        if (fault() == 3) return &empty;
    }
    return &stream;
}
"""
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    (root / "windows.h").write_text(header)
    exe = root / "crt"
    subprocess.run(["cc", "-std=c11", "-I", tmp, source, "-o", exe], check=True)
    failures = []
    for fault in range(8):
        cmd = [exe, "extra"] if fault == 7 else [exe]
        result = subprocess.run(cmd, env=dict(os.environ, CRT_FAULT=str(fault)), capture_output=True)
        if result.returncode != int(fault != 0):
            failures.append((fault, result.returncode))
    if failures:
        raise SystemExit(f"Unexpected exit codes (case, status): {failures}")
    print("Eight CRT status cases passed")
