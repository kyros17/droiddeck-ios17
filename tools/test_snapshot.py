# SPDX-License-Identifier: GPL-3.0-only
"""Exercise Wine's initial variable snapshot with deterministic allocation failures on macOS."""
from pathlib import Path
import subprocess
import sys
import tempfile


def program(source):
    start = source.index('static struct saved {')
    body = source[start:source.index('static int open_files(', start)]
    return r'''
#import <Foundation/Foundation.h>
#include <mach/mach.h>
#include <assert.h>
#include <stdlib.h>
#include <string.h>

static unsigned char data[8192] __attribute__((aligned(16384)));
static struct { uint64_t from, to; } code[16];
static int codes, calls, fail, live;
static bool unclean;
static void note(const char *fmt, ...) {}
static bool zeros(const char *p, size_t n) { return !n || (!*p && !memcmp(p,p+1,n-1)); }
static void *resize(void *p, size_t size) {
    if (++calls == fail) return NULL;
    if (!p) live++;
    void *v = realloc(p,size);
    assert(v);
    return v;
}
static void dispose(void *v) { if (v) live--; free(v); }
#define realloc resize
#define malloc(n) resize(NULL,n)
#define free dispose
#define __dso_handle data
''' + body + r'''
#undef __dso_handle
#undef free
#undef malloc
#undef realloc
int main(int argc, char **argv) {
    @autoreleasepool {
        assert(argc == 2);
        fail = atoi(argv[1]);
        memset(data, 17, sizeof data);
        NSString *path = [NSTemporaryDirectory() stringByAppendingPathComponent:NSUUID.UUID.UUIDString];
        NSMutableString *text = [NSMutableString stringWithString:@"code 0 1\n"];
        for (int i=0; i<4097; i++) [text appendFormat:@"%x 1\n",i];
        assert([text writeToFile:path atomically:YES encoding:NSUTF8StringEncoding error:nil]);
        save_variables(path);
        assert([NSFileManager.defaultManager removeItemAtPath:path error:nil]);
        if (fail) {
            assert(calls == fail && unclean && !saved && !pieces && !codes && !live);
        } else {
            assert(!unclean && pieces == 4097 && codes == 1);
            memset(data, 23, 4097);
            restore_variables();
            for (int i=0; i<pieces; i++) {
                assert(data[i] == 17);
                dispose(saved[i].was);
            }
            dispose(saved);
            assert(!live);
        }
        printf("failure=%d allocations=%d live=%d blocked=%d\n", fail, calls, live, unclean);
    }
}
'''


if __name__ == '__main__':
    src = program((Path(__file__).resolve().parents[1]/'wine/Session.m').read_text())
    if sys.argv[1:] == ['--emit']:
        print(src)
    else:
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp)/'snapshot'
            subprocess.run(['clang', '-x','objective-c','-fobjc-arc','-framework','Foundation',
                            '-', '-o', exe], input=src, text=True, check=True)
            for fail in (1, 3, 4098, 0):
                subprocess.run([exe, str(fail)], check=True)
