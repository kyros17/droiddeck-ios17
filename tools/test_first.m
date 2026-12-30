// SPDX-License-Identifier: GPL-3.0-only
// Simulator callbacks only. No browser or Steam libraries are loaded.
#import "../app/CefHost.m"
#if !TARGET_OS_SIMULATOR
#error Simulator only
#endif
void probe_log(const char *fmt, ...) {}
void controls_composition(int state) {}
void controls_keyboard(bool open) {}
void catch_crashes(void) {}
void gamescope_keep(NSData *json) {}
void gamescope_wants(NSData *json) {}
NSString *steam_play_tools(void) { return nil; }
NSString *gamescope_screen(void) { return nil; }
#import "../app/ValveUpdate.m"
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
static int identifier(cef_browser_t *b) { return 1; }
static void drain(void) {
    [CATransaction flush];
    [NSRunLoop.mainRunLoop runUntilDate:[NSDate dateWithTimeIntervalSinceNow:.06]];
    [CATransaction flush];
}
int main(void) { @autoreleasepool {
    base = [NSTemporaryDirectory() stringByAppendingPathComponent:NSUUID.UUID.UUIDString];
    install();
    cef_browser_t browser = {.base.release = kept, .get_identifier = identifier};
    cef_client_t client = {0};
    Window win = {.id=1};
    screen=[[CefScreen alloc] initWithFrame:CGRectMake(0,0,1280,800)];
    CALayer *parent = screen.layer, *layer = CALayer.layer, *popup = CALayer.layer;
    [parent addSublayer:layer];
    layer.frame = CGRectMake(0,0,10,10);
    Page page = {.client=&client, .window=&win, .layer=(__bridge CFTypeRef)layer, .popup=(__bridge CFTypeRef)popup};
    cef_accelerated_paint_info_t info = {0};
    on_accelerated_paint(&page.render, &browser, PET_VIEW, 0, NULL, &info);
    int noSurface = has(in_use, @"good");
    int keptOld = has(@"40", @"good") && has(@"41", @"good");
    [FM removeItemAtPath:at(in_use, @"good") error:nil];
    install();
    drawn = false; [FM removeItemAtPath:at(in_use, @"good") error:nil]; page.pictures = 0;
    unsigned pixel = ~0U;
    on_paint(&page.render, &browser, PET_POPUP, 0, NULL, &pixel, 1, 1);
    drain();
    int popupOnly = has(in_use, @"good");
    drawn = false; [FM removeItemAtPath:at(in_use, @"good") error:nil]; page.pictures = 0;
    on_paint(&page.render, &browser, PET_VIEW, 0, NULL, &pixel, 1, 1);
    page.window = NULL;
    drain();
    int closed = has(in_use, @"good");
    page.window = &win; drawn = false; [FM removeItemAtPath:at(in_use, @"good") error:nil]; page.pictures = 0;
    layer.hidden = YES;
    on_paint(&page.render, &browser, PET_VIEW, 0, NULL, &pixel, 1, 1);
    drain();
    int hidden = has(in_use, @"good");
    layer.hidden = NO;
    parent.opacity = 0;
    page.pictures = 0;
    on_paint(&page.render, &browser, PET_VIEW, 0, NULL, &pixel, 1, 1);
    drain();
    int ancestor = has(in_use, @"good");
    parent.opacity = 1;
    [layer removeFromSuperlayer];
    page.pictures = 0;
    on_paint(&page.render, &browser, PET_VIEW, 0, NULL, &pixel, 1, 1);
    drain();
    int detached = has(in_use, @"good");
    printf("ancestor=%d detached=%d\n",ancestor,detached);
    [parent addSublayer:layer];
    on_paint(&page.render, &browser, PET_VIEW, 0, NULL, &pixel, 1, 1);
    int early = cef_host_drawn();
    drain();
    int valid = cef_host_drawn() && has(in_use, @"good") && layer.contents;
    on_paint(&page.render, &browser, PET_VIEW, 0, NULL, &pixel, 1, 1);
    drain();
    int pruned = !has(@"40", @"good") && has(@"41", @"good") && has(@"42", @"good");
    if (![FM removeItemAtPath:base error:nil]) abort();
    printf("noSurface=%d popup=%d closed=%d hidden=%d early=%d valid=%d keptOld=%d pruned=%d\n",
           noSurface, popupOnly, closed, hidden, early, valid, keptOld, pruned);
    return ancestor || detached || noSurface || popupOnly || closed || hidden || early || !valid || !keptOld || !pruned;
}}
