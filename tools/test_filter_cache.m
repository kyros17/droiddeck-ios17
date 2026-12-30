// SPDX-License-Identifier: GPL-3.0-only
#import <QuartzCore/QuartzCore.h>
#if !TARGET_OS_SIMULATOR
#error Simulator only
#endif
static double fakeClock;
#define CACurrentMediaTime() fakeClock
#import "../wine/Gamescope.m"
#undef CACurrentMediaTime
int get_float_gamma_ramp(float *ramp, int *serial) { return 0; }
// Counts requests to a stand-in Metal device. Does not execute shaders.
@interface TestFunction : NSObject
@property MTLFunctionType functionType;
@end
@implementation TestFunction
@end
@interface TestDevice : NSObject
@property int libraries, builds, failAt;
@end
@implementation TestDevice
- (id)device { return self; }
- (id)newLibraryWithSource:(id)s options:(id)o error:(NSError **)e { _libraries++; return self; }
- (id)newFunctionWithName:(NSString *)name {
    TestFunction *f=[TestFunction new];
    f.functionType=[name isEqual:@"corner"] ? MTLFunctionTypeVertex : MTLFunctionTypeFragment;
    return f;
}
- (id)newRenderPipelineStateWithDescriptor:(id)d error:(NSError **)e { return ++_builds == _failAt ? nil : self; }
@end
@interface TestLayer : GameLayer
@property(strong) TestDevice *fake;
@end
@implementation TestLayer
- (id<MTLDevice>)device { return (id)self.fake; }
@end
int main(void) { @autoreleasepool {
    TestDevice *a = [TestDevice new];
    const MTLPixelFormat first = MTLPixelFormatBGRA8Unorm, second = MTLPixelFormatRGB10A2Unorm;
    TestLayer *l = [TestLayer layer]; l.fake = a;
    assert([l make:first]);
    for (int i = 0; i < 7; i++) {
        TestLayer *other = [TestLayer layer]; other.fake = a;
        assert([other make:first]);
    }
    int initial = a.builds;
    a.failAt = a.builds + 2;
    assert(![l make:second]);
    int after = a.builds;
    BOOL intact = [l valueForKey:@"rcas"] == a && [l valueForKey:@"sgsr"] == a;
    fakeClock = 0.5;
    for (int i = 0; i < 60; i++) assert(![l make:second]);
    assert(a.builds == after);
    fakeClock = 1.1;
    BOOL recovered = [l make:second];
    TestDevice *b = [TestDevice new];
    l.fake = b;
    BOOL switched = [l make:second] && [l valueForKey:@"rcas"] == b;
    TestDevice *c = [TestDevice new];
    if (initial == 3) {
        dispatch_apply(8, dispatch_get_global_queue(QOS_CLASS_DEFAULT, 0), ^(size_t i) {
            TestLayer *other = [TestLayer layer]; other.fake = c;
            assert([other make:first]);
            other.drawableSize = CGSizeMake(800 + i, 600);
            assert([other make:first]);
        });
        assert(c.builds == 3 && c.libraries == 1);
    }
    printf("concurrent=%d initial=%d libraries=%d intact=%d recovered=%d switched=%d\n",
           c.builds, initial, a.libraries, intact, recovered, switched);
    return initial != 3 || a.libraries != 1 || !intact || !recovered || !switched;
}}
