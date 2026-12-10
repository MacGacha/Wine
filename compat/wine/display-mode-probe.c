/* SPDX-License-Identifier: GPL-3.0-only */
/* MacGacha — https://github.com/deruta74/MacGacha — see LICENSE and NOTICE (additional term under GPL section 7(b)). */
#include <CoreGraphics/CoreGraphics.h>
#include <errno.h>
#include <fcntl.h>
#include <spawn.h>
#include <stdatomic.h>
#include <stdint.h>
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

static int read_display(CGDirectDisplayID id, struct display_snapshot *result)
{
    CGDisplayModeRef mode = CGDisplayCopyDisplayMode(id);
    if (!mode) return 0;
    *result = (struct display_snapshot){
        id, CGDisplayModeGetIODisplayModeID(mode), CGDisplayModeGetWidth(mode),
        CGDisplayModeGetHeight(mode), CGDisplayModeGetPixelWidth(mode),
        CGDisplayModeGetPixelHeight(mode), CGDisplayModeGetRefreshRate(mode)
    };
    CGDisplayModeRelease(mode);
    return 1;
}

static void print_display(const char *phase, const struct display_snapshot *d, CGDirectDisplayID primary)
{
    printf("%s: display=%u%s mode=%d %zux%zu (pixels %zux%zu) @ %.3f Hz\n",
           phase, d->id, d->id == primary ? " primary" : "",
           d->mode, d->width, d->height, d->pixel_width, d->pixel_height, d->hz);
}

static unsigned int snapshot(const char *phase, struct display_snapshot *result,
                             CGDirectDisplayID *primary)
{
    CGDirectDisplayID displays[max_displays];
    uint32_t count;
    *primary = CGMainDisplayID();
    if (CGGetActiveDisplayList(max_displays, displays, &count) != kCGErrorSuccess || !count)
    {
        fprintf(stderr, "%s: no active CoreGraphics displays\n", phase);
        return 0;
    }
    for (uint32_t i = 0; i < count; ++i)
    {
        if (!read_display(displays[i], &result[i])) return 0;
        print_display(phase, &result[i], *primary);
    }
    return *primary == CGMainDisplayID() ? count : 0;
}

static int same_mode(struct display_snapshot a, struct display_snapshot b)
{
    return a.id == b.id && a.mode == b.mode && a.width == b.width && a.height == b.height &&
           a.pixel_width == b.pixel_width && a.pixel_height == b.pixel_height && a.hz == b.hz;
}

extern char **environ;

static int spawn_probe(char **argv, pid_t *pid, int *to_probe, int *from_probe)
{
    int tx[2] = {-1, -1}, rx[2] = {-1, -1}, ok = 0;
    posix_spawn_file_actions_t actions;
    if (pipe(tx) || pipe(rx) || fcntl(tx[1], F_SETNOSIGPIPE, 1) == -1 ||
        fcntl(rx[0], F_SETFL, O_NONBLOCK) == -1 || posix_spawn_file_actions_init(&actions))
        goto done;
    if (!posix_spawn_file_actions_adddup2(&actions, tx[0], STDIN_FILENO) &&
        !posix_spawn_file_actions_adddup2(&actions, rx[1], STDOUT_FILENO) &&
        !posix_spawn_file_actions_addclose(&actions, tx[0]) &&
        !posix_spawn_file_actions_addclose(&actions, tx[1]) &&
        !posix_spawn_file_actions_addclose(&actions, rx[0]) &&
        !posix_spawn_file_actions_addclose(&actions, rx[1]) &&
        !posix_spawn(pid, argv[0], &actions, NULL, argv, environ))
    {
        *to_probe = tx[1];
        *from_probe = rx[0];
        tx[1] = rx[0] = -1;
        ok = 1;
    }
    posix_spawn_file_actions_destroy(&actions);

done:
    for (int i = 0; i < 2; ++i)
    {
        if (tx[i] >= 0) close(tx[i]);
        if (rx[i] >= 0) close(rx[i]);
    }
    return ok;
}

