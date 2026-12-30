// SPDX-License-Identifier: GPL-3.0-only
#include <os/lock.h>
#include <time.h>
#include <stdatomic.h>
static _Atomic unsigned locks;
static void acquire(os_unfair_lock_t p) {
    os_unfair_lock_lock(p);
#ifndef TIMED
    atomic_fetch_add_explicit(&locks, 1, memory_order_relaxed);
#endif
}
#define os_unfair_lock_lock acquire
#import "../wine/Vulkan.m"
#undef os_unfair_lock_lock
#include <stdatomic.h>
int gpu_lost;
PFN_vkVoidFunction vkGetInstanceProcAddr(VkInstance instance, const char *name) { return NULL; }
static int destroyed;
static void end_device(VkDevice d, const VkAllocationCallbacks *a) { destroyed++; }
static struct device *setup(void) {
    struct device *d = devices;
    *d = (struct device){ .device = (VkDevice)1, .made = CFDictionaryCreateMutable(NULL, 0, NULL, NULL),
                          .DestroyDevice = end_device };
    return d;
}

static _Atomic uintptr_t serial;
static unsigned freed;
static VkResult compile(uint32_t n, VkPipeline *out) {
    uintptr_t start = atomic_fetch_add(&serial, n);
    for (unsigned i = 0; i < n; i++) {
        if (n > 1 && i % 4 == 0) continue;
        out[i] = (VkPipeline)(start + i + 1);
    }
    return n == 1 ? VK_SUCCESS : VK_ERROR_OUT_OF_HOST_MEMORY;
}
#define FAKE(K) static VkResult make##K(VkDevice dev, VkPipelineCache cache, uint32_t n, const Vk##K##PipelineCreateInfo *info, const VkAllocationCallbacks *a, VkPipeline *out) { return compile(n,out); }
FAKE(Graphics)
FAKE(Compute)
static void drop(VkDevice d, VkPipeline p, const VkAllocationCallbacks *a) { assert(p); freed++; }
int main(void) { @autoreleasepool {
    for (int i = 0; i < 2; i++) for (int trial = 0; trial < 7; trial++) {
        struct device *d = setup();
        d->CreateGraphicsPipelines = makeGraphics;
        d->CreateComputePipelines = makeCompute;
        d->DestroyPipeline = drop;
        unsigned width = i ? 16 : 1;
        serial = locks = freed = 0;
        uint64_t start = clock_gettime_nsec_np(CLOCK_PROCESS_CPUTIME_ID);
        dispatch_apply(4, dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^(size_t thread) {
            for (int j = 0; j < 512; j++) {
                VkPipeline v[16];
                VkResult r = j%2 ? create_graphics(d->device,NULL,width,NULL,NULL,v) : create_compute(d->device,NULL,width,NULL,NULL,v);
                assert(r == (width == 1 ? VK_SUCCESS : VK_ERROR_OUT_OF_HOST_MEMORY));
                assert(width == 1 || (!v[0] && !v[4] && v[15]));
            }
        });
        uint64_t elapsed = clock_gettime_nsec_np(CLOCK_PROCESS_CPUTIME_ID) - start;
        unsigned calls = locks;
#ifndef TIMED
        assert(calls == 2048);
#endif
        int expected = 2048 * (i ? 12 : 1);
        assert(drop_device(d) == expected && freed == expected);
        printf("width=%u locks=%u freed=%u ns=%llu\n", width, calls, freed, elapsed);
    }
    return destroyed != 14;
}}
