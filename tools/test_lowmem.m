// SPDX-License-Identifier: GPL-3.0-only
// Intercept failed snapshots instead of dereferencing a null array on the baseline.
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <setjmp.h>
static jmp_buf escape;
static int fail, allocations;
static void *allocate_array(size_t n) { return ++allocations == fail ? NULL : calloc(1, n); }
static void snapshot(CFDictionaryRef table, const void **keys, const void **values) {
    if (!keys || !values) longjmp(escape, 1);
    CFDictionaryGetKeysAndValues(table, keys, values);
}
#define malloc allocate_array
#define CFDictionaryGetKeysAndValues snapshot
#import "../wine/Vulkan.m"
#undef CFDictionaryGetKeysAndValues
#undef malloc
int gpu_lost;
static int step;
static VkResult idle(VkDevice d) { return VK_SUCCESS; }
static void pipeline(VkDevice d, VkPipeline p, const VkAllocationCallbacks *a) {
    assert(step++ == 0 && p == (VkPipeline)1);
}
static void memory(VkDevice d, VkDeviceMemory m, const VkAllocationCallbacks *a) {
    assert(step++ == 1 && m == (VkDeviceMemory)2);
}
static void device(VkDevice d, const VkAllocationCallbacks *a) { assert(step++ == 2); }
static void surface(VkInstance i, VkSurfaceKHR s, const VkAllocationCallbacks *a) {
    assert(step++ == 3 && s == (VkSurfaceKHR)3 && i == (VkInstance)4);
}
static void instance(VkInstance i, const VkAllocationCallbacks *a) { assert(step++ == 4); }
PFN_vkVoidFunction vkGetInstanceProcAddr(VkInstance i, const char *name) {
    if (!strcmp(name, "vkDestroySurfaceKHR")) return (PFN_vkVoidFunction)surface;
    assert(!strcmp(name, "vkDestroyInstance"));
    return (PFN_vkVoidFunction)instance;
}
int main(void) { @autoreleasepool {
    volatile int bad = 0;
    for (fail = 0; fail <= 4; fail++) {
        step = allocations = 0;
        instances[0].instance = (VkInstance)4;
        surfaces = CFDictionaryCreateMutable(NULL, 0, NULL, NULL);
        CFDictionarySetValue(surfaces, (void *)3, instances[0].instance);
        devices[0] = (struct device){ .device = (VkDevice)5, .DeviceWaitIdle = idle,
            .made = CFDictionaryCreateMutable(NULL, 0, NULL, NULL), .DestroyPipeline = pipeline,
            .FreeMemory = memory, .DestroyDevice = device };
        note(devices, A_Memory, (void *)2, true);
        note(devices, A_Pipeline, (void *)1, true);
        if (setjmp(escape)) {
            printf("null snapshot at allocation %d\n", fail);
            bad++;
            if (devices[0].made) CFRelease(devices[0].made);
            CFRelease(surfaces);
        } else {
            assert(vulkan_end() == 3 && step == 5);
            assert(!devices[0].device && !devices[0].made && !surfaces && !instances[0].instance);
            assert(!vulkan_end());
        }
    }
    printf("unsafe=%d/5\n", bad);
    return !!bad;
}}
