// SPDX-License-Identifier: GPL-3.0-only
// Inject Steam Input reports into the same path used by the Windows game window.
#import "../app/SteamInput.m"
#if !TARGET_OS_SIMULATOR
#error Simulator only
#endif
static bool focus = true;
void controls_swap(int a, int b) {}
void probe_log(const char *fmt, ...) {}
bool controls_to_game(void) { return focus; }
void cef_host_type(int vk, const char *name, const char *text) {}
void *windows_function(const char *name) { return NULL; }

int main(void) { @autoreleasepool {
    SteamInput_Create("GamePad-1", NULL, NULL, 0, 0, 0, NULL, 0);
    uint8_t packet[20] = {0, 20, 0, 16}, out[20];
    int16_t x = -16948, left, right;
    memcpy(packet + 6, &x, 2);
    for (int i = INT16_MIN; i <= INT16_MAX; i++) {
        int16_t y = i;
        memcpy(packet + 8, &y, 2);
        memcpy(packet + 12, &y, 2);
        SteamInput_Send("GamePad-1", packet, sizeof packet);
        if (steam_input_pad(0, out) != 1) return 2;
        memcpy(&left, out + 8, 2);
        memcpy(&right, out + 12, 2);
        if (!i) printf("neutral left=%d right=%d\n", left, right);
        if (i && (left != -1-i || right != -1-i)) return 3;
        if (memcmp(packet, out, 8) || memcmp(packet+10, out+10, 2) || memcmp(packet+14, out+14, 6)) return 4;
    }
    focus = false;
    steam_input_pad(0, out);
    if (memcmp(out, (uint8_t[20]){0}, 20)) return 5;
    focus = true;
    SteamInput_Send("GamePad-1", (uint8_t[20]){0}, 20);
    steam_input_pad(0, out);
    return !!memcmp(out, (uint8_t[20]){0}, 20);
}}
