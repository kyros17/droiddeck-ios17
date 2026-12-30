// SPDX-License-Identifier: GPL-3.0-only
// Substitute only the bundled build number. No downloads or real Steam folders.
#import <Foundation/Foundation.h>
#if !TARGET_OS_SIMULATOR
#error Requires the simulator
#endif
@interface TestBundle : NSObject
+ (instancetype)mainBundle;
- (NSString *)pathForResource:(NSString *)name ofType:(NSString *)type;
@end
#define NSBundle TestBundle
#import "../app/ValveUpdate.m"
#undef NSBundle
@implementation TestBundle
+ (instancetype)mainBundle { return [self new]; }
- (NSString *)pathForResource:(NSString *)name ofType:(NSString *)type {
    return [base stringByAppendingPathComponent:name];
}
@end
void shell_note(const char *fmt, ...) {}
static void put(NSString *file) {
    if (![FM createDirectoryAtPath:file.stringByDeletingLastPathComponent withIntermediateDirectories:YES attributes:nil error:nil] ||
        ![@"42" writeToFile:file atomically:YES encoding:NSUTF8StringEncoding error:nil]) abort();
}
int main(void) { @autoreleasepool {
    base = [NSTemporaryDirectory() stringByAppendingPathComponent:NSUUID.UUID.UUIDString];
    put([base stringByAppendingPathComponent:@"steam-build"]);
    NSString *steam = [base stringByAppendingPathComponent:@"steam"];
    put([steam stringByAppendingPathComponent:@"laid_out"]);
    NSString *receipt = at(@"42", [@"have/" stringByAppendingString:FOR_WINDOWS]);
    NSString *file = at(@"42", @"bins_misc_linuxarm64/steamclient.dll");
    put(at(@"42", @"complete"));
    put(at(@"42", @"bins_misc_linuxarm64/legacycompat/iscriptevaluator.exe"));
    put(at(@"42", @"bins_misc_linuxarm64/steamclient64.dll"));
    put(receipt);
    int ready = valve_pinned_here(), started = valve_local(steam, false) != nil;
    put(file);
    if (![FM removeItemAtPath:receipt error:nil]) abort();
    int missing = valve_pinned_here();
    put(receipt);
    int repaired = valve_pinned_here() && valve_local(steam, false) && valve_here();
    printf("ready=%d selected=%d missingReceipt=%d repaired=%d\n", ready, started, missing, repaired);
    if (![FM removeItemAtPath:base error:nil]) abort();
    return ready || started || missing || !repaired;
}}
