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
void winios_post_touch_move(int x,int y) {}
static int getsCount, writes, row=5;
void winios_direct_cursor_get(struct winios_direct_cursor_state *s) {
    getsCount++;
    *s=(struct winios_direct_cursor_state){.w=16,.h=16,.x=3,.y=row,.shown=1};
}
unsigned winios_direct_cursor_copy_image(void *d,size_t c,struct winios_direct_cursor_state *s) { return 0; }


@interface CountCursor : CALayer
@end
@implementation CountCursor
- (void)setHidden:(BOOL)x { writes++; [super setHidden:x]; }
- (void)setBounds:(CGRect)x { writes++; [super setBounds:x]; }
- (void)setPosition:(CGPoint)x { writes++; [super setPosition:x]; }
@end
int main(void) { @autoreleasepool {
    GameScreen *screen=[GameScreen new];
    screen.picture=[[GamePicture alloc] initWithFrame:CGRectMake(0,0,800,600)];
    screen.cursor=[CountCursor layer];
    screen.cursor.hidden=YES; writes=0;
    mouse_moved=CACurrentMediaTime()-4;
    for(int i=0;i<120;i++) [screen drawCursor];
    int idle=getsCount, idleWrites=writes;
    mouse_moved=CACurrentMediaTime();
    [screen drawCursor]; writes=0;
    for(int i=0;i<120;i++) [screen drawCursor];
    int unchanged=writes;
    if (screen.cursor.hidden || getsCount != idle + 121) return 2;
    row=7; [screen drawCursor];
    screen.picture.bounds=CGRectMake(0,0,1600,1200); [screen drawCursor];
    int moved=screen.cursor.position.y==14 && screen.cursor.bounds.size.width==32;
    mouse_moved=CACurrentMediaTime()-4; [screen drawCursor];
    printf("idleReads=%d idleWrites=%d steadyWrites=%d moved=%d hidden=%d\n",idle,idleWrites,unchanged,moved,screen.cursor.hidden);
    return idle || idleWrites || unchanged || !moved || !screen.cursor.hidden;
}}
