#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# MacGacha — https://github.com/deruta74/MacGacha — see LICENSE and NOTICE (additional term under GPL section 7(b)).
"""Test the production Wine 11.22 refresh-only policy without touching displays."""
import argparse
from pathlib import Path
import subprocess
import tempfile

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('source', type=Path, help='Prepared Wine 11.22 source tree')
args = parser.parse_args()

display = (args.source / 'dlls/winemac.drv/display.c').read_text()
start = display.find('struct keep_refresh_context\n')
if start == -1:
    raise SystemExit('Refresh-only policy is missing from the prepared source.')
end = display.index('\n}\n', display.index('static bool keep_display_refresh', start)) + 3

harness = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
typedef unsigned int DWORD;
typedef unsigned int CGDirectDisplayID;
#define DM_INTERLACED 2
#define DMDFO_STRETCH 1
#define TRACE(...) ((void)0)
typedef struct
{
    DWORD dmPelsWidth, dmPelsHeight, dmBitsPerPel, dmDisplayFlags;
    DWORD dmDisplayFixedOutput, dmDisplayOrientation, dmDisplayFrequency;
} DEVMODEW;
typedef const DEVMODEW *CGDisplayModeRef;
struct display_mode_descriptor { bool retina; };
static void display_mode_to_devmode_fields(CGDirectDisplayID id, CGDisplayModeRef mode,
                                           const struct display_mode_descriptor *desc, DEVMODEW *devmode)
{
    (void)id;
    *devmode = *mode;
    if (desc->retina)
    {
        devmode->dmPelsWidth *= 2;
        devmode->dmPelsHeight *= 2;
    }
}
POLICY
int main(void)
{
    const DEVMODEW current = {2560, 1440, 32, 0, 0, 0, 144};
    struct display_mode_descriptor desc = {0};
    DEVMODEW requested = current;
    struct keep_refresh_context context = {1, &desc, 32, &requested};

    requested.dmDisplayFrequency = 240;
    assert(keep_display_refresh(&current, &context));
    assert(requested.dmDisplayFrequency == 144);
    assert(!keep_display_refresh(&current, &context));

    const DEVMODEW different[] =
    {
        {1920, 1440, 32, 0, 0, 0, 240},
        {2560, 1080, 32, 0, 0, 0, 240},
        {2560, 1440, 16, 0, 0, 0, 240},
        {2560, 1440, 32, DM_INTERLACED, 0, 0, 240},
        {2560, 1440, 32, 0, DMDFO_STRETCH, 0, 240},
        {2560, 1440, 32, 0, 0, 1, 240},
    };
    for (size_t i = 0; i < sizeof(different) / sizeof(*different); ++i)
    {
        requested = different[i];
        assert(!keep_display_refresh(&current, &context));
        assert(requested.dmDisplayFrequency == 240);
    }

    requested = current;
    requested.dmDisplayFrequency = 240;
    context.bpp = 30;
    assert(!keep_display_refresh(&current, &context));
    assert(requested.dmDisplayFrequency == 240);

    context.bpp = 32;
    desc.retina = true;
    assert(!keep_display_refresh(&current, &context));
    requested.dmPelsWidth *= 2;
    requested.dmPelsHeight *= 2;
    assert(keep_display_refresh(&current, &context));
    assert(requested.dmDisplayFrequency == 144);
    puts("Refresh policy passed: refresh, same mode, resolution, depth, flags, orientation and Retina.");
}
'''
with tempfile.TemporaryDirectory() as tmp:
    binary = Path(tmp) / 'refresh-policy'
    subprocess.run(['/usr/bin/clang', '-std=c11', '-Wall', '-Wextra', '-Werror', '-x', 'c',
                    '-', '-o', binary], input=harness.replace('POLICY', display[start:end]), text=True, check=True)
    subprocess.run([binary], check=True)

cocoa = (args.source / 'dlls/winemac.drv/cocoa_app.m').read_text()
setter = cocoa.index('    - (BOOL) setMode:')
activation = cocoa.index('    - (void)applicationDidBecomeActive:')
set_mode = cocoa[setter:cocoa.index('\n    }', setter) + len('\n    }')]
# Exercise the actual queue drain, leaving out the subsequent window/UI work.
activate = cocoa[activation:cocoa.index('        [self updateFullscreenWindows];', activation)] + '    }'
sequence = r'''
#import <Foundation/Foundation.h>
#include <assert.h>
#include <stdbool.h>

@interface Mode : NSObject
@property unsigned int width, height, hz;
@end
@implementation Mode
@end

static Mode *make_mode(unsigned int width, unsigned int height, unsigned int hz)
{
    Mode *mode = [[[Mode alloc] init] autorelease];
    mode.width = width;
    mode.height = height;
    mode.hz = hz;
    return mode;
}

typedef Mode *CGDisplayModeRef;
typedef unsigned int CGDirectDisplayID;
enum { CGDisplayNoErr = 0 };
static Mode *desktop, *physical;
static BOOL active;
static unsigned int captures, switches, restores, releases;

