// SPDX-License-Identifier: GPL-3.0-only
#import "../wine/Vulkan.m"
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
static _Atomic int live, peak, serial;
static int freed;
@interface Scratch : NSObject { char payload[65536]; }
@end
@implementation Scratch
- (id)init {
    if ((self = [super init])) {
        memset(payload, 1, sizeof payload);
        int n = ++live, old = peak;
        while (old < n && !atomic_compare_exchange_weak(&peak, &old, n)) {}
    }
    return self;
}
- (void)dealloc { --live; }
@end
static VkResult compile(VkPipeline *out) {
    CFAutorelease((__bridge_retained CFTypeRef)[Scratch new]);
    int i = ++serial;
    out[0] = (VkPipeline)(uintptr_t)(2*i);
    if (!(i % 4)) return VK_ERROR_OUT_OF_HOST_MEMORY;
    out[1] = (VkPipeline)(uintptr_t)(2*i+1);
    return VK_SUCCESS;
}
#define FAKE(K) static VkResult make##K(VkDevice dev, VkPipelineCache cache, uint32_t n, const Vk##K##PipelineCreateInfo *info, const VkAllocationCallbacks *a, VkPipeline *out) { return compile(out); }
FAKE(Graphics)
FAKE(Compute)
static void drop(VkDevice d, VkPipeline p, const VkAllocationCallbacks *a) { freed++; }
int main(void) { @autoreleasepool {
    for (int pass = 0; pass < 2; pass++) {
        struct device *d = setup();
        d->CreateGraphicsPipelines = makeGraphics;
        d->CreateComputePipelines = makeCompute;
        d->DestroyPipeline = drop;
        dispatch_apply(4, dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^(size_t thread) {
            @autoreleasepool {
                for (int i = 0; i < 48; i++) {
                    VkPipeline v[2];
                    VkResult r = i%2 ? create_graphics(d->device,NULL,2,NULL,NULL,v) : create_compute(d->device,NULL,2,NULL,NULL,v);
                    assert(v[0] && (v[1] ? r == VK_SUCCESS : r == VK_ERROR_OUT_OF_HOST_MEMORY));
                }
            }
        });
        assert(!live && drop_device(d) == 336);
    }
    printf("calls=%d peakScratch=%d destroyed=%d sessions=%d\n", (int)serial,(int)peak,freed,destroyed);
    return peak > 4 || freed != 672 || destroyed != 2;
}}
