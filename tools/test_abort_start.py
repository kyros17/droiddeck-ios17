# SPDX-License-Identifier: GPL-3.0-only
"""Build the production fragment against controlled failure injection. Pass a checkout and output .m."""
import sys
from pathlib import Path
root = Path(sys.argv[1])
s = (root/'wine/Session.m').read_text()
w = (root/'wine/Windows.m').read_text()
def between(text, start, end):
    return text[text.index(start):text.index(end, text.index(start))]
source = '''#import <Foundation/Foundation.h>
#import <os/lock.h>
#import <malloc/malloc.h>
#import <objc/runtime.h>
#include <pthread.h>
#include <fcntl.h>
#include <unistd.h>
#include <assert.h>
#define REAL(f) f
static void note(const char *format, ...) {}
'''
source += '''
static bool over;
static int helpers, loops[2], files_before, standard[3], restores, zones;
static malloc_zone_t *heap;
static void destroy(malloc_zone_t *z) {
    assert(z && zones > 0);
    malloc_destroy_zone(z);
    zones--;
}
#define malloc_destroy_zone destroy
static void restore(void) { restores++; }
static int pools;
static bool code_pool(void) { pools++; return false; }
static char *copy_prefix(const char *s) { return restores % 2 ? NULL : strdup(s); }
static int open_files(void) {
    int n=0;
    for (int i=0;i<256;i++) n += fcntl(i,F_GETFD) >= 0;
    return n;
}
''' + between(s,'static size_t drop_heap','// Files.') + '''
static bool attempt(const char *prefix) {
''' + between(s,'    over = false; helpers = 0;', 'extern void thread_where(').split('    return true;')[0] + '''
    zones++;
''' + between(w,'    char *place = strdup(prefix);' if 'if (!place || !code_pool())' in w else '    if (!code_pool())','    NSString *documents').replace('strdup(prefix)', 'copy_prefix(prefix)') + '''
    return true;
}
''' + (between(s,'void session_abort_start(void)', 'extern void thread_where(') if 'void session_abort_start' in s else '') + '''
int main(void) { @autoreleasepool {
    int base = open_files();
    for (int i=0;i<12;i++) if (attempt("test")) return 2;
    int delta = open_files()-base;
    printf("failed=12 extraFDs=%d zones=%d restored=%d poolCalls=%d\\n",delta,zones,restores,pools);
    return delta || zones || restores!=12 || pools!=6;
}}
'''
Path(sys.argv[2]).write_text(source)
