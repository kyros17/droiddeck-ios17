// How fast x87 code runs, round by round: the inner loops of a sound decoder. Build without SSE.
#include <stdio.h>
#include <windows.h>

static double ms(void) { LARGE_INTEGER c, f; QueryPerformanceCounter(&c); QueryPerformanceFrequency(&f); return (double)c.QuadPart * 1000 / f.QuadPart; }

static void __attribute__((noinline)) rotate(float *a, float *b, const float *t, int n) {
    for (int i = 0; i < n; i++, a += 2, b += 2, t += 2) {
        float x = b[0] - a[0], y = b[1] - a[1];
        b[0] = (a[0] + b[0]) * 0.5f;
        b[1] = (a[1] + b[1]) * 0.5f;
        a[0] = x * t[0] + y * t[1];
        a[1] = y * t[0] - x * t[1];
    }
}
// Too long for one block, as compilers unroll such loops.
static void __attribute__((noinline)) unrolled(float *a, float *b, const float *t, int n) {
#define STEP(k) { float x = b[k] - a[k], y = b[k + 1] - a[k + 1]; b[k] = (a[k] + b[k]) * 0.5f; b[k + 1] = (a[k + 1] + b[k + 1]) * 0.5f; a[k] = x * t[k] + y * t[k + 1]; a[k + 1] = y * t[k] - x * t[k + 1]; }
    for (int i = 0; i < n; i += 8, a += 16, b += 16, t += 16) { STEP(0) STEP(2) STEP(4) STEP(6) STEP(8) STEP(10) STEP(12) STEP(14) }
}
static double __attribute__((noinline)) sums(const float *a, int n) {
    double s = 0;
    for (int i = 0; i < n; i++) s += a[i] * a[i];
    return s;
}

int main(void) {
    static float a[1024], b[1024], t[1024];
    double total = 0;
    for (int i = 0; i < 1024; i++) { a[i] = (i * 37 % 101) / 101.0f; b[i] = (i * 53 % 97) / 97.0f; t[i] = i & 1 ? 0.6f : 0.8f; }
    for (int round = 0; round < 12; round++) {
        double s = ms();
        for (int i = 0; i < 1000; i++) rotate(a, b, t, 512);
        double r = ms();
        for (int i = 0; i < 1000; i++) unrolled(a, b, t, 512);
        double u = ms();
        for (int i = 0; i < 1000; i++) { b[i] = 0.25f; total += sums(b, 1024); };
        double e = ms();
        printf("guest: x87: round %d: rotate %.1f ns, unrolled %.1f ns, sum %.1f ns a step (%.3f)\n", round, (r - s) * 1e6 / 512000, (u - r) * 1e6 / 512000, (e - u) * 1e6 / 1024000, total);
        fflush(stdout);
    }
    printf("guest: done\n");
    return 0;
}
