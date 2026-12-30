#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# MacGacha — https://github.com/deruta74/MacGacha — see LICENSE and NOTICE (additional term under GPL section 7(b)).
"""Exercise the prepared Wine loader's optional Rosetta callbacks without Apple graphics."""
import argparse
from pathlib import Path
import subprocess
import tempfile

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('source', type=Path, help='Prepared Wine 11.22 source tree')
args = parser.parse_args()
loader = (args.source / 'dlls/ntdll/unix/loader.c').read_text()
start = loader.index('static pthread_once_t non_native_init_once')
end = loader.index('#elif defined(__x86_64__)', start)

# Each invocation has a fresh pthread_once. A partial provider must not be
# queried as usable or invoked, even when it advertises support.
program = r'''
#include <assert.h>
#include <dlfcn.h>
#include <pthread.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/utsname.h>
typedef int BOOL, NTSTATUS;
#define TRUE 1
#define FALSE 0
#define STATUS_SUCCESS 0
#define TRACE(...) ((void)0)
struct pe_module_loaded_params { void *start, *end; };
enum { CAN_REGISTER = 1, CAN_QUERY = 2, SUPPORTED = 4, LOAD_ERROR = 8, NO_PATH = 16 };
static int flags, opens, registrations;
static char data[16];

static void mark(void *first, void *last)
{
    assert(first == data && last == data + sizeof(data));
    ++registrations;
}

static bool supports(void)
{
    if (!(flags & CAN_REGISTER)) {
        fputs("Wine queried support without a registration callback\n", stderr);
        exit(2);
    }
    return flags & SUPPORTED;
}

static void *open_library(const char *path, int mode)
{
    assert(!strcmp(path, "fixture") && mode == RTLD_LOCAL);
    ++opens;
    return flags & LOAD_ERROR ? NULL : data;
}

static void *lookup(void *handle, const char *name)
{
    assert(handle == data);
    if (!strcmp(name, "register_non_native_code_region")) return flags & CAN_REGISTER ? mark : NULL;
    assert(!strcmp(name, "supports_non_native_code_regions"));
    return flags & CAN_QUERY ? supports : NULL;
}

#define dlopen open_library
#define dlsym lookup
''' + loader[start:end] + r'''
int main(int argc, char **argv)
{
    struct pe_module_loaded_params args = {data, data + sizeof(data)};
    assert(argc == 2);
    flags = atoi(argv[1]);
    if (flags & NO_PATH) unsetenv("CX_APPLEGPTK_LIBD3DSHARED_PATH");
    else setenv("CX_APPLEGPTK_LIBD3DSHARED_PATH", "fixture", 1);
    assert(pe_module_loaded(&args) == STATUS_SUCCESS);
    assert(pe_module_loaded(&args) == STATUS_SUCCESS);
    assert(opens == ((flags & NO_PATH) ? 0 : 1));
    assert(registrations == (flags == (CAN_REGISTER | CAN_QUERY | SUPPORTED) ? 2 : 0));
}
'''
with tempfile.TemporaryDirectory() as tmp:
    binary = Path(tmp) / 'regions'
    subprocess.run(['/usr/bin/clang', '-x', 'c', '-Wall', '-Wextra', '-Werror',
                    '-fsanitize=address,undefined', '-o', str(binary), '-'],
                   input=program, text=True, check=True)
    for flags in [16, 8, *range(8)]:
        subprocess.run([binary, str(flags)], check=True)
print('Code regions passed: absent path, load failure, partial API, disabled and enabled support')
