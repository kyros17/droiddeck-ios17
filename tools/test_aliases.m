// SPDX-License-Identifier: GPL-3.0-only
// A driver can expose a promoted command only under its extension name.
#import "../wine/Vulkan.m"
int gpu_lost;
static int mode, created, released;
static VkResult make(VkPhysicalDevice p, const VkDeviceCreateInfo *info, const VkAllocationCallbacks *a, VkDevice *out) {
    *out = (VkDevice)1;
    return VK_SUCCESS;
}
static void drop(VkDevice d, const VkAllocationCallbacks *a) {}
static void other(void) {}
static VkResult slot(VkDevice d, const VkPrivateDataSlotCreateInfo *info, const VkAllocationCallbacks *a, VkPrivateDataSlot *out) {
    *out = (VkPrivateDataSlot)(uintptr_t)++created;
    return VK_SUCCESS;
}
static void release(VkDevice d, VkPrivateDataSlot s, const VkAllocationCallbacks *a) { released++; }
static PFN_vkVoidFunction lookup(VkDevice d, const char *name) {
    if (!strcmp(name, "vkDestroyDevice")) return (PFN_vkVoidFunction)drop;
    if (!mode) return NULL;
    if (!strcmp(name, "vkCreatePrivateDataSlotEXT")) return (PFN_vkVoidFunction)slot;
    if (!strcmp(name, "vkDestroyPrivateDataSlotEXT")) return (PFN_vkVoidFunction)release;
    if (!strcmp(name, "vkCreateRenderPass2KHR") ||
        !strcmp(name, "vkCreateSamplerYcbcrConversionKHR") || !strcmp(name, "vkDestroySamplerYcbcrConversionKHR") ||
        !strcmp(name, "vkCreateDescriptorUpdateTemplateKHR") || !strcmp(name, "vkDestroyDescriptorUpdateTemplateKHR"))
        return other;
    if (mode == 2 && !strcmp(name, "vkCreateRenderPass2")) return (PFN_vkVoidFunction)drop;
    return NULL;
}
PFN_vkVoidFunction vkGetInstanceProcAddr(VkInstance i, const char *name) {
    if (!strcmp(name, "vkCreateDevice")) return (PFN_vkVoidFunction)make;
    if (!strcmp(name, "vkGetDeviceProcAddr")) return (PFN_vkVoidFunction)lookup;
    return NULL;
}
int main(void) { @autoreleasepool {
    int missing = 0;
    for (mode = 0; mode < 3; mode++) {
        VkDevice dev;
        VkDeviceCreateInfo info = {0};
        assert(make_device(MOLTENVK, NULL, &info, NULL, &dev) == VK_SUCCESS);
        struct device *d = of(dev);
        PFN_vkCreatePrivateDataSlotEXT create = (void *)vulkan_of_device(dev, "vkCreatePrivateDataSlotEXT");
        PFN_vkDestroyPrivateDataSlotEXT destroy = (void *)vulkan_of_device(dev, "vkDestroyPrivateDataSlotEXT");
        if (!mode) {
            assert(!create && !destroy && !d->CreatePrivateDataSlot && !d->CreateRenderPass2);
        } else {
            assert(create && destroy && vulkan_of_device(dev, "vkCreateRenderPass2KHR"));
            if (mode == 1) {
                missing = !d->CreatePrivateDataSlot + !d->DestroyPrivateDataSlot + !d->CreateRenderPass2 +
                          !d->CreateDescriptorUpdateTemplate + !d->DestroyDescriptorUpdateTemplate +
                          !d->CreateSamplerYcbcrConversion + !d->DestroySamplerYcbcrConversion;
                if (!missing) {
                    VkPrivateDataSlot s;
                    assert(create(dev, NULL, NULL, &s) == VK_SUCCESS);
                    destroy(dev, s, NULL);
                    assert(create(dev, NULL, NULL, &s) == VK_SUCCESS);
                }
            } else assert((PFN_vkVoidFunction)d->CreateRenderPass2 == (PFN_vkVoidFunction)drop);
        }
        destroy_device(dev, NULL);
    }
    printf("missing=%d created=%d released=%d\n", missing, created, released);
    return missing || created != 2 || released != 2;
}}
