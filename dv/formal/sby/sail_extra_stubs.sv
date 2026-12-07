// Copyright lowRISC contributors.
// Licensed under the Apache License, Version 2.0 (see LICENSE for details).
// SPDX-License-Identifier: Apache-2.0

/*
Extra stub needed by front-ends other than JasperGold (Verific/TabbyCAD sby, Aristotle).

The Sail -> SystemVerilog translation (build/ibexspec.sv) calls a native function that neither the
Sail SV library nor spec/stub.sv declares. JasperGold never elaborates the call (it is dead code),
but Verific's static elaboration rejects calls to undeclared functions.

sail_print_string is only called under `if (sail_get_config_print_instr())`, which spec/stub.sv
ties to 0, and with -sv-nostrings a print is a no-op on units anyway.
*/

function automatic sail_unit sail_print_string(sail_unit prefix, sail_unit msg);
    return SAIL_UNIT;
endfunction
