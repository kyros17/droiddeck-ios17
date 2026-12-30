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
static int promoted; void valve_works(void) { promoted++; }
#undef dispatch_async
int main(void) { @autoreleasepool {
    screen=[[CefScreen alloc] initWithFrame:CGRectMake(0,0,1280,960)];
    CALayer *l=CALayer.layer;
    [screen.layer addSublayer:l];
    Window w={.id=1};
    cef_client_t c={0};
    Page p={.window=&w,.client=&c,.layer=(__bridge CFTypeRef)l};
    l.frame=CGRectMake(1280,0,600,480);
    first_picture(&p);
    int outside=promoted;
    drawn=false; promoted=0;
    l.frame=CGRectMake(-50,0,600,480);
    first_picture(&p);
    int partial=promoted;
    drawn=false; promoted=0;
    w.page=&p;
    window_changed(&w, WINDOW_HIDDEN);
    first_picture(&p);
    printf("outside=%d partial=%d pendingHide=%d\n",outside,partial,promoted);
    return outside || !partial || promoted;
}}
