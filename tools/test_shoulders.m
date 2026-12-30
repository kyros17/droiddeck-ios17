// SPDX-License-Identifier: GPL-3.0-only
// Check shoulder geometry and touch routing on the simulator.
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
int main(void) { @autoreleasepool {
    TestView *v=[[TestView alloc] initWithFrame:CGRectMake(0,0,932,430)];
    const CGSize sizes[]={{932,430},{667,375},{812,375},{1194,834}};
    const CGFloat scales[]={.85,1,1.15};
    int clipped=0, missed=0, tested=0, overlap=0;
    for(int i=0; i<4; i++) for(int j=0; j<3; j++) {
        @autoreleasepool {
            [SAVED registerDefaults:@{@"controlsInSteam":@YES, @"controlsSize":@(scales[j]), @"controlsAlpha":@1}];
            v.bounds=(CGRect){CGPointZero,sizes[i]};
            v.edges=UIEdgeInsetsMake(i==3?24:0,0,0,0);
            [v rebuild];
            for(Control *c in v.controls) {
                if (!(c.low & (PAD_L1|PAD_R1|PAD_L2|PAD_R2))) continue;
                ++tested;
                if (c.at.y - c.size.height / 2 < v.safeAreaInsets.top - .001) clipped++;
                if (![v pointInside:c.at withEvent:nil] || [v controlAt:c.at] != c) missed++;
                for(Control *other in v.controls) {
                    if (other==c || other.kind!=BUTTON) continue;
                    if (fabs(c.at.x-other.at.x)<(c.size.width+other.size.width)/2 &&
                        fabs(c.at.y-other.at.y)<(c.size.height+other.size.height)/2) overlap++;
                }
                if (i==0 && c.low==PAD_L2) printf("scale=%.2f L2_y=%.2f\n",scales[j],c.at.y);
            }
        }
    }
    printf("shoulders=%d clipped=%d missed=%d overlap=%d\n",tested,clipped,missed,overlap);
    return tested!=48 || clipped || missed || overlap;
}}
