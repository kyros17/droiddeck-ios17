// Code written through one view of a section and run through another, as runtimes that never make a page both writable and
// executable do (.NET, Diablo II: Resurrected's loader). Built by build.sh here; prints "ok" or "FAILED" for each case.
#include <windows.h>
#include <stdio.h>
#include <string.h>

#define SIZE 0x100000

// flush: as a runtime would, at the address it runs. x86 needs none, and many programs make none.
static void put(unsigned char *write, unsigned char *exec, int value, int flush) {
    unsigned char code[] = {0xB8, 0, 0, 0, 0, 0xC3};  // mov eax, value; ret
    memcpy(code + 1, &value, 4);
    memcpy(write, code, sizeof(code));
    if (flush) FlushInstructionCache(GetCurrentProcess(), exec, sizeof(code));
}

static int failed;

static void run(const char *name, unsigned char *write, unsigned char *exec, size_t at, int value, int flush) {
    printf("dualmap: %s ...\n", name);
    fflush(stdout);
    put(write + at, exec + at, value, flush);
    int (*f)(void) = (int (*)(void))(void *)(exec + at);
    int got = f();
    if (got != value) failed = 1;
    printf("dualmap: %s %s (%d, wanted %d)\n", name, got == value ? "ok" : "FAILED", got, value);
    fflush(stdout);
}

int main(void) {
    unsigned char *one = VirtualAlloc(NULL, SIZE, MEM_RESERVE | MEM_COMMIT, PAGE_EXECUTE_READWRITE);
    if (one) {
        run("one view", one, one, 0x100, 41, 1);
        run("one view, written again without a flush", one, one, 0x100, 40, 0);
    }

    HANDLE section = CreateFileMappingA(INVALID_HANDLE_VALUE, NULL, PAGE_EXECUTE_READWRITE, 0, SIZE, NULL);
    unsigned char *write = section ? MapViewOfFile(section, FILE_MAP_WRITE, 0, 0, 0) : NULL;
    unsigned char *exec = section ? MapViewOfFile(section, FILE_MAP_READ | FILE_MAP_EXECUTE, 0, 0, 0) : NULL;
    if (!write || !exec) { printf("dualmap: no views, error %lu FAILED\n", GetLastError()); return 1; }
    run("two views", write, exec, 0x100, 42, 1);
    run("two views, more code later", write, exec, 0x8000, 43, 1);
    run("two views, code written again", write, exec, 0x100, 44, 1);
    run("two views, written again without a flush", write, exec, 0x100, 46, 0);

    HANDLE later = CreateFileMappingA(INVALID_HANDLE_VALUE, NULL, PAGE_EXECUTE_READWRITE | SEC_RESERVE, 0, SIZE, NULL);
    write = later ? MapViewOfFile(later, FILE_MAP_WRITE, 0, 0, 0) : NULL;
    exec = later ? MapViewOfFile(later, FILE_MAP_READ | FILE_MAP_EXECUTE, 0, 0, 0) : NULL;
    if (!write || !exec || !VirtualAlloc(write, 0x10000, MEM_COMMIT, PAGE_READWRITE) || !VirtualAlloc(exec, 0x10000, MEM_COMMIT, PAGE_EXECUTE_READ)) {
        printf("dualmap: no reserved views, error %lu FAILED\n", GetLastError());
        return 1;
    }
    run("committed after mapping", write, exec, 0x100, 45, 1);
    printf("dualmap: done\n");
    return failed;
}
