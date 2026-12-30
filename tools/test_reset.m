// SPDX-License-Identifier: GPL-3.0-only
// Check position preferences and touch routing on the simulator.
#import <UIKit/UIKit.h>
static NSUserDefaults *prefs;
@interface LayoutDefaults : NSUserDefaults
@end
@implementation LayoutDefaults
+ (NSUserDefaults *)standardUserDefaults { return prefs; }
@end
#define NSUserDefaults LayoutDefaults
#import "../app/Controls.m"
#if !TARGET_OS_SIMULATOR
#error Requires iOS Simulator
#endif
void steam_page_run(const char *script) {}

void cef_host_compose(int state) {}
void gamescope_start(UIWindow *w) {}
void gamescope_compose(bool game, int state) {}
// Simulate a landscape safe area, without needing a physical display.
@interface TestView : ControlsView
@property(nonatomic) UIEdgeInsets edges;
@end
@implementation TestView
- (UIEdgeInsets)safeAreaInsets { return _edges; }
@end

static CGFloat stick(ControlsView *view) {
    for (Control *c in view.controls) if (c.low == PAD_L3) return c.at.x;
    abort();
}
int main(void) { @autoreleasepool {
    NSString *name = [@"layout." stringByAppendingString:NSUUID.UUID.UUIDString];
    NSDictionary *defaults = @{@"controlsInSteam":@YES, @"controlsSize":@1, @"controlsAlpha":@.6};
    prefs = [[LayoutDefaults alloc] initWithSuiteName:name];
    [prefs registerDefaults:defaults];
    TestView *v = [[TestView alloc] initWithFrame:CGRectMake(0,0,1194,834)];
    v.edges = UIEdgeInsetsMake(24,0,20,0);
    [v rebuild];
    CGFloat original = stick(v);
    [prefs setBool:YES forKey:@"controlsTrackpad"];
    [prefs setBool:YES forKey:@"controlsBack"];
    [prefs setFloat:1.15 forKey:@"controlsSize"];
    [prefs setFloat:.35 forKey:@"controlsAlpha"];
    [prefs setInteger:48 forKey:@"controlsInset"];
    [v rebuild];
    CGFloat moved = stick(v);
    assert(moved > original);
    prefs = [[LayoutDefaults alloc] initWithSuiteName:name];
    [prefs registerDefaults:defaults];
    [v rebuild];
    assert(stick(v) == moved);
    int missed=0;
    for (Control *c in v.controls) if ([v controlAt:c.at] != c) missed++;
    assert(!missed && fabs([prefs floatForKey:@"controlsAlpha"]-.35)<.01);
    reset_layout();
    [v rebuild];
    NSDictionary *stored = [prefs persistentDomainForName:name];
    assert(stick(v)==original && fabs([prefs floatForKey:@"controlsAlpha"]-.6)<.01);
    assert(!stored[@"controlsInset"] && !stored[@"controlsSize"] && !stored[@"controlsAlpha"]);
    assert([stored[@"controlsTrackpad"] boolValue] && [stored[@"controlsBack"] boolValue]);
    [prefs removePersistentDomainForName:name];
    printf("original=%.2f saved=%.2f reset=%.2f miss=%d unrelated=preserved\n",original,moved,stick(v),missed);
    return 0;
}}
