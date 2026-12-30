"""Generate a standalone regression for the pinned data-view fallback.

python3 tools/test_data_view.py path/to/Madeira/build/ntdll-unix/virtual_ios.c > view.c
cc -O2 view.c -o view && ./view
"""
import ast
from pathlib import Path
import sys
import tempfile

source = Path(sys.argv[1]).read_text()
path = "build/ntdll-unix/virtual_ios.c"
changes = ast.parse((Path(__file__).resolve().parents[1] / "wine/changes.py").read_text())
start = "    mprotect( map_addr, map_size, PROT_READ | PROT_WRITE );\n    pread( fd, map_addr, size, offset );"
assert source.count(start) == 1
before, after = source.split(start)
# Apply just this rewrite twice, without changing a developer's Wine checkout.
with tempfile.TemporaryDirectory() as tmp:
    dest = Path(tmp) / path
    dest.parent.mkdir(parents=True)
    dest.write_text(source)
    swap = next(n for n in changes.body if isinstance(n, ast.FunctionDef) and n.name == "swap")
    scope = {"ROOT": Path(tmp)}
    exec(compile(ast.Module(body=[swap], type_ignores=[]), "changes.py", "exec"), scope)
    for node in changes.body:
        if not isinstance(node, ast.Expr) or not isinstance(node.value, ast.Call):
            continue
        call = node.value
        if getattr(call.func, "id", "") == "swap" and getattr(call.args[0], "value", "") == path:
            if start in (n.value for n in ast.walk(call) if isinstance(n, ast.Constant)):
                pairs = ast.literal_eval(call.args[1])
                scope["swap"](path, pairs)
                once = dest.read_text()
                scope["swap"](path, pairs)
                assert once == dest.read_text()
    result = dest.read_text()
    assert result.startswith(before) and result.endswith(after)

print(r"""
#include <assert.h>
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>

enum { STATUS_SUCCESS, STATUS_ACCESS_DENIED, STATUS_IN_PAGE_ERROR, STATUS_INVALID_PARAMETER };
enum { normal, denied, interrupted, split, failed };
static int mode, reads;
static int protect(void *p, size_t size, int prot) {
    assert(prot == (PROT_READ | PROT_WRITE));
    return mode == denied ? -1 : 0;
}
static ssize_t read_data(int fd, void *p, size_t n, off_t offset) {
    reads++;
    if (mode == interrupted && reads == 1) { errno = EINTR; return -1; }
    if (mode == failed && reads == 2) { errno = EIO; return -1; }
    if ((mode == split || mode == failed) && reads == 1) n = 2;
    return pread(fd, p, n, offset);
}

#define mprotect protect
#define pread read_data
static int fallback(int fd, char *map_addr, size_t size, off_t offset) {
    const size_t page_mask = 4095, map_size = size;
    const int for_image = 0, vprot = 0, VPROT_EXEC = 16;
""")
print(result[len(before):-len(after)])
print(r"""
    return STATUS_SUCCESS;
}
#undef pread

int main(void) {
    FILE *file = tmpfile();
    assert(file);
    int fd = fileno(file), bad = 0;
    char input[8194], saved[8194], buf[8194];
    for (int i = 0; i < sizeof input; i++) input[i] = (char)(1 + i % 127);
    assert(fwrite(input, 1, sizeof input, file) == sizeof input && !fflush(file));
    struct { int fault, fd; off_t offset; int expected; } cases[] = {
        {normal, fd, 2, STATUS_SUCCESS}, {denied, fd, 2, STATUS_ACCESS_DENIED},
        {interrupted, fd, 2, STATUS_SUCCESS}, {split, fd, 2, STATUS_SUCCESS},
        {failed, fd, 2, STATUS_IN_PAGE_ERROR}, {normal, -1, 2, STATUS_IN_PAGE_ERROR},
        {normal, fd, 4097, STATUS_SUCCESS}, {normal, fd, 4098, STATUS_IN_PAGE_ERROR},
        {normal, fd, 8194, STATUS_IN_PAGE_ERROR}, {normal, fd, -1, STATUS_INVALID_PARAMETER},
        {normal, fd, INT64_MAX - 1, STATUS_INVALID_PARAMETER}
    };
    for (int i = 0; i < sizeof cases / sizeof *cases; ++i) {
        memset(buf, 91, sizeof buf);
        mode = cases[i].fault;
        reads = 0;
        off_t off = cases[i].offset;
        int status = fallback(cases[i].fd, buf + 1, 8192, off);
        int ok = status == cases[i].expected && buf[0] == 91 && buf[8193] == 91;
        if (ok && !status) {
            size_t used = sizeof input - off;
            ok = !memcmp(buf + 1, input + off, used);
            for (size_t j = used; j < 8192; j++) ok &= !buf[j + 1];
        }
        if (mode == denied || cases[i].expected == STATUS_INVALID_PARAMETER) ok &= !reads;
        assert(pread(fd, saved, sizeof saved, 0) == sizeof saved && !memcmp(saved, input, sizeof input));
        printf("case=%d status=%d reads=%d ok=%d\n", i, status, reads, ok);
        bad += !ok;
    }
    fclose(file);
    return !!bad;
}
""")