static int check_request(int to_probe, int from_probe, unsigned int *phase,
                         const struct display_snapshot *preflight)
{
    static const char operations[] = {'C', 'R'};
    struct display_snapshot current;
    char operation;
    ssize_t received = read(from_probe, &operation, 1);
    if (!received || (received < 0 && (errno == EAGAIN || errno == EINTR))) return 1;
    if (received < 0 || *phase >= sizeof(operations) || operation != operations[*phase])
    {
        fputs("Unexpected refresh probe protocol\n", stderr);
        return 0;
    }

    /* Sample immediately before unblocking the Windows call. This is not
     * atomic with ChangeDisplaySettingsExW or the driver's own mode check. */
    if (CGMainDisplayID() != preflight->id || !read_display(preflight->id, &current) ||
        CGMainDisplayID() != preflight->id || !same_mode(*preflight, current) ||
        atomic_load(&mode_changes))
    {
        fputs("Refusing mode request: native display configuration changed since preflight\n", stderr);
        return 0;
    }
    if (write(to_probe, "+", 1) != 1) return 0;
    print_display(*phase ? "before NULL restore" : "before Windows request", &current, preflight->id);
    ++*phase;
    return 1;
}

int main(int argc, char **argv)
{
    struct display_snapshot before[max_displays], after[max_displays], *primary_mode = NULL;
    CGDirectDisplayID primary_before, primary_after;
    unsigned int first, last, changes, phase = 0;
    pid_t pid, waited;
    int status, to_probe, from_probe, protocol_ok;

    setvbuf(stdout, NULL, _IONBF, 0);
    if (argc == 1) return !snapshot("current", before, &primary_before);
    if (CGDisplayRegisterReconfigurationCallback(reconfigured, NULL) != kCGErrorSuccess)
    {
        fputs("Cannot observe CoreGraphics display reconfiguration\n", stderr);
        return 1;
    }

    first = snapshot("before", before, &primary_before);
    for (unsigned int i = 0; i < first; ++i)
        if (before[i].id == primary_before) primary_mode = &before[i];
    if (!primary_mode)
    {
        fputs("Cannot snapshot the native primary display\n", stderr);
        CGDisplayRemoveReconfigurationCallback(reconfigured, NULL);
        return 1;
    }
    /* Wine truncates the native rate to a DWORD. Its 60 Hz fallback for
     * unknown nominal rates is not evidence of a measured refresh. */
    if (!(primary_mode->hz >= 1 && primary_mode->hz <= UINT32_MAX))
    {
        fputs("Unsupported: native primary nominal refresh is zero or unknown\n", stderr);
        CGDisplayRemoveReconfigurationCallback(reconfigured, NULL);
        return 77;
    }
    if (!spawn_probe(argv + 1, &pid, &to_probe, &from_probe))
    {
        fputs("Cannot start the Windows refresh probe with observer pipes\n", stderr);
        CGDisplayRemoveReconfigurationCallback(reconfigured, NULL);
        return 1;
    }

    protocol_ok = dprintf(to_probe, "Hz %u\n", (unsigned int)primary_mode->hz) > 0;
    if (!protocol_ok) close(to_probe);
    do
    {
        if (protocol_ok && !check_request(to_probe, from_probe, &phase, primary_mode))
        {
            protocol_ok = 0;
            close(to_probe); /* EOF denies the request and lets the child exit. */
        }
        CFRunLoopRunInMode(kCFRunLoopDefaultMode, 0.05, false);
        waited = waitpid(pid, &status, WNOHANG);
        if (!waited) usleep(20000);
    } while (!waited || (waited < 0 && errno == EINTR));
    if (protocol_ok) close(to_probe);
    close(from_probe);

    CFRunLoopRunInMode(kCFRunLoopDefaultMode, 0.25, false);
    last = snapshot("after", after, &primary_after);
    CGDisplayRemoveReconfigurationCallback(reconfigured, NULL);
    changes = atomic_load(&mode_changes);
    printf("macOS mode-change notifications: %u\n", changes);
    if (first != last || primary_before != primary_after || changes) return 1;
    for (unsigned int i = 0; i < first; ++i)
    {
        unsigned int j;
        for (j = 0; j < last && !same_mode(before[i], after[j]); ++j) {}
        if (j == last) return 1;
    }
    if (!protocol_ok || waited < 0 || !WIFEXITED(status)) return 1;
    if (WEXITSTATUS(status)) return WEXITSTATUS(status);
    if (phase != 2)
    {
        fputs("Windows refresh probe did not complete both pre-request checks\n", stderr);
        return 1;
    }
    puts("Native display modes unchanged and zero matching reconfiguration notifications.");
    return 0;
}
