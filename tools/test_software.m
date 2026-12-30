// SPDX-License-Identifier: GPL-3.0-only
// Simulator callbacks only. No browser or Steam libraries are loaded.
#import <UIKit/UIKit.h>
static NSMutableArray *jobs;
static void later(dispatch_block_t work) { [jobs addObject:[work copy]]; }
#define dispatch_async(queue,...) later(__VA_ARGS__)
#import "../app/CefHost.m"
#if !TARGET_OS_SIMULATOR
#error Simulator only
#endif
void probe_log(const char *fmt, ...) {}
void controls_composition(int state) {}
void controls_keyboard(bool open) {}
void catch_crashes(void) {}
void gamescope_keep(NSData *json) {}
void gamescope_wants(NSData *json) {}
NSString *steam_play_tools(void) { return nil; }
NSString *gamescope_screen(void) { return nil; }
void valve_works(void) { abort(); }
#undef dispatch_async
static int firstByte(CALayer *l) {
 CGImageRef img=(__bridge CGImageRef)l.contents;
 if(!img)return -1;
 CFDataRef bytes=CGDataProviderCopyData(CGImageGetDataProvider(img));
 int b=CFDataGetBytePtr(bytes)[0]; CFRelease(bytes); return b;
}
#include <time.h>
static void flushJobs(void) {
    for(dispatch_block_t job in jobs) job();
    [jobs removeAllObjects];
}
static int matches(CALayer *layer, int w, int h, const void *pixels) {
    CGImageRef image = (__bridge CGImageRef)layer.contents;
    if (!image || CGImageGetWidth(image)!=w || CGImageGetHeight(image)!=h) return 0;
    CFDataRef data=CGDataProviderCopyData(CGImageGetDataProvider(image));
    int ok=!memcmp(CFDataGetBytePtr(data),pixels,(size_t)w*h*4);
    CFRelease(data);
    return ok;
}
static int burst(Page *page, CALayer *layer, int partial) {
    int w=800,h=600,count=24;
    uint32_t *pixels=calloc(w*h,4);
    cef_rect_t rect={0,0,32,32};
    uint64_t cpu=clock_gettime_nsec_np(CLOCK_PROCESS_CPUTIME_ID);
    for (int i=0;i<count;i++) @autoreleasepool {
        rect.x=i*32;
        for(int y=0;y<32;y++) memset(&pixels[y*w+rect.x], i+1, 32*4);
        on_paint(&page->render,NULL,PET_VIEW,partial,partial ? &rect : NULL,pixels,w,h);
    }
    int queued=(int)jobs.count;
    flushJobs();
    cpu=clock_gettime_nsec_np(CLOCK_PROCESS_CPUTIME_ID)-cpu;
    int exact=matches(layer,w,h,pixels);
    printf("partial=%d queued=%d exact=%d cpu_us=%llu\n",partial,queued,exact,(unsigned long long)(cpu/1000));
    free(pixels);
    return !exact || queued!=1;
}
int main(void) { @autoreleasepool {
    jobs=[NSMutableArray new];
    cef_client_t client={0};
    CALayer *a=CALayer.layer,*b=CALayer.layer,*popup=CALayer.layer;
    Page main={.client=&client,.pictures=1,.layer=(__bridge CFTypeRef)a,.popup=(__bridge CFTypeRef)popup};
    Page second={.client=&client,.pictures=1,.layer=(__bridge CFTypeRef)b};
    uint32_t image[256]={0};
    for (int i=0;i<24;i++) {
        memset(image,i,sizeof image);
        on_paint(&main.render,NULL,i%2,0,NULL,image,16,16);
        on_paint(&second.render,NULL,PET_VIEW,0,NULL,image,i<23 ? 16 : 8,16);
    }
    int queued=(int)jobs.count;
    memset(image,99,sizeof image);
    flushJobs();
    int errors=queued!=3 || firstByte(a)!=22 || firstByte(popup)!=23 || firstByte(b)!=23 ||
        CGImageGetWidth((__bridge CGImageRef)b.contents)!=8;
    printf("jobs=%d main=%d popup=%d secondary=%d width=%zu\n",queued,firstByte(a),firstByte(popup),firstByte(b),
           CGImageGetWidth((__bridge CGImageRef)b.contents));
    cef_rect_t bad={INT_MAX,4,3,1};
    on_paint(&second.render,NULL,PET_VIEW,0,NULL,image,8,16);
    memset(image,77,sizeof image);
    on_paint(&second.render,NULL,PET_VIEW,1,&bad,image,8,16);
    on_paint(&main.render,NULL,PET_POPUP,0,NULL,image,8,16);
    flushJobs();
    errors+=!matches(b,8,16,image)||!matches(popup,8,16,image);
    on_paint(&second.render,NULL,PET_VIEW,0,NULL,image,16,16);
    memset(image,88,sizeof image);
    on_paint(&second.render,NULL,PET_VIEW,0,NULL,image,8,8);
    second.client=NULL;
    flushJobs();
    errors+=firstByte(b)!=77;
    for(int i=0;i<6;i++) @autoreleasepool {
        errors+=burst(&main,a,i%2);
        errors+=burst(&main,a,1-i%2);
    }
    printf("closed=%d errors=%d\n",firstByte(b),errors);
    return errors!=0;
}}
