// SPDX-License-Identifier: GPL-3.0-only
// Simulator callbacks only. No browser or Steam libraries are loaded.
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
void valve_works(void) {}
static int setters;
@interface CountScreen : CefScreen
@end
@implementation CountScreen
- (void)setTransform:(CGAffineTransform)t { setters++; [super setTransform:t]; }
- (void)setCenter:(CGPoint)p { setters++; [super setCenter:p]; }
@end
int main(void) { @autoreleasepool {
    UIView *parent=[[UIView alloc] initWithFrame:CGRectMake(0,0,640,400)];
    screen=[[CountScreen alloc] initWithFrame:CGRectMake(0,0,1280,800)];
    [parent addSubview:screen];
    cef_host_fit(); setters=0;
    for(int i=0;i<60;i++) cef_host_fit();
    int steady=setters;
    parent.bounds=CGRectMake(0,0,1280,800); cef_host_fit();
    int correct=screen.transform.a==1 && screen.center.x==640 && screen.center.y==400;
    int resized = setters - steady;
    parent.bounds = CGRectMake(0, 0, 1280, 900);
    cef_host_fit();
    correct &= screen.transform.a == 1 && screen.center.y == 450;
    int taller = setters - steady - resized;
    screen.center = CGPointZero;
    cef_host_fit();
    correct &= CGPointEqualToPoint(screen.center, CGPointMake(640,450));
    printf("steady=%d resized=%d taller=%d correct=%d\n", steady, resized, taller, correct);
    return steady || resized != 2 || taller != 1 || !correct;
}}
