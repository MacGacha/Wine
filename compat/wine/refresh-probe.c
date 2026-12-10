/* SPDX-License-Identifier: GPL-3.0-only */
/* MacGacha — https://github.com/deruta74/MacGacha — see LICENSE and NOTICE (additional term under GPL section 7(b)). */
#include <windows.h>
#include <stdio.h>

static BOOL read_mode(DWORD index, DEVMODEW *mode)
{
    ZeroMemory(mode, sizeof(*mode));
    mode->dmSize = sizeof(*mode);
    return EnumDisplaySettingsW(NULL, index, mode);
}

static BOOL same_shape(const DEVMODEW *a, const DEVMODEW *b)
{
    return a->dmPelsWidth == b->dmPelsWidth && a->dmPelsHeight == b->dmPelsHeight &&
           a->dmBitsPerPel == b->dmBitsPerPel && a->dmDisplayOrientation == b->dmDisplayOrientation &&
           ((a->dmDisplayFlags ^ b->dmDisplayFlags) & DM_INTERLACED) == 0 &&
           a->dmDisplayFixedOutput == b->dmDisplayFixedOutput;
}

static void print_mode(const char *phase, const DEVMODEW *mode)
{
    printf("%s: %lux%lu %lu bpp @ %lu Hz (flags %#lx, fixed output %lu, orientation %lu)\n",
           phase, mode->dmPelsWidth, mode->dmPelsHeight, mode->dmBitsPerPel, mode->dmDisplayFrequency,
           mode->dmDisplayFlags, mode->dmDisplayFixedOutput, mode->dmDisplayOrientation);
}

int main(void)
{
    DEVMODEW before, registry, candidate, after_request, after_restore, listed;
    DWORD index;
    LONG change, reset;

    if (!read_mode(ENUM_CURRENT_SETTINGS, &before) || !read_mode(ENUM_REGISTRY_SETTINGS, &registry))
    {
        fputs("Cannot read the current and registry modes\n", stderr);
        return 1;
    }
    print_mode("ENUM_CURRENT_SETTINGS before", &before);
    if (!same_shape(&before, &registry) || registry.dmPosition.x != before.dmPosition.x ||
        registry.dmPosition.y != before.dmPosition.y)
    {
        print_mode("ENUM_REGISTRY_SETTINGS", &registry);
        fputs("Refusing to run: the NULL restore could request a different display configuration\n", stderr);
        return 1;
    }
    for (index = 0; ; ++index)
    {
        if (!read_mode(index, &candidate)) break;
        if (same_shape(&before, &candidate) && candidate.dmDisplayFrequency > 1 &&
            candidate.dmDisplayFrequency != before.dmDisplayFrequency)
            goto found;
    }
    puts("No alternative refresh for the current resolution, depth and flags. No mode requested.");
    return 77;

found:
    candidate.dmFields &= ~DM_POSITION;
    print_mode("Request (CDS_FULLSCREEN)", &candidate);
    change = ChangeDisplaySettingsExW(NULL, &candidate, NULL, CDS_FULLSCREEN, NULL);
    printf("ChangeDisplaySettingsExW returned %ld\n", change);
    if (!read_mode(ENUM_CURRENT_SETTINGS, &after_request)) return 1;
    print_mode("ENUM_CURRENT_SETTINGS after request", &after_request);
    if (!same_shape(&before, &after_request))
    {
        fputs("Refusing NULL restore after an unexpected change in display configuration\n", stderr);
        return 1;
    }
    reset = ChangeDisplaySettingsExW(NULL, NULL, NULL, 0, NULL);
    printf("ChangeDisplaySettingsExW(NULL) returned %ld\n", reset);
    if (!read_mode(ENUM_CURRENT_SETTINGS, &after_restore)) return 1;
    print_mode("ENUM_CURRENT_SETTINGS after restore", &after_restore);
    if (!read_mode(index, &listed) || !same_shape(&candidate, &listed) ||
        candidate.dmDisplayFrequency != listed.dmDisplayFrequency)
    {
        fputs("The alternative refresh is no longer enumerated\n", stderr);
        return 1;
    }
    return change != DISP_CHANGE_SUCCESSFUL || reset != DISP_CHANGE_SUCCESSFUL ||
           !same_shape(&before, &after_restore) || after_restore.dmDisplayFrequency != before.dmDisplayFrequency ||
           after_request.dmDisplayFrequency != before.dmDisplayFrequency;
}
