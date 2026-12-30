// SPDX-License-Identifier: GPL-3.0-only
// Drive ControlsView and sample the published pad on the simulator.
#import "../app/Controls.m"
#if !TARGET_OS_SIMULATOR
#error Requires iOS Simulator
#endif
void steam_page_run(const char *script) {}
void cef_host_compose(int state) {}
static int wakes;
void cef_host_menu_requested(void) { wakes++; }
void gamescope_start(UIWindow *w) {}
void gamescope_compose(bool game, int state) {}
@interface TouchToken : NSObject
@property(nonatomic) CGPoint position;
@property(nonatomic) NSTimeInterval timestamp;
@end
@implementation TouchToken
- (CGPoint)locationInView:(UIView *)v { return self.position; }
@end
static int presses, releases;
__attribute__((used,visibility("default"))) void hardware_key(unsigned code, bool down) {
    if (down) presses++; else releases++;
}
@interface StubKeys : NSObject
@property(copy) GCKeyboardValueChangedHandler keyChangedHandler;
@end
@implementation StubKeys
- (id)keyboardInput { return self; }
@end
int main(void) { @autoreleasepool {
    StubKeys *a=[StubKeys new], *b=[StubKeys new];
    follow_keys((id)a);
    GCKeyboardValueChangedHandler stale=a.keyChangedHandler;
    stale((id)a,(id)a,GCKeyCodeKeyA,YES);
    stale((id)a,(id)a,GCKeyCodeLeftShift,YES);
    stale((id)a,(id)a,GCKeyCodeKeyA,NO);
    follow_keys((id)b);
    int paired=releases;
    stale((id)a,(id)a,GCKeyCodeKeyA,YES);
    b.keyChangedHandler((id)b,(id)a,GCKeyCodeKeyB,YES);
    follow_keys(nil);
    printf("handoff=%d downs=%d ups=%d\n",paired,presses,releases);
    return paired!=2 || presses!=3 || releases!=3;
}}
