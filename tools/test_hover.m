// SPDX-License-Identifier: GPL-3.0-only
// Exercise the production window teardown and pointer path using in-memory input sinks.
#import "../wine/GameWindow.m"
#if !TARGET_OS_SIMULATOR
#error Simulator only
#endif
@implementation GameLayer
- (void)trimIdleTextures {}
@end
GamescopeWants gamescope_wants;
NSString * const MadeiraDisplayModeChangedNotification = @"Test";
void gamescope_output(int w, int h) {}
void gamescope_vblank(double at, int hz) {}
void gamescope_restart(void) {}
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
void winios_screen_size(int *w,int *h) { *w=800; *h=600; }
int winios_game_client_rect(int *x,int *y,int *w,int *h) { return 0; }
void winios_post_touch_down(int x,int y) {}
void winios_post_touch_up(int x,int y) {}
static int events,px,py; void winios_post_touch_move(int x,int y) {events++;px=x;py=y;}
static int getsCount, row=5;
void winios_direct_cursor_get(struct winios_direct_cursor_state *s) {
    getsCount++;
    *s=(struct winios_direct_cursor_state){.w=16,.h=16,.x=3,.y=row,.shown=1};
}
unsigned winios_direct_cursor_copy_image(void *d,size_t c,struct winios_direct_cursor_state *s) { return 0; }
@interface Hover : NSObject
@property CGPoint point;
@end
@implementation Hover
- (UIGestureRecognizerState)state { return UIGestureRecognizerStateChanged; }
- (CGPoint)locationInView:(UIView *)v { return self.point; }
@end
int main(void) { @autoreleasepool {
    GameScreen *s=[GameScreen new];
    s.picture=[[GamePicture alloc] initWithFrame:CGRectZero];
    Hover *h=[Hover new];
    [s hover:(id)h];
    int unmapped=events;
    s.picture.frame=CGRectMake(32,0,400,300);
    h.point=CGPointMake(200,150);
    [s hover:(id)h];
    int x=px,y=py;
    s.picture.frame=CGRectMake(0,40,600,800);
    h.point=CGPointMake(600,800);
    [s hover:(id)h];
    int edge=px==799 && py==599;
    h.point=CGPointMake(-20,0);
    [s hover:(id)h];
    printf("unmapped=%d middle=%d,%d edge=%d origin=%d,%d\n",unmapped,x,y,edge,px,py);
    return unmapped || x!=400 || y!=300 || !edge || px || py;
}}
