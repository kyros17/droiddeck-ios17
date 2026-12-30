// SPDX-License-Identifier: GPL-3.0-only
// Simulator callbacks only. No browser or Steam libraries are loaded.
#import <UIKit/UIKit.h>
static NSMutableArray *jobs;
static void later(dispatch_block_t work) { [jobs addObject:[work copy]]; }
#define dispatch_async(queue,...) later(__VA_ARGS__)
static BOOL rejectBuffer;
@interface FailableBuffer : NSMutableData
@end
@implementation FailableBuffer
+ (instancetype)dataWithBytes:(const void *)bytes length:(NSUInteger)length {
    if (rejectBuffer) return nil;
    return (id)[NSMutableData dataWithBytes:bytes length:length];
}
@end
#define NSMutableData FailableBuffer
#import "../app/CefHost.m"
#undef NSMutableData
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
int main(void) { @autoreleasepool {
    jobs=[NSMutableArray new];
    cef_client_t client={0};
    CALayer *a=CALayer.layer,*popup=CALayer.layer;
    Page page={.client=&client,.pictures=1,.layer=(__bridge CFTypeRef)a,.popup=(__bridge CFTypeRef)popup};
    int errors=0;
    for (int i=0; i<2; i++) {
        int kind = i ? PET_POPUP : PET_VIEW;
        uint32_t buf[256]={0};
        cef_rect_t r={8,0,1,1};
        on_paint(&page.render,NULL,kind,0,NULL,buf,16,16);
        rejectBuffer=YES;
        on_paint(&page.render,NULL,kind,0,NULL,buf,8,8);
        rejectBuffer=NO;
        buf[0]=0xffabcd09;
        on_paint(&page.render,NULL,kind,0,NULL,buf,8,8);
        assert(jobs.count==1);
        flushJobs();
        int exact=matches(i ? popup : a,8,8,buf);
        printf("popup=%d recovered=%d\n",i,exact);
        errors+=!exact;
    }
    return errors;
}}
