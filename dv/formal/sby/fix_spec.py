#!/usr/bin/env python3
# Copyright lowRISC contributors.
# Licensed under the Apache License, Version 2.0 (see LICENSE for details).
# SPDX-License-Identifier: Apache-2.0

'''
Make the Sail generated specification (build/ibexspec.sv, as left by `make sv`) acceptable to
front-ends other than JasperGold. Run as `fix_spec.py <ibexspec.sv>`; the file is edited in place,
so point it at a copy.

Neither change touches logic that is reachable from the specification's always_comb block:

1. Delete the functions `initialize_registers` and `undefined_Privilege`.
   `initialize_registers` is never called (the register state comes from the module inputs because
   of -sv-inregs) and it is the only caller of `undefined_Privilege`, which declares a SystemVerilog
   queue and calls the undeclared `sail_internal_pick`. Verific refuses to elaborate either.
   (This is the same operation spec/cull_funcs.py performs for count_trailing_zeros.)

2. Move the declaration `t_exception sail_current_exception;` from compilation-unit scope into the
   `sail_ibexspec` module. The variable is only ever written (when a Sail exception is thrown), and
   the yosys Verific importer cannot resolve references to compilation-unit scope variables.
'''

import re
import sys

path = sys.argv[1]
with open(path) as f:
    c = f.read()

for func_name in ['initialize_registers', 'undefined_Privilege']:
    calls = len(re.findall(r'\b' + func_name + r'\(', c))
    m = re.search(r'^(\s*)function automatic .+ ' + func_name + r'\(.*\);', c, re.MULTILINE)
    assert m is not None, f'{func_name} not found'
    end = c.index('endfunction', m.start())
    c = c[0:m.start()] + c[end + 11:]
    # One of the matches was the definition itself, the rest must be inside functions already
    # removed (initialize_registers is removed first, taking its call of undefined_Privilege).
    remaining = len(re.findall(r'\b' + func_name + r'\(', c))
    assert remaining == 0, f'{func_name} is still called {remaining} time(s)'

decl = 't_exception sail_current_exception;\n'
anchor = '    bit sail_have_exception;\n'
assert c.count(decl) == 1 and c.count(anchor) == 1
c = c.replace(decl, '')
# Every remaining use must be a plain assignment to the variable, i.e. it is write-only
uses = [line for line in c.split('\n') if 'sail_current_exception' in line]
assert all(re.match(r'^\s*sail_current_exception = \w+;$', line) for line in uses), \
    'sail_current_exception is read'
c = c.replace(anchor, anchor + '    ' + decl)

with open(path, 'w') as f:
    f.write(c)
