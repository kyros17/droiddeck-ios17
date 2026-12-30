// SPDX-License-Identifier: GPL-3.0-only
#import <Foundation/Foundation.h>
static int failTable, badInserts;
static void insert(CFMutableDictionaryRef d, const void *key, const void *value) {
    if (d) CFDictionarySetValue(d,key,value);
    else badInserts++; // Count an invalid call without crashing the baseline.
}
static CFMutableDictionaryRef table(void) {
    return failTable ? NULL : CFDictionaryCreateMutable(NULL,0,NULL,NULL);
}
#define CFDictionaryCreateMutable(a,b,c,d) table()
#define CFDictionarySetValue insert
#import "../wine/Vulkan.m"
#undef CFDictionarySetValue
#undef CFDictionaryCreateMutable
int gpu_lost;
static int made, destroyed, freed;
static int devicesMade, devicesFreed, allocatorErrors;
static const VkAllocationCallbacks callbacks;
static VkResult make_dev(VkPhysicalDevice p,const VkDeviceCreateInfo *info,const VkAllocationCallbacks *a,VkDevice *out) {
    *out = (VkDevice)(uintptr_t)++devicesMade;
    return VK_SUCCESS;
}
static void drop_dev(VkDevice d,const VkAllocationCallbacks *a) {
    allocatorErrors += a != &callbacks;
    devicesFreed++;
}
static PFN_vkVoidFunction lookup(VkDevice d,const char *name) {
    return !strcmp(name,"vkDestroyDevice") ? (PFN_vkVoidFunction)drop_dev : NULL;
}
static VkResult make(VkInstanceCreateInfo const *info, const VkAllocationCallbacks *allocator, VkInstance *out) {
    *out = (VkInstance)(uintptr_t)++made;
    return VK_SUCCESS;
}
static void drop(VkInstance instance, const VkAllocationCallbacks *allocator) { allocatorErrors += instance == (VkInstance)(SLOTS+1) && allocator != &callbacks; destroyed++; }
static VkResult create(VkInstance i,const VkMetalSurfaceCreateInfoEXT *info,const VkAllocationCallbacks *a,VkSurfaceKHR *out) {
    *out = (VkSurfaceKHR)i;
    return VK_SUCCESS;
}
static void surface(VkInstance i, VkSurfaceKHR s, const VkAllocationCallbacks *a) {
    assert(theirs(i,"vkDestroyInstance") && i == (VkInstance)s);
    if (freed == SLOTS && a != &callbacks) allocatorErrors++;
    freed++;
}
PFN_vkVoidFunction vkGetInstanceProcAddr(VkInstance instance, const char *name) {
    if (!strcmp(name,"vkCreateDevice")) return (PFN_vkVoidFunction)make_dev;
    if (!strcmp(name,"vkGetDeviceProcAddr")) return (PFN_vkVoidFunction)lookup;
    if (!strcmp(name,"vkCreateInstance")) return (PFN_vkVoidFunction)make;
    if (!strcmp(name,"vkCreateMetalSurfaceEXT")) return (PFN_vkVoidFunction)create;
    if (!strcmp(name,"vkDestroySurfaceKHR")) return (PFN_vkVoidFunction)surface;
    return (PFN_vkVoidFunction)drop;
}
int main(void) { @autoreleasepool {
    VkInstance i;
    VkInstanceCreateInfo info = {0};
    surfaces = CFDictionaryCreateMutable(NULL,0,NULL,NULL);
    for (int j=0;j<SLOTS;j++) {
        assert(make_instance(0,&info,NULL,&i)==VK_SUCCESS);
        CFDictionarySetValue(surfaces,i,i);
    }
    VkResult r = make_instance(0,&info,&callbacks,&i);
    bool orphan = i != NULL;
    VkDeviceCreateInfo ci = {0};
    VkDevice device = NULL;
    failTable = 1;
    VkResult failure = make_device(0,NULL,&ci,&callbacks,&device);
    int returned = device != NULL;
    // Isolate the invalid slot on the baseline rather than invoking a null dispatch.
    int occupied = devices[0].device != NULL;
    if (occupied) memset(&devices[0],0,sizeof devices[0]);
    failTable = 0;
    printf("device=%d occupied=%d freed=%d allocatorErrors=%d ",failure,occupied,devicesFreed,allocatorErrors);
    assert(vulkan_end()==SLOTS && !surfaces);
    assert(make_instance(0,&info,NULL,&i)==VK_SUCCESS);
    VkSurfaceKHR s = VK_NULL_HANDLE;
    failTable = 1;
    VkResult sf = create_surface(i,NULL,&callbacks,&s);
    failTable = 0;
    printf("surface=%d invalidInserts=%d ",sf,badInserts);
    assert(make_device(0,NULL,&ci,&callbacks,&device)==VK_SUCCESS);
    assert(of(device)->made);
    destroy_device(device,&callbacks);
    destroy_instance(i,NULL);
    printf("overflow=%d made=%d destroyed=%d surfaces=%d\n",r,made,destroyed,freed);
    printf("deviceDestroys=%d finalAllocatorErrors=%d\n",devicesFreed,allocatorErrors);
    if (failure != VK_ERROR_OUT_OF_HOST_MEMORY || occupied || returned || devicesFreed != 2 || allocatorErrors || orphan) return 1;
    return r!=VK_ERROR_INITIALIZATION_FAILED || made!=destroyed || freed!=SLOTS+1 || sf!=VK_ERROR_OUT_OF_HOST_MEMORY || s || badInserts;
}}
