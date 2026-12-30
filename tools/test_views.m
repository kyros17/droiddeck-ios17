// SPDX-License-Identifier: GPL-3.0-only
#import "../wine/Gamescope.m"
int get_float_gamma_ramp(float *ramp, int *serial) { return 0; }
@interface CountingTexture : NSObject
@property MTLPixelFormat pixelFormat;
@property int views;
@end
@implementation CountingTexture
- (id)newTextureViewWithPixelFormat:(MTLPixelFormat)format {
    if (format != plain(_pixelFormat)) abort();
    ++_views;
    return _pixelFormat == MTLPixelFormatBGRA8Unorm_sRGB ? (id)[NSObject new] : self;
}
@end
int main(void) { @autoreleasepool {
    CountingTexture *t=[CountingTexture new];
    for (NSInteger format=0; format<3; ++format) {
        t.pixelFormat=((MTLPixelFormat[]){MTLPixelFormatBGRA8Unorm,MTLPixelFormatRGB10A2Unorm,MTLPixelFormatBGR10A2Unorm})[format];
        for(int i=0;i<120;i++) if (filter_source((id)t)!=(id)t) return 2;
    }
    int linear=t.views;
    t.pixelFormat=MTLPixelFormatBGRA8Unorm_sRGB;
    id view = filter_source((id)t);
    if (!view || view == t) return 3;
    printf("linear=%d srgb=%d\n",linear,t.views-linear);
    int srgb = t.views - linear;
    t.pixelFormat = MTLPixelFormatInvalid;
    return linear || srgb != 1 || filter_source((id)t) != nil || filter_source(nil) != nil;
}}
