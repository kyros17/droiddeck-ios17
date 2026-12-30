# SPDX-License-Identifier: GPL-3.0-only
"""Run with a path to the patched Mesa source dir. Never write through NULL."""
import os, subprocess, sys, tempfile
from pathlib import Path
src = Path(sys.argv[1]) / 'src'
buffer = (src / 'util/string_buffer.c').read_text()
header = (src / 'kosmickrisp/compiler/msl_private.h').read_text()
macros = header[header.index('#define P_IND(') if 'text_failed' not in header else header.index('#define P(ctx'):header.index('/* Perform type inference')]
prefix = r"""
#include <stdint.h>
#include <string.h>
#include <stdarg.h>
#include <stdlib.h>
#include <stdbool.h>
#include <stdio.h>
struct _mesa_string_buffer { char *buf; uint32_t length, capacity; };
struct context { struct _mesa_string_buffer *text; bool text_failed; unsigned indentlevel; };
#define unlikely(x) (x)
static int deny, retries;
#define reralloc_array_size(ctx,buf,elem,n) (deny ? NULL : realloc(buf,n))
#define _mesa_string_buffer_append(s,c) _mesa_string_buffer_append_len(s,c,strlen(c))
static int checked(char *p, size_t n, const char *fmt, va_list ap) {
    if ((uintptr_t)p < 262144) { retries++; return -1; }
    return vsnprintf(p,n,fmt,ap);
}
#undef vsnprintf
#define vsnprintf checked
"""
code = (prefix + buffer[buffer.index('static bool\nensure_capacity'):buffer.index('struct _mesa_string_buffer *\n_mesa_string_buffer_create')]
        + buffer[buffer.index('bool\n_mesa_string_buffer_append_len'):] + '\n' + macros + r"""
int main(void) {
    int bad = 0;
    for (int left=1; left<=4; left+=3) {
        struct _mesa_string_buffer s = {calloc(262144,1), 262144-left, 262144};
        if (!s.buf) return 2;
        char *saved=s.buf;
        struct context c = { &s, false, 0 };
        deny=1;
        P_IND(&c,"t%d = ", 123);
        printf("offset=%u null_retry=%d retained=%d failed=%d\n",
               s.length,retries,s.buf==saved,c.text_failed);
        bad |= retries || !c.text_failed || s.buf!=saved || s.length!=262144-left || saved[s.length]!=0;
        if (!s.buf) { free(saved); continue; }
        deny=0;
        P(&c,"partial");
        bad |= s.length!=262144-left;
        c.text_failed=false;
        P(&c,"t%d = ",123);
        bad |= c.text_failed || strcmp(s.buf+262144-left,"t123 = ")!=0;
        free(s.buf);
    }
    struct _mesa_string_buffer s = {calloc(8,1), 6, 8};
    char *saved=s.buf;
    struct context c = { &s, false, 1 };
    deny=1;
    P_INDENT(&c);
    bad |= !c.text_failed || s.buf!=saved;
    free(saved);
    return !!bad;
}
""")
with tempfile.TemporaryDirectory() as folder:
    exe = Path(folder)/'msl'
    subprocess.run([os.environ.get('CC','cc'),'-std=c11','-O1','-Wall','-Werror','-x','c','-','-o',exe],input=code.encode(),check=True)
    sys.exit(subprocess.run([exe]).returncode)
