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
    fprintf(stderr, "%s: %lux%lu %lu bpp @ %lu Hz (flags %#lx, fixed output %lu, orientation %lu)\n",
            phase, mode->dmPelsWidth, mode->dmPelsHeight, mode->dmBitsPerPel, mode->dmDisplayFrequency,
            mode->dmDisplayFlags, mode->dmDisplayFixedOutput, mode->dmDisplayOrientation);
}

static BOOL restore_matches(const DEVMODEW *current)
{
    DEVMODEW registry;
    if (!read_mode(ENUM_REGISTRY_SETTINGS, &registry)) return FALSE;
    if (same_shape(current, &registry) && registry.dmPosition.x == current->dmPosition.x &&
        registry.dmPosition.y == current->dmPosition.y)
        return TRUE;
    print_mode("ENUM_REGISTRY_SETTINGS", &registry);
    return FALSE;
}

static BOOL native_unchanged(int operation)
{
    /* The observer snapshots the native primary again before granting permission.
     * This narrows, but cannot close, the race between that snapshot and Wine
     * handling the request. A concurrent native change in that window can still
     * make Wine take its real mode-set path. */
    if (putchar(operation) != EOF && !fflush(stdout) && getchar() == '+') return TRUE;
    fputs("Refusing mode request: native pre-request check did not grant permission\n", stderr);
    return FALSE;
}

int main(void)
{
    DEVMODEW before, current, candidate, after_request, after_restore, listed;
    char preflight[32];
    unsigned long native_hz;
    DWORD index;
    LONG change, reset;

    /* Stdout and stdin are reserved for the native observer protocol. */
    if (!fgets(preflight, sizeof(preflight), stdin) ||
        sscanf(preflight, "Hz %lu", &native_hz) != 1 || !native_hz)
    {
        fputs("Unsupported: no known native primary refresh from the observer\n", stderr);
        return 77;
    }
    if (!read_mode(ENUM_CURRENT_SETTINGS, &before))
    {
        fputs("Cannot read current Wine primary mode\n", stderr);
        return 1;
    }
    print_mode("ENUM_CURRENT_SETTINGS before", &before);
    if (before.dmDisplayFrequency != native_hz)
    {
        fprintf(stderr, "Wine primary refresh does not match native preflight (%lu Hz)\n", native_hz);
        return 1;
    }
    if (!restore_matches(&before))
    {
        fputs("Refusing to run: NULL restore could request different display configuration\n", stderr);
        return 1;
    }

    for (index = 0; ; ++index)
    {
        if (!read_mode(index, &candidate)) break;
        if (same_shape(&before, &candidate) && candidate.dmDisplayFrequency > 1 &&
            candidate.dmDisplayFrequency != before.dmDisplayFrequency)
            goto found;
    }
    fputs("No alternative refresh at the current resolution, depth and flags. No mode requested.\n", stderr);
    return 77;

found:
    candidate.dmFields &= ~DM_POSITION;
    print_mode("Request (CDS_FULLSCREEN)", &candidate);
    /* Compare Wine-reported sizes again after enumeration. Native pixel
     * dimensions are not interchangeable with Wine's Retina-aware size. */
    if (!read_mode(ENUM_CURRENT_SETTINGS, &current) || !same_shape(&candidate, &current) ||
        current.dmDisplayFrequency != native_hz)
    {
        fputs("Refusing mode request: Wine primary is no longer at the preflight mode\n", stderr);
        return 1;
    }
    if (!native_unchanged('C')) return 1;
    change = ChangeDisplaySettingsExW(NULL, &candidate, NULL, CDS_FULLSCREEN, NULL);
    fprintf(stderr, "ChangeDisplaySettingsExW returned %ld\n", change);
    if (change != DISP_CHANGE_SUCCESSFUL) return 1;
    if (!read_mode(ENUM_CURRENT_SETTINGS, &after_request)) return 1;
    print_mode("ENUM_CURRENT_SETTINGS after request", &after_request);
    if (!same_shape(&before, &after_request) || after_request.dmDisplayFrequency != native_hz ||
        !restore_matches(&after_request))
    {
        fputs("Refusing NULL restore after unexpected change in display configuration\n", stderr);
        return 1;
    }
    if (!native_unchanged('R')) return 1;
    reset = ChangeDisplaySettingsExW(NULL, NULL, NULL, 0, NULL);
    fprintf(stderr, "ChangeDisplaySettingsExW(NULL) returned %ld\n", reset);
    if (!read_mode(ENUM_CURRENT_SETTINGS, &after_restore)) return 1;
    print_mode("ENUM_CURRENT_SETTINGS after restore", &after_restore);

    if (!read_mode(index, &listed) || !same_shape(&candidate, &listed) ||
        candidate.dmDisplayFrequency != listed.dmDisplayFrequency)
    {
        fputs("The alternative refresh is no longer enumerated\n", stderr);
        return 1;
    }
    return reset != DISP_CHANGE_SUCCESSFUL || !same_shape(&before, &after_restore) ||
           after_restore.dmDisplayFrequency != native_hz;
}
