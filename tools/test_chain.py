# SPDX-License-Identifier: GPL-3.0-only
"""Compile the access-chain constructor from the same Mesa build. No GPU required."""
from pathlib import Path
import subprocess, sys, tempfile
root = Path(sys.argv[1]) / "src/compiler/spirv"
source = (root / "vtn_variables.c").read_text()
header = (root / "vtn_private.h").read_text()
ctor = source[source.index('static struct vtn_access_chain *\nvtn_access_chain_create'):]
ctor = ctor[:ctor.index('\n}')+2]
types = header[header.index('enum vtn_access_mode {'):header.index('enum vtn_variable_mode {')]
prefix = r"""
#include <stddef.h>
#include <stdlib.h>
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#include <setjmp.h>
enum gl_access_qualifier {none};
struct vtn_builder { int deny; };
static jmp_buf unwind;
#define MAX2(a,b) ((a) > (b) ? (a) : (b))
#define vtn_zalloc_size(b,size) ((b)->deny ? NULL : calloc(1, size))
#define vtn_fail_if(x,...) do { if (x) longjmp(unwind,1); } while (0)
"""
# Observe the invalid destination without attempting to write to it.
ctor = ctor.replace('chain->length = length;', 'if (!chain) return NULL; chain->length = length;')
code = prefix + types + ctor + r"""
int main(void) {
    struct vtn_builder b={0};
    for (unsigned n=0; n<5; n++) {
        struct vtn_access_chain *c=vtn_access_chain_create(&b,n);
        if (!c || c->length!=n) return 2;
        free(c);
    }
    b.deny=1;
    printf("array_offset=%zu ",offsetof(struct vtn_access_chain,ptr_as_array));
    if (setjmp(unwind)) { puts("rejected=1"); return 0; }
    if (!vtn_access_chain_create(&b,2)) { puts("rejected=0"); return 1; }
    return 2;
}
"""
with tempfile.TemporaryDirectory() as folder:
    exe = Path(folder)/'chain'
    subprocess.run(['cc','-std=c11','-O1','-Wall','-Werror','-x','c','-','-o',exe],input=code.encode(),check=True)
    sys.exit(subprocess.run([exe]).returncode)
