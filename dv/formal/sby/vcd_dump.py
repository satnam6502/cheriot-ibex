#!/usr/bin/env python3
# Copyright lowRISC contributors.
# Licensed under the Apache License, Version 2.0 (see LICENSE for details).
# SPDX-License-Identifier: Apache-2.0

'''
Print selected signals of a (flat) VCD trace as a table with one column per time step.

usage: vcd_dump.py trace.vcd [--all] <regex> [<regex> ...]   signals whose name fully matches a regex
       vcd_dump.py trace.vcd --list [<regex>]                list signal names

Time steps in which none of the selected signals changes are left out, unless --all is given.
'''

import re
import sys


def read(path):
    names = {}   # id -> [names]
    values = {}  # id -> {time: value}
    t = 0
    times = []
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            if line.startswith('$var'):
                p = line.split()
                names.setdefault(p[3], []).append(p[4])
            elif line[0] == '#':
                t = int(line[1:])
                times.append(t)
            elif line[0] == 'b':
                v, c = line[1:].split()
                values.setdefault(c, {})[t] = v
            elif line[0] in '01xz' and not line.startswith('$'):
                values.setdefault(line[1:], {})[t] = line[0]
    return names, values, sorted(set(times))


def fmt(v):
    if v is None:
        return '?'
    if len(v) > 1 and set(v) <= set('01'):
        return format(int(v, 2), 'x')
    return v


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    path = sys.argv[1]
    names, values, times = read(path)
    if sys.argv[2] == '--list':
        pat = re.compile(sys.argv[3]) if len(sys.argv) > 3 else None
        for n in sorted({n for ns in names.values() for n in ns}):
            if pat is None or pat.search(n):
                print(n)
        return
    args = sys.argv[2:]
    show_all = '--all' in args
    pats = [re.compile(p) for p in args if p != '--all']
    rows = []
    for pat in pats:
        for c, ns in names.items():
            for n in ns:
                if pat.fullmatch(n):
                    cur = None
                    row = []
                    for t in times:
                        cur = values.get(c, {}).get(t, cur)
                        row.append(fmt(cur))
                    rows.append((n, row))
    keep = [i for i, t in enumerate(times)
            if show_all or i == 0 or any(r[i] != r[i - 1] for _, r in rows)]
    width = max((len(n) for n, _ in rows), default=0)
    print(' ' * width, ' '.join(f'{times[i]:>9}' for i in keep))
    for n, row in rows:
        print(f'{n:<{width}}', ' '.join(f'{row[i]:>9}' for i in keep))


if __name__ == '__main__':
    main()
