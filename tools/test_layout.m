// SPDX-License-Identifier: GPL-3.0-only
// Count requests without running a game or creating a window.
#import "../wine/GameWindow.m"
#if !TARGET_OS_SIMULATOR
#error Simulator only
#endif
@implementation GameLayer
@end
GamescopeWants gamescope_wants;
NSString * const MadeiraDisplayModeChangedNotification = @"Test";
void gamescope_output(int w, int h) {}
void gamescope_vblank(double at, int hz) {}
static Pad input;
static int rx, presses, releases, detached, stopped, unbound;
__attribute__((used, visibility("default"))) unsigned pad_read(Pad *p) { *p = input; return 1; }
void winios_gamepad_set_state(int i, const struct winios_gamepad *p) {
    if (!p) detached++;
    else if (!i) rx = p->rx;
}
void winios_gamepad_set_vibration(int i, uint16_t l, uint16_t r) { if (!l && !r) stopped++; }
uint32_t winios_gamepad_get_vibration(int i, struct winios_gamepad_vibration *v) { return 0; }
void winios_pointer(int x, int y, unsigned flags, unsigned data) {
    presses += !!(flags & 2);
    releases += !!(flags & 4);
}
void madeira_display_set_layer(CAMetalLayer *l) { if (!l) unbound++; }
void winios_direct_cursor_show(int on) {}
int winios_compositor_set_hidden(int hidden) { return 1; }
void winios_set_compositor_frame(double a,double b,double c,double d) {}
void winios_set_desktop_rect(double a,double b,double c,double d,int set) {}
void winios_screen_size(int *w,int *h) {}
int winios_game_client_rect(int *x,int *y,int *w,int *h) { return 0; }
void winios_post_touch_down(int x,int y) {}
void winios_post_touch_up(int x,int y) {}
void winios_post_touch_move(int x,int y) {}
void winios_direct_cursor_get(struct winios_direct_cursor_state *s) {}
unsigned winios_direct_cursor_copy_image(void *d,size_t c,struct winios_direct_cursor_state *s) { return 0; }


@interface TestView : NSObject
@property int requests;
@end
@implementation TestView
- (id)rootViewController { return self; }
- (id)view { return self; }
- (void)setNeedsLayout { _requests++; }
@end
int main(void) { @autoreleasepool {
    TestView *v=[TestView new];
    window=(id)v;
    for (int i=0;i<120;i++) {
        int rate = (int[]){30,40,60}[i%3];
        gamescope_set(rate,0,0,i%6);
        assert(gamescope_wants.fps == rate && gamescope_wants.sharpness == i%6);
    }
    int idle=v.requests;
    gamescope_set(30,1,0,1);
    gamescope_set(30,1,2,1);
    assert(gamescope_wants.filter==1 && gamescope_wants.scaler==2);
    gamescope_set(30,1,2,1);
    printf("redundant=%d required=%d\n",idle,v.requests-idle);
    window=nil;
    return idle || v.requests-idle!=2;
}}
