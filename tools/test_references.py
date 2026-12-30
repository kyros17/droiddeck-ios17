# SPDX-License-Identifier: GPL-3.0-only
"""Build the production fragment with simulated Metal object addresses. Pass a checkout and output .m."""
import sys
from pathlib import Path
root = Path(sys.argv[1])
s = (root/'wine/Session.m').read_text()
def between(text, start, end):
    return text[text.index(start):text.index(end, text.index(start))]
source = '''#import <Foundation/Foundation.h>
#import <os/lock.h>
#import <malloc/malloc.h>
#import <objc/runtime.h>
#include <pthread.h>
#include <unistd.h>
#include <assert.h>
#define REAL(f) f
static void note(const char *format, ...) {}
'''
source += between(s, 'enum { OBJECTS', '// Threads.') + '''
static int ended;
static void finish(void *p) { ended++; }
static void nested(void *p) {
    metal_ended((void *)(uintptr_t)(2 * OBJECTS * 16));
    ended++;
}
int main(void) { @autoreleasepool {
    for (uintptr_t i=1; i<=OBJECTS*3/4; i++) {
        void *p = (void *)(i << 4);
        metal_owned(p);
        metal_released(p);
    }
    int occupied = objects_used;
    for (int i=0;i<32;i++) metal_made((void *)((uintptr_t)(OBJECTS-64+i)<<4),finish);
    int first = release_objects();
    // Force collisions across the end of the array, retain twice and remove alternate keys.
    uintptr_t base = 1;
    while ((base*0x9E3779B1u)%OBJECTS != OBJECTS-3) base++;
    for (int i=0; i<64; i++) {
        void *p = (void *)((base+i*OBJECTS)<<4);
        metal_made(p,finish);
        if (i%2) metal_made(p,finish);
    }
    for (int i=0; i<64; i++) {
        void *p = (void *)((base+i*OBJECTS)<<4);
        metal_ended(p);
        if (i%2) metal_made(p,finish);
    }
    int second = release_objects();
    // The first destructor releases the next object before the sweep reaches it.
    metal_made((void *)(uintptr_t)(OBJECTS * 16),nested);
    metal_made((void *)(uintptr_t)(2 * OBJECTS * 16),finish);
    metal_made((void *)(uintptr_t)(3 * OBJECTS * 16),finish);
    int third = release_objects();
    printf("nested=%d ",third);
    printf("occupied=%d recovered=%d collision=%d end=%d\\n", occupied,first,second,ended);
    return occupied || first!=32 || second!=32 || third!=2 || ended!=66 || objects_used;
}}
'''
Path(sys.argv[2]).write_text(source)
