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
