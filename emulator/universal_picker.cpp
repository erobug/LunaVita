// SPDX-License-Identifier: GPL-2.0-or-later
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#pragma comment(lib, "gdi32.lib")
#pragma comment(lib, "user32.lib")

namespace lunavita {
// Sample one visible client pixel on explicit click. Screen DC also works
// with GPU swapchains. Reject occluded points and clicks outside this window.
int sample_client(void *native, float u, float v) {
    HWND window=static_cast<HWND>(native);
    RECT client{};
    if (!window || u<0 || v<0 || u>=1 || v>=1 || !GetClientRect(window,&client))
        return -1;
    POINT p{LONG(u*client.right), LONG(v*client.bottom)};
    if (!ClientToScreen(window,&p) || WindowFromPoint(p)!=window)
        return -1;
    HDC dc=GetDC(nullptr);
    if (!dc) return -1;
    COLORREF color=GetPixel(dc,p.x,p.y);
    ReleaseDC(nullptr,dc);
    if (color==CLR_INVALID) return -1;
    return (GetRValue(color)<<16) | (GetGValue(color)<<8) | GetBValue(color);
}
} // namespace lunavita