static CGDisplayModeRef CGDisplayModeRetain(CGDisplayModeRef mode) { return [mode retain]; }
static void CGDisplayModeRelease(CGDisplayModeRef mode) { [mode release]; }
static CGDisplayModeRef CGDisplayCopyDisplayMode(CGDirectDisplayID display)
{
    assert(display == 1);
    return CGDisplayModeRetain(physical);
}
static int CGCaptureAllDisplays(void) { ++captures; return CGDisplayNoErr; }
static int CGReleaseAllDisplays(void) { ++releases; return CGDisplayNoErr; }
static void CGRestorePermanentDisplayConfiguration(void) { ++restores; physical = desktop; }
static int CGDisplaySetDisplayMode(CGDirectDisplayID display, CGDisplayModeRef mode, void *options)
{
    assert(display == 1 && !options);
    ++switches;
    physical = mode;
    return CGDisplayNoErr;
}

@interface Controller : NSObject
{
@public
    NSMutableDictionary *originalDisplayModes, *latentDisplayModes;
    BOOL displaysCapturedForFullscreen;
}
@end
@implementation Controller
- (instancetype)init
{
    if ((self = [super init]))
    {
        originalDisplayModes = [[NSMutableDictionary alloc] init];
        latentDisplayModes = [[NSMutableDictionary alloc] init];
    }
    return self;
}
- (void)dealloc
{
    [originalDisplayModes release];
    [latentDisplayModes release];
    [super dealloc];
}
+ (BOOL)isActive { return active; }
- (BOOL)mode:(CGDisplayModeRef)a matchesMode:(CGDisplayModeRef)b
{
    return a.width == b.width && a.height == b.height && a.hz == b.hz;
}
- (NSArray *)modesMatchingMode:(CGDisplayModeRef)mode forDisplay:(CGDirectDisplayID)display
{
    assert(display == 1);
    return @[mode];
}
- (void)transformProcessToForeground:(BOOL)foreground { assert(foreground); }
- (void)adjustWindowLevels {}
#define NSApp Controller
SET_MODE
ACTIVATE
#undef NSApp
@end

static unsigned int request(Controller *controller, Mode *mode)
{
    /* Stand-in for keep_display_refresh(), tested independently above. */
    __block unsigned int hz = mode.hz;
    assert([controller setMode:mode forDisplay:1 keepCurrent:^BOOL(CGDisplayModeRef current) {
        if (current.width != mode.width || current.height != mode.height || current.hz == hz)
            return NO;
        hz = current.hz;
        return YES;
    }]);
    return hz;
}

int main(void)
{
    @autoreleasepool
    {
        Controller *controller = [[[Controller alloc] init] autorelease];
        desktop = physical = make_mode(2560, 1440, 240);
        Mode *alternate = make_mode(2560, 1440, 180);
        Mode *resize = make_mode(1920, 1080, 240);
        Mode *other_resize = make_mode(1600, 900, 240);

        // Both a refresh-only request and an exact physical mode supersede a queued resize.
        for (Mode *replacement in @[alternate, desktop])
        {
            active = NO;
            assert(request(controller, resize) == 240);
            assert(controller->latentDisplayModes[@1] == resize && physical == desktop);
            assert(request(controller, replacement) == 240);
            assert(!controller->latentDisplayModes.count);
            active = YES;
            [controller applicationDidBecomeActive:nil];
            assert(physical == desktop && !captures && !switches);
        }

        // A duplicate resize stays queued. A different resize replaces it and is realized.
        active = NO;
        assert(request(controller, resize) == 240);
        assert(request(controller, resize) == 240);
        assert(controller->latentDisplayModes[@1] == resize);
        assert(request(controller, other_resize) == 240);
        assert(controller->latentDisplayModes[@1] == other_resize);
        assert(physical == desktop && !captures && !switches);
        active = YES;
        [controller applicationDidBecomeActive:nil];
        assert(!controller->latentDisplayModes.count);
        assert(physical == other_resize && captures == 1 && switches == 1);
        assert(controller->originalDisplayModes[@1] == desktop);

        // Saved-original restore must win even if the supplied policy would skip.
        assert([controller setMode:desktop forDisplay:1 keepCurrent:^BOOL(CGDisplayModeRef current) {
            (void)current;
            assert(!"saved-original restore must precede the policy");
            return YES;
        }]);
        assert(!controller->originalDisplayModes.count && physical == desktop);
        assert(captures == 1 && switches == 1 && restores == 1 && releases == 1);
        puts("Refresh sequences passed: superseded latent mode, queued resize activation and saved-original restore.");
    }
}
'''
with tempfile.TemporaryDirectory() as tmp:
    binary = Path(tmp) / 'refresh-sequence'
    source = sequence.replace('SET_MODE', set_mode).replace('ACTIVATE', activate)
    subprocess.run(['/usr/bin/clang', '-fno-objc-arc', '-fblocks', '-Wall', '-Wextra', '-Werror',
                    '-Wno-unused-parameter', '-x', 'objective-c', '-', '-framework', 'Foundation',
                    '-o', binary], input=source, text=True, check=True)
    subprocess.run([binary], check=True)
