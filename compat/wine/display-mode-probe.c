/* SPDX-License-Identifier: GPL-3.0-only */
/* MacGacha — https://github.com/deruta74/MacGacha — see LICENSE and NOTICE (additional term under GPL section 7(b)). */
#include <CoreGraphics/CoreGraphics.h>
#include <errno.h>
#include <spawn.h>
#include <stdatomic.h>
#include <stdio.h>
#include <sys/wait.h>
#include <unistd.h>

enum { max_displays = 32 };
struct display_snapshot
{
    CGDirectDisplayID id;
    int mode;
    size_t width, height, pixel_width, pixel_height;
    double hz;
};

static atomic_uint mode_changes;

static void reconfigured(CGDirectDisplayID display, CGDisplayChangeSummaryFlags flags, void *context)
{
    (void)context;
    if (flags & (kCGDisplaySetModeFlag | kCGDisplaySetMainFlag | kCGDisplayAddFlag | kCGDisplayRemoveFlag))
    {
        atomic_fetch_add(&mode_changes, 1);
        fprintf(stderr, "macOS reconfiguration: id=%u flags=%#x\n", display, flags);
    }
}

static unsigned int snapshot(const char *phase, struct display_snapshot *result)
{
    CGDirectDisplayID displays[max_displays];
    uint32_t count;
    if (CGGetActiveDisplayList(max_displays, displays, &count) != kCGErrorSuccess || !count)
    {
        fprintf(stderr, "%s: no active CoreGraphics displays\n", phase);
        return 0;
    }

    for (uint32_t i = 0; i < count; ++i)
    {
        CGDisplayModeRef mode = CGDisplayCopyDisplayMode(displays[i]);
        if (!mode) return 0;
        struct display_snapshot d = {
            displays[i], CGDisplayModeGetIODisplayModeID(mode), CGDisplayModeGetWidth(mode),
            CGDisplayModeGetHeight(mode), CGDisplayModeGetPixelWidth(mode),
            CGDisplayModeGetPixelHeight(mode), CGDisplayModeGetRefreshRate(mode)
        };
        CGDisplayModeRelease(mode);
        result[i] = d;
        printf("%s: display=%u%s mode=%d %zux%zu (pixels %zux%zu) @ %.3f Hz\n",
               phase, d.id, d.id == CGMainDisplayID() ? " primary" : "",
               d.mode, d.width, d.height, d.pixel_width, d.pixel_height, d.hz);
    }
    return count;
}

static int same_mode(struct display_snapshot a, struct display_snapshot b)
{
    return a.id == b.id && a.mode == b.mode && a.width == b.width && a.height == b.height &&
           a.pixel_width == b.pixel_width && a.pixel_height == b.pixel_height && a.hz == b.hz;
}

extern char **environ;

int main(int argc, char **argv)
{
    struct display_snapshot before[max_displays], after[max_displays];
    unsigned int first, last, changes;
    pid_t pid, waited;
    int status;
    setvbuf(stdout, NULL, _IONBF, 0);
    if (argc == 1) return !snapshot("current", before);

    if (CGDisplayRegisterReconfigurationCallback(reconfigured, NULL) != kCGErrorSuccess)
    {
        fputs("Cannot observe CoreGraphics display reconfiguration\n", stderr);
        return 1;
    }
    first = snapshot("before", before);
    if (!first || posix_spawn(&pid, argv[1], NULL, NULL, argv + 1, environ))
    {
        CGDisplayRemoveReconfigurationCallback(reconfigured, NULL);
        return 1;
    }
    do
    {
        /* Pump the observer while the Windows probe is running. */
        CFRunLoopRunInMode(kCFRunLoopDefaultMode, 0.05, false);
        waited = waitpid(pid, &status, WNOHANG);
        if (!waited) usleep(20000);
    } while (!waited || (waited < 0 && errno == EINTR));
    CFRunLoopRunInMode(kCFRunLoopDefaultMode, 0.25, false);
    last = snapshot("after", after);
    CGDisplayRemoveReconfigurationCallback(reconfigured, NULL);
    changes = atomic_load(&mode_changes);
    printf("macOS mode-change notifications: %u\n", changes);
    if (first != last || changes) return 1;
    for (unsigned int i = 0; i < first; ++i)
    {
        unsigned int j;
        for (j = 0; j < last && !same_mode(before[i], after[j]); ++j) {}
        if (j == last) return 1;
    }
    if (waited < 0 || !WIFEXITED(status)) return 1;
    return WEXITSTATUS(status);
}
