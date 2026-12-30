// SPDX-License-Identifier: GPL-3.0-only
// Check position preferences and touch routing on the simulator.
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
    TestView *v = [[TestView alloc] initWithFrame:CGRectMake(0,0,932,430)];
    const CGSize sizes[] = {{932,430},{667,375},{812,375},{1194,834}};
    const CGFloat scales[] = {.85,1,1.15};
    int moved = 0, total = 0, missed = 0, clipped = 0;
    for (int i=0; i<4; i++) for (int j=0; j<3; j++) {
        [SAVED registerDefaults:@{@"controlsInSteam":@YES, @"controlsSize":@(scales[j]), @"controlsAlpha":@1,
                                  @"controlsInset":@0, @"controlsBack":@YES, @"controlsTrackpad":@(i%2)}];
        v.bounds = (CGRect){CGPointZero,sizes[i]};
        v.edges = UIEdgeInsetsMake(i==3 ? 24 : 0,i==0 ? 59 : 0,0,i==2 ? 44 : 0);
        [v rebuild];
        CGFloat original = stick(v), previous = original;
        for (int k=1; k<=2; k++) {
            [SAVED registerDefaults:@{@"controlsInset":@(24*k)}];
            [v rebuild];
            CGFloat x = stick(v);
            if (x < previous) return 2;
            moved += x > original;
            previous = x;
            for (Control *c in v.controls) {
                total++;
                if ([v controlAt:c.at] != c) missed++;
                if (c.at.x - c.size.width/2 < 0 || c.at.x + c.size.width/2 > v.bounds.size.width) clipped++;
            }
        }
        [SAVED registerDefaults:@{@"controlsInset":@0}];
        [v rebuild];
        if (stick(v) != original) return 3;
    }
    int overlaps = 0, outside = 0, centers = 0;
    const CGSize compact[] = {{430,932}, {390,844}, {768,1024}, {834,1194},
                              {600,600}, {620,600}, {512,498}, {740,720}};
    for (int i = 0; i < 8; ++i) for (int j = 0; j < 3; ++j) {
        v.bounds = (CGRect){CGPointZero, compact[i]};
        v.edges = UIEdgeInsetsMake(24, i == 5 ? 44 : 0, 20, i == 7 ? 44 : 0);
        for (int k = 0; k < 3; k++) {
            [SAVED registerDefaults:@{@"controlsSize":@(scales[j]), @"controlsInset":@(24*k),
                                      @"controlsTrackpad":@(i%2)}];
            [v rebuild];
            for (Control *c in v.controls) {
                centers++;
                if ([v controlAt:c.at] != c) missed++;
                if (c.at.x < c.size.width/2 || c.at.x + c.size.width/2 > v.bounds.size.width ||
                    c.at.y < c.size.height/2 || c.at.y + c.size.height/2 > v.bounds.size.height) outside++;
                if (c.kind == CROSS) for (Control *other in v.controls) {
                    if (other.right && fabs(c.at.x - other.at.x) < (c.size.width + other.size.width)/2)
                        overlaps++;
                }
            }
        }
    }
    printf("compact centers=%d cross overlaps=%d outside=%d\n", centers, overlaps, outside);
    printf("moved=%d/24 centers=%d missed=%d clippedX=%d\n",moved,total,missed,clipped);
    return overlaps || outside || moved < 16 || missed || clipped;
}}
