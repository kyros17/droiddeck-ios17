// SPDX-License-Identifier: GPL-3.0-only
// Exercise the real filter path with a substitute drawable and command sink.
#import <QuartzCore/QuartzCore.h>
#import <Metal/Metal.h>
#if !TARGET_OS_SIMULATOR
#error Simulator only
#endif
@interface TestOutput : CAMetalLayer
@end
@interface Target : NSObject
@end
@implementation Target
- (MTLPixelFormat)pixelFormat { return MTLPixelFormatBGRA8Unorm; }
- (id)texture { return self; }
- (id)newTextureViewWithPixelFormat:(MTLPixelFormat)format { return self; }
@end
@implementation TestOutput
- (id<CAMetalDrawable>)nextDrawable { return (id)[Target new]; }
@end
#define CAMetalLayer TestOutput
#import "../wine/Gamescope.m"
#undef CAMetalLayer
int get_float_gamma_ramp(float *ramp, int *serial) { return 0; }

static int failAt, attempts, draws, invalid, completes;
@interface TestLayer : GameLayer
@end
@implementation TestLayer
- (bool)make:(MTLPixelFormat)format { return true; }
- (id<MTLTexture>)like:(id<MTLTexture>)size old:(id<MTLTexture>)old as:(MTLPixelFormat)format {
    return ++attempts == failAt ? nil : (id)[Target new];
}
- (void)draw:(id<MTLTexture>)from to:(id<MTLTexture>)to with:(id<MTLRenderPipelineState>)how in:(id<MTLCommandBuffer>)commands {
    if (!from || !to) invalid++;
    draws++;
}
- (void)addCompletedHandler:(MTLCommandBufferHandler)block { completes++; }
@end
int main(void) { @autoreleasepool {
    TestLayer *layer=[TestLayer layer];
    for (NSString *key in @[@"filtered",@"scaled",@"bright"]) [layer setValue:@YES forKey:key];
    GameFrame *frame=[GameFrame new];
    frame.layer=layer;
    frame.texture=(id)[Target new];
    int errors=0;
    for (int i=1;i<=2;i++) {
        attempts=draws=completes=0;
        failAt=i;
        id skipped=[layer filter:frame in:(id)layer];
        errors += skipped!=nil || draws!=0 || completes!=0;
        attempts=draws=completes=failAt=0;
        id next=[layer filter:frame in:(id)layer];
        if (!next || draws!=3 || completes!=1) return 2;
    }
    printf("invalid_draws=%d failed_skips=%d retries=2\n",invalid,errors);
    return !!(errors || invalid);
}}
