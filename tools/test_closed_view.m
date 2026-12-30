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
static cef_client_t client = {.base.release=kept};
static cef_client_t *get_client(cef_browser_host_t *h) { return &client; }
static cef_browser_host_t host = {.base.release=kept, .get_client=get_client};
static cef_browser_host_t *get_host(cef_browser_t *b) { return &host; }
static void closed(cef_life_span_handler_t *self, cef_browser_t *b) {}
static void drain(void) { for(dispatch_block_t job in jobs) job(); [jobs removeAllObjects]; }
int main(void) { @autoreleasepool {
    jobs=[NSMutableArray new];
    their_before_close=closed;
    cef_browser_t browser={.base.release=kept,.get_host=get_host};
    screen=[[CefScreen alloc] initWithFrame:CGRectMake(0,0,800,600)];
    PageView *owner=[PageView new], *v=[PageView new];
    owner.frame=CGRectMake(0,0,800,600);
    v.frame=CGRectMake(0,0,30,20);
    CALayer *view=CALayer.layer,*popup=CALayer.layer;
    Page page={.client=&client,.host=&host,.pictures=1,.view=(__bridge CFTypeRef)v,
               .layer=(__bridge CFTypeRef)view,.popup=(__bridge CFTypeRef)popup};
    pages[0]=&page;
    v.page=&page;
    [owner addSubview:v];
    drain();
    assert(view.superlayer==screen.layer);
    [v removeFromSuperview];
    drain();
    assert(!view.superlayer);
    [owner addSubview:v];
    drain();
    assert(view.superlayer==screen.layer);
    // Queue a position change, close the browser, then deliver a late add.
    v.frame=CGRectMake(1,2,30,20);
    my_before_close(NULL,&browser);
    [owner addSubview:v];
    drain();
    int attached = view.superlayer != nil;
    for (int i=0; i<20; ++i) v.frame=CGRectMake(i,2,30,20);
    int late=(int)jobs.count;
    drain();
    printf("liveReattach=1 closedAttached=%d lateJobs=%d parent=%d\n",attached,late,!!v.superview);
    return attached || late || v.superview || view.superlayer || pages[0];
}}
