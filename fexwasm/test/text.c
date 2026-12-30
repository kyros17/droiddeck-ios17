// A 32-bit program that measures and draws text, icons and controls with GDI and prints what came out: both kinds of CPU have to print the same.
// i686-w64-mingw32-clang -O1 text.c -o text32.exe -luser32 -lgdi32
#include <windows.h>
#include <stdio.h>

enum { W = 200, H = 60 };
static unsigned *bits;
static HDC dc;

static void clear(void) {
    GdiFlush();
    for (int i = 0; i < W * H; i++) bits[i] = 0xffffff;
}
static void drawn(const char *what, long result) {
    GdiFlush();
    unsigned sum = 0, n = 0;
    for (int i = 0; i < W * H; i++) {
        const unsigned v = bits[i] & 0xffffff;
        if (v != 0xffffff) n++;
        sum = sum * 31 + v;
    }
    printf("guest: text: %-18s result %ld, %u pixels, sum %08x\n", what, result, n, sum);
    fflush(stdout);
}
static LRESULT CALLBACK procedure(HWND w, UINT m, WPARAM a, LPARAM b) { return DefWindowProcA(w, m, a, b); }

int main(void) {
    dc = CreateCompatibleDC(NULL);
    BITMAPINFO info = {.bmiHeader = {sizeof info.bmiHeader, W, -H, 1, 32, BI_RGB}};
    HBITMAP b = CreateDIBSection(dc, &info, DIB_RGB_COLORS, (void **)&bits, NULL, 0);
    printf("guest: text: dc %d, bitmap %d, bits %d, type %lu\n", !!dc, !!b, !!bits, GetObjectType(b));
    if (!bits) return 1;
    printf("guest: text: select %d\n", !!SelectObject(dc, b));

    printf("guest: text: colours %08lx %08lx %08lx, screen %d x %d, icon %d\n", GetSysColor(COLOR_BTNFACE), GetSysColor(COLOR_WINDOW), GetSysColor(COLOR_BTNTEXT),
           GetSystemMetrics(SM_CXSCREEN), GetSystemMetrics(SM_CYSCREEN), GetSystemMetrics(SM_CXICON));
    NONCLIENTMETRICSW nm = {sizeof nm};
    BOOL ok = SystemParametersInfoW(SPI_GETNONCLIENTMETRICS, sizeof nm, &nm, 0);
    printf("guest: text: metrics %d, message font %ld %ls\n", ok, nm.lfMessageFont.lfHeight, nm.lfMessageFont.lfFaceName);
    fflush(stdout);
    HFONT f = CreateFontIndirectW(&nm.lfMessageFont);
    printf("guest: text: font %d, select %d\n", !!f, !!SelectObject(dc, f));
    TEXTMETRICW t = {0};
    ok = GetTextMetricsW(dc, &t);
    printf("guest: text: height %ld (%d), average %ld, ascent %ld\n", t.tmHeight, ok, t.tmAveCharWidth, t.tmAscent);
    SIZE s = {0};
    ok = GetTextExtentPoint32W(dc, L"Unable to load", 14, &s);
    printf("guest: text: extent %ld x %ld (%d)\n", s.cx, s.cy, ok);
    RECT r = {0, 0, 150, 0};
    int h = DrawTextW(dc, L"Unable to load Steam.dll, two lines", -1, &r, DT_CALCRECT | DT_WORDBREAK);
    printf("guest: text: measured %ld x %ld (%d)\n", r.right, r.bottom, h);
    fflush(stdout);

    clear();
    bits[5] = 0;
    drawn("own pixel", GetPixel(dc, 5, 0));
    clear();
    drawn("SetPixel", SetPixel(dc, 7, 7, RGB(1, 2, 3)));
    clear();
    RECT all = {10, 10, 50, 40};
    drawn("FillRect", FillRect(dc, &all, GetStockObject(BLACK_BRUSH)));
    clear();
    HBRUSH brush = CreateSolidBrush(RGB(10, 200, 30));
    drawn("solid brush", FillRect(dc, &all, brush));
    clear();
    drawn("PatBlt", PatBlt(dc, 3, 3, 20, 20, DSTINVERT));
    clear();
    SetTextColor(dc, RGB(200, 0, 0));
    SetBkMode(dc, TRANSPARENT);
    printf("guest: text: colour %08lx, mode %d\n", GetTextColor(dc), GetBkMode(dc));
    drawn("TextOut", TextOutW(dc, 4, 4, L"Unable to load", 14));
    clear();
    r = (RECT){0, 0, W, H};
    drawn("DrawText", DrawTextW(dc, L"Unable to load Steam.dll, two lines", -1, &r, DT_WORDBREAK));
    clear();
    HICON icon = LoadIconW(NULL, (LPCWSTR)IDI_ERROR);
    ICONINFO ii = {0};
    ok = GetIconInfo(icon, &ii);
    BITMAP bm = {0};
    GetObjectW(ii.hbmColor, sizeof bm, &bm);
    printf("guest: text: icon %d, info %d, %ld x %ld, %d bits\n", !!icon, ok, bm.bmWidth, bm.bmHeight, bm.bmBitsPixel);
    drawn("DrawIcon", DrawIconEx(dc, 2, 2, icon, 32, 32, 0, NULL, DI_NORMAL));
    clear();
    r = (RECT){5, 5, 90, 30};
    drawn("DrawFrameControl", DrawFrameControl(dc, &r, DFC_BUTTON, DFCS_BUTTONPUSH));

    WNDCLASSW c = {.lpfnWndProc = procedure, .hInstance = GetModuleHandleW(NULL), .lpszClassName = L"text", .hbrBackground = (HBRUSH)(COLOR_BTNFACE + 1)};
    RegisterClassW(&c);
    HWND w = CreateWindowW(L"text", L"text", WS_POPUP | WS_VISIBLE, 0, 0, W, H, NULL, NULL, c.hInstance, NULL);
    HWND k = CreateWindowW(L"BUTTON", L"OK", WS_CHILD | WS_VISIBLE, 60, 20, 80, 25, w, (HMENU)1, c.hInstance, NULL);
    HWND l = CreateWindowW(L"STATIC", L"Unable", WS_CHILD | WS_VISIBLE, 0, 0, 60, 20, w, (HMENU)2, c.hInstance, NULL);
    WCHAR name[16] = {0};
    GetWindowTextW(k, name, 16);
    GetClientRect(k, &r);
    printf("guest: text: window %d, button %d %ls %ld x %ld, label %d\n", !!w, !!k, name, r.right, r.bottom, !!l);
    MSG m;
    for (int i = 0; i < 20; i++) {
        while (PeekMessageW(&m, NULL, 0, 0, PM_REMOVE)) DispatchMessageW(&m);
        Sleep(10);
    }
    clear();
    HDC from = GetDC(w);
    drawn("window", BitBlt(dc, 0, 0, W, H, from, 0, 0, SRCCOPY));
    ReleaseDC(w, from);
    printf("guest: done\n");
    fflush(stdout);
    return 0;
}
