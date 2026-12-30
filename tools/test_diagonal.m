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
static void show(int state) { controls_game(show,state); }
static Pad sample(void) { Pad p; pad_read(&p); return p; }
static Control *findControl(uint32_t bit) {
    for (Control *c in view.controls) if (c.low==bit) return c;
    abort();
}
int main(void) { @autoreleasepool {
    [SAVED registerDefaults:@{@"controlsInSteam":@YES,@"controlsInGames":@YES,
                              @"controlsSize":@1.0,@"controlsAlpha":@1.0}];
    view=[[ControlsView alloc] initWithFrame:CGRectMake(0,0,932,430)];
    show(0);
    UIWindow *ownerWindow=[[UIWindow alloc] initWithFrame:view.bounds];
    [ownerWindow addSubview:view];
    Control *s=findControl(PAD_L3), *a=findControl(PAD_A);
    TouchToken *stick=[TouchToken new], *tap=[TouchToken new], *extra=[TouchToken new];
    stick.position=CGPointMake(s.at.x-30,s.at.y-30);
    tap.position=a.at; extra.position=s.at;
    NSSet *l=[NSSet setWithObject:stick], *r=[NSSet setWithObject:tap];
    [view touchesBegan:(id)l withEvent:nil];
    Pad diag=sample();
    [view touchesBegan:(id)r withEvent:nil];
    [view touchesBegan:(id)[NSSet setWithObject:extra] withEvent:nil];
    Pad press=sample();
    int owner=(id)s.touch==stick && (id)a.touch==tap;
    [view touchesEnded:(id)r withEvent:nil];
    int tapHeld=!!(sample().low & PAD_A);
    [NSNotificationCenter.defaultCenter postNotificationName:UIApplicationWillResignActiveNotification object:nil];
    Pad reset=sample();
    [view touchesBegan:(id)l withEvent:nil];
    [view touchesBegan:(id)r withEvent:nil];
    [NSNotificationCenter.defaultCenter postNotificationName:UIWindowDidBecomeHiddenNotification object:ownerWindow];
    Pad hidden=sample();
    [view touchesBegan:(id)l withEvent:nil];
    [view removeFromSuperview];
    Pad detached=sample();
    [view touchesBegan:(id)l withEvent:nil];
    controls_composition(2);
    Pad menu=sample();
    controls_composition(0);
    [view touchesMoved:(id)l withEvent:nil];
    Pad returned=sample();
    real=(Pad){.low=PAD_B,.rx=20000};
    [view touchesBegan:(id)l withEvent:nil];
    [view rebuild]; // controller handoff
    Pad changed=sample();
    real=(Pad){0};
    controls_game(NULL,3);
    Pad end=sample();
    printf("layout=%lu diagonal=%d,%d A=%d,%d owned=%d tap=%d interrupt=%d,%d/%u detach=%d,%d/%u menu=%d return=%d controller=%d end=%d\n",
      (unsigned long)view.controls.count,diag.lx,diag.ly,press.lx,press.ly,owner,tapHeld,reset.lx,reset.ly,reset.low,
      detached.lx,detached.ly,detached.low,menu.ly,returned.ly,changed.rx,end.ly);
    return hidden.ly || hidden.low || !owner || diag.lx>=0 || diag.ly<=0 || diag.lx!=press.lx || diag.ly!=press.ly ||
      !(press.low&PAD_A) || !tapHeld || reset.lx || reset.ly || reset.low || detached.lx ||
      detached.ly || detached.low || menu.ly || returned.ly || changed.ly || changed.low!=PAD_B ||
      changed.rx!=20000 || end.low || end.ly;
}}
