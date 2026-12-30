// SPDX-License-Identifier: GPL-3.0-only
// Run on the iOS simulator. No Steam, game, or window is needed.
#import "../app/Games.m"
#if !TARGET_OS_SIMULATOR
#error Simulator only
#endif

static int early, callbacks, result;
void probe_log(const char *fmt, ...) {}
void leaks_game(bool starts) {}
void share_note(const char *line) {
    if (strstr(line, "before it drew anything")) early++;
}

// Model the earliest possible reuse after MacIpc's game_over wakes waiters.
// Without a Windows module game_pictures() returns zero.
static void next_game(int code) {
    callbacks++;
    result = code;
    evaluator = false;
    asked_to_stop = false;
    pictures_before = game_pictures();
}

int main(void) {
    @autoreleasepool {
        game_over = next_game;
        evaluator = true;
        ended(1);
        asked_to_stop = true;
        ended(2);
        pictures_before = 1;
        ended(3);
        int stale = early;
        ended(4);
        printf("spurious=%d genuine=%d callbacks=%d\n", stale, early - stale, callbacks);
        return stale || early != 1 || callbacks != 4 || result != 4 || steam_is_stuck;
    }
}
