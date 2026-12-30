// SPDX-License-Identifier: GPL-3.0-only
// Exercise promotion in a test-owned folder. No Steam installation or network.
#import "../app/ValveUpdate.m"
#if !TARGET_OS_SIMULATOR
#error Simulator only
#endif
void shell_note(const char *fmt, ...) {}
static void install(void) {
    for (NSString *v in @[@"40", @"41", @"42"]) {
        NSString *legacy = at(v, @"bins_misc_linuxarm64/legacycompat");
        if (![FM createDirectoryAtPath:legacy withIntermediateDirectories:YES attributes:nil error:nil] ||
            ![FM createDirectoryAtPath:at(v, @"have") withIntermediateDirectories:YES attributes:nil error:nil] ||
            ![v writeToFile:[legacy stringByAppendingPathComponent:@"file"] atomically:YES encoding:NSUTF8StringEncoding error:nil]) abort();
        for (NSString *leaf in @[@"legacycompat/iscriptevaluator.exe", @"steamclient.dll", @"steamclient64.dll"])
            [v writeToFile:at(v, [@"bins_misc_linuxarm64" stringByAppendingPathComponent:leaf]) atomically:YES encoding:NSUTF8StringEncoding error:nil];
        mark(v, @"have/bins_misc_linuxarm64");
        mark(v, @"complete");
        if (![v isEqual:@"42"]) mark(v, @"good");
    }
    in_use = @"42";
    mark(in_use, @"tried");
}

int main(void) { @autoreleasepool {
    base = [NSTemporaryDirectory() stringByAppendingPathComponent:NSUUID.UUID.UUIDString];
    install();
    if (versions().count != 3 || ![choose() isEqual:@"41"]) abort();
    const char *current = at(in_use, @"").fileSystemRepresentation;
    if (chmod(current, 0555)) abort();
    valve_works();
    bool failed = !has(in_use, @"good");
    if (chmod(current, 0755)) abort();
    bool kept = has(@"40", @"good") && has(@"41", @"good") && [choose() isEqual:@"41"];
    valve_works();
    bool retry = has(in_use, @"good") && !has(@"40", @"good") &&
                 has(@"41", @"good") && [choose() isEqual:@"42"];
    if (![FM removeItemAtPath:base error:nil]) abort();
    printf("writeFailed=%d kept=%d nextPromotion=%d\n", failed, kept, retry);
    return !(failed && kept && retry);
}}
