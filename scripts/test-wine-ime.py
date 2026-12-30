#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# MacGacha — https://github.com/deruta74/MacGacha — see LICENSE and NOTICE (additional term under GPL section 7(b)).
"""Check the production macdrv input-method geometry without a GUI or typing."""
import argparse
from pathlib import Path
import subprocess
import tempfile

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('source', type=Path, help='Prepared Wine 11.22 source tree')
args = parser.parse_args()
driver = args.source / 'dlls/winemac.drv'
window = (driver / 'cocoa_window.m').read_text()
start = window.find('static NSRect ime_candidate_rect(')
if start < 0:
    raise SystemExit('IME candidate positioning missing from the macOS driver')
end = window.index('\n}\n', start) + 3
conversion = (driver / 'macdrv_cocoa.h').read_text()
a = conversion.index('static inline CGRect cgrect_mac_from_win(')
b = conversion.index('\n}\n', a) + 3

program = '''
#import <Foundation/Foundation.h>
#include <assert.h>
#include <stdbool.h>
static bool retina_on;
''' + conversion[a:b] + window[start:end] + '''
int main(void)
{
    NSRect view = NSMakeRect(-960, 0, 960, 720), other = NSMakeRect(0, 0, 1440, 900);
    NSRect point = NSMakeRect(-800, 500, 1, 1), area = NSMakeRect(-500, 108, 25, 18);
    assert(NSEqualRects(ime_candidate_rect(point, view), point));
    assert(NSEqualRects(ime_candidate_rect(area, view), area));
    retina_on = true;
    NSRect retina = NSRectFromCGRect(cgrect_mac_from_win(CGRectMake(-1600, 1000, 1, 1)));
    assert(NSEqualRects(ime_candidate_rect(retina, view), point));
    NSRect clipped = ime_candidate_rect(NSMakeRect(-970, -25, 20, 30), view);
    assert(NSEqualRects(clipped, NSMakeRect(-960, 0, 10, 5)));
    NSRect fallback = ime_candidate_rect(NSZeroRect, view);
    assert(!NSIsEmptyRect(fallback) && NSContainsRect(view, fallback));
    assert(NSMinX(fallback) > NSMinX(view) && NSMinY(fallback) > NSMinY(view));
    assert(NSEqualRects(ime_candidate_rect(other, view), fallback));
    assert(NSEqualRects(ime_candidate_rect(NSMakeRect(-500, 0, 0, 0), view), fallback));
    assert(NSContainsRect(other, ime_candidate_rect(point, other)));
    NSRect tiny = NSMakeRect(2, 6, 1, 1);
    assert(NSEqualRects(ime_candidate_rect(NSZeroRect, tiny), tiny));
    assert(NSEqualRects(ime_candidate_rect(point, NSZeroRect), point));
    puts("IME placement passed: Retina, negative coordinates, clipping, missing and stale anchors");
}
'''
with tempfile.TemporaryDirectory() as tmp:
    binary = Path(tmp) / 'ime-geometry'
    subprocess.run(['/usr/bin/clang', '-x', 'objective-c', '-Wall', '-Wextra', '-Werror',
                    '-framework', 'Foundation', '-fsanitize=address,undefined',
                    '-o', str(binary), '-'], input=program, text=True, check=True)
    subprocess.run([binary], check=True)
