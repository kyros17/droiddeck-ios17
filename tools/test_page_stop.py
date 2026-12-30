# SPDX-License-Identifier: GPL-3.0-only
"""Emit a simulator fixture using the host and session shutdown fragments."""
from pathlib import Path
import sys

root, output = map(Path, sys.argv[1:])
h = (root / 'fexwasm/wine/host.mm').read_text()
s = (root / 'wine/Session.m').read_text()
stop = h[h.rindex('extern "C"', 0, h.index('fexwasm_stop()')):h.index('// iOS starts to end programs')]
check = s[s.index('    ios_pool_end_session();', s.index('void session_end(')):s.index('    int metal = vulkan_end()')]
output.write_text(r'''
#import <UIKit/UIKit.h>
#import <WebKit/WebKit.h>
#include <atomic>
#include <mutex>
#include <vector>
#include <cassert>
static std::mutex reporting, buffersLock;
static int closed, reported, reclaimed;
static bool unclean, present, delayed;
static void say(NSString *s, ...) {
    if ([s containsString:@"pages closed"]) ++reported;
}
constexpr unsigned kMostThreads = 1, kScratch = 0, kScratchSize = 1;
struct Process {
    bool ended;
    id page; WKWebView *web;
    char window[1];
    int *runtime;
};
static std::vector<Process *> over;
static std::atomic<Process *> processes[1];
static std::vector<int> views, buffers;
static void closeChannel(Process *, unsigned) { ++closed; }
static void (^pending)(void);
static void enqueue(void (^job)(void)) {
    if (delayed) pending = job;
    else job();
}
#define dispatch_async(queue, job) enqueue(job)
#define dispatch_semaphore_wait(sem, time) dispatch_semaphore_wait(sem, DISPATCH_TIME_NOW)
#define munmap(a, b) ((void)0)
''' + stop + r'''
#define dlsym(handle, name) (present ? &fexwasm_stop : nullptr)
static void ios_pool_end_session() {}
static void finish() {
''' + check + r'''
    ++reclaimed;
}
int main() {
    @autoreleasepool {
        finish(); // classic without the optional symbol
        assert(reclaimed == 1 && !unclean);
        present = true;
        finish(); // no pages
        assert(reclaimed == 2 && !unclean);
        processes[0] = new Process{};
        finish();
        assert(reclaimed == 3 && closed == 1 && reported == 1 && !unclean);
        processes[0] = new Process{};
        delayed = true;
        finish();
        assert(pending && closed == 1);
        printf("blocked=%d earlyCleanup=%d falseReport=%d\n", unclean, reclaimed - 3, reported - 1);
        pending();
        pending = nil;
        assert(closed == 2);
        return !unclean || reclaimed != 3 || reported != 1;
    }
}
''')
