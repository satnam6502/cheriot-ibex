#!/usr/bin/env python3
# Copyright lowRISC contributors.
# Licensed under the Apache License, Version 2.0 (see LICENSE for details).
# SPDX-License-Identifier: Apache-2.0

'''
Select a subset of the properties in a psgen generated SystemVerilog file.

psgen emits every property as `Name: assert property (...);` and leaves the assume/guarantee
sequencing to the JasperGold TCL it generates alongside. Tools that have no notion of JasperGold
tasks (sby, Aristotle) need that sequencing in the SystemVerilog itself, which is what this script
does. It is purely mechanical and never edits the body of a property:

  - properties named with --assert are kept as `assert property`
  - properties named with --assume are kept, with `assert property` turned into `assume property`
    (exactly what `psgen -slice` does for the slices leading up to the asserted one)
  - every other property is dropped
  - everything else in the file (wires, `ifndef REMOVE_SLICE_n guards) is copied verbatim

Names may be given on the command line or one per line in a file (--assert-file/--assume-file,
'#' starts a comment). `--list` prints the property names found in the input and exits.
'''

import argparse
import re
import sys

START = re.compile(r'^(\w+): assert property \(')


def parse(text):
    '''Split the file into ('text', str) and ('prop', name, str) chunks.'''
    chunks = []
    lines = text.split('\n')
    i = 0
    while i < len(lines):
        m = START.match(lines[i])
        if not m:
            chunks.append(('text', None, lines[i]))
            i += 1
            continue
        j = i
        while not lines[j].rstrip().endswith(');'):
            j += 1
        body = '\n'.join(lines[i:j + 1])
        assert body.count('(') == body.count(')'), f'unbalanced property {m.group(1)}'
        chunks.append(('prop', m.group(1), body))
        i = j + 1
    return chunks


def read_names(names, path):
    out = list(names or [])
    if path:
        with open(path) as f:
            for line in f:
                line = line.split('#')[0].strip()
                if line:
                    out.append(line)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument('input')
    ap.add_argument('-o', '--output')
    ap.add_argument('--assert', dest='asserts', nargs='*', default=[])
    ap.add_argument('--assert-file')
    ap.add_argument('--assume', dest='assumes', nargs='*', default=[])
    ap.add_argument('--assume-file')
    ap.add_argument('--list', action='store_true')
    args = ap.parse_args()

    with open(args.input) as f:
        chunks = parse(f.read())
    names = [c[1] for c in chunks if c[0] == 'prop']
    assert len(names) == len(set(names)), 'duplicate property names'

    if args.list:
        print('\n'.join(names))
        return

    asserts = read_names(args.asserts, args.assert_file)
    assumes = read_names(args.assumes, args.assume_file)
    for n in asserts + assumes:
        if n not in names:
            sys.exit(f'error: no property named {n} in {args.input}')
    both = set(asserts) & set(assumes)
    if both:
        sys.exit(f'error: both asserted and assumed: {sorted(both)}')

    out = []
    for kind, name, body in chunks:
        if kind == 'text':
            out.append(body)
        elif name in asserts:
            out.append(body)
        elif name in assumes:
            out.append(body.replace(': assert property (', ': assume property (', 1))
        else:
            # Drop the property and the blank line psgen puts after it
            out.append(None)
    text = []
    skip_blank = False
    for line in out:
        if line is None:
            skip_blank = True
            continue
        if skip_blank and line.strip() == '':
            skip_blank = False
            continue
        skip_blank = False
        text.append(line)

    with open(args.output, 'w') if args.output else sys.stdout as f:
        f.write('\n'.join(text))


if __name__ == '__main__':
    main()
