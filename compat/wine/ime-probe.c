/* SPDX-License-Identifier: GPL-3.0-only */
/* MacGacha — https://github.com/deruta74/MacGacha — see LICENSE and NOTICE (additional term under GPL section 7(b)). */
#include <windows.h>
#include <imm.h>
#include <stdio.h>

/* Wine exports this entry point, Windows SDK headers may omit it. */
BOOL WINAPI ImmSetActiveContext(HWND, HIMC, BOOL);

/* Hidden, borderless window. No typing, focus change or input-source selection.
 * The driver trace, not the successful IME call, proves delivery to macOS. */
int main(void)
{
    HWND window = CreateWindowW(L"STATIC", L"", WS_POPUP, 80, 80, 640, 480,
                                NULL, NULL, GetModuleHandleW(NULL), NULL);
    COMPOSITIONFORM control = { .dwStyle = CFS_POINT, .ptCurrentPos = { 44, 52 } };
    CANDIDATEFORM form = { .dwStyle = CFS_CANDIDATEPOS, .ptCurrentPos = { 172, 198 } };
    CANDIDATEFORM copy = {0};
    HIMC context;
    if (!window || !(context = ImmGetContext(window))) return 1;
    if (!ImmSetActiveContext(window, context, TRUE)) return 9;
    if (!ImmSetCompositionWindow(context, &control)) return 2;
    if (!ImmSetCandidateWindow(context, &form) || !ImmGetCandidateWindow(context, 0, &copy)) return 3;
    if (copy.dwStyle != CFS_CANDIDATEPOS || copy.ptCurrentPos.x != 172 || copy.ptCurrentPos.y != 198) return 4;
    form.dwStyle = CFS_EXCLUDE;
    SetRect(&form.rcArea, 240, 250, 252, 280);
    if (!ImmSetCandidateWindow(context, &form)) return 5;
    form.dwStyle = CFS_CANDIDATEPOS;
    form.dwIndex = 1;
    form.ptCurrentPos.x = 312;
    if (!ImmSetCandidateWindow(context, &form)) return 6;
    form.dwIndex = 0;
    form.dwStyle = CFS_DEFAULT;
    if (!ImmSetCandidateWindow(context, &form)) return 7;
    if (!ImmSetActiveContext(window, context, FALSE)) return 10;
    if (!ImmReleaseContext(window, context) || !DestroyWindow(window)) return 8;
    puts("IME forms accepted");
    return 0;
}
