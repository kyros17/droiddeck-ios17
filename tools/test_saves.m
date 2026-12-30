// SPDX-License-Identifier: GPL-3.0-only
// Exercise legacy save redirects with a blocked destination and retry.
#import "../app/Games.m"
#if !TARGET_OS_SIMULATOR
#error Simulator only
#endif
void probe_log(const char *fmt, ...) {}
static void put(NSString *path, NSString *value) {
    assert([NSFileManager.defaultManager createDirectoryAtPath:path.stringByDeletingLastPathComponent
                                  withIntermediateDirectories:YES attributes:nil error:nil]);
    assert([value writeToFile:path atomically:YES encoding:NSUTF8StringEncoding error:nil]);
}
static NSString *read_text(NSString *path) {
    return [NSString stringWithContentsOfFile:path encoding:NSUTF8StringEncoding error:nil];
}
int main(void) { @autoreleasepool {
    NSFileManager *fm = NSFileManager.defaultManager;
    NSString *root = [NSTemporaryDirectory() stringByAppendingPathComponent:NSUUID.UUID.UUIDString];
    NSString *proton = [root stringByAppendingPathComponent:@"proton"];
    int hidden = 0, restored = 0, kept = 0;
    NSArray *paths = @[@[@"Application Data", @"AppData/Roaming"],
                       @[@"Local Settings/Application Data", @"AppData/Local"],
                       @[@"My Documents", @"Documents"]];
    for (NSArray *pair in paths) {
        NSString *prefix = [root stringByAppendingPathComponent:NSUUID.UUID.UUIDString];
        NSString *user = [prefix stringByAppendingPathComponent:@"drive_c/users/steamuser"];
        NSString *old = [user stringByAppendingPathComponent:pair[0]];
        NSString *to = [user stringByAppendingPathComponent:pair[1]];
        NSString *save = [old stringByAppendingPathComponent:@"player.sav"];
        NSString *backup = [old stringByAppendingString:@" BACKUP"];
        put(save, @"player");
        put([old stringByAppendingPathComponent:@"slot"], @"old");
        put(to, @"blocked");
        make_prefix(proton, prefix, nil);
        assert([read_text(to) isEqual:@"blocked"]);
        hidden += ![read_text(save) isEqual:@"player"] || [fm fileExistsAtPath:backup];
        assert([fm moveItemAtPath:to toPath:[prefix stringByAppendingPathComponent:@"aside"] error:nil]);
        put([to stringByAppendingPathComponent:@"slot"], @"new");
        make_prefix(proton, prefix, nil);
        make_prefix(proton, prefix, nil);
        restored += [read_text(save) isEqual:@"player"] && [fm destinationOfSymbolicLinkAtPath:old error:nil] != nil;
        kept += [read_text([to stringByAppendingPathComponent:@"slot"]) isEqual:@"new"] &&
                [read_text([backup stringByAppendingPathComponent:@"slot"]) isEqual:@"old"];
    }
    printf("hidden=%d restored=%d preserved=%d\n", hidden, restored, kept);
    assert([fm removeItemAtPath:root error:nil]);
    return hidden || restored != 3 || kept != 3;
}}
