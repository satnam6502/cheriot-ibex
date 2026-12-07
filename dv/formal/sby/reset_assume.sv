// Copyright lowRISC contributors.
// Licensed under the Apache License, Version 2.0 (see LICENSE for details).
// SPDX-License-Identifier: Apache-2.0

/*
Reset protocol for tools without a JasperGold style `reset` command (sby, Aristotle).

verify.tcl tells JasperGold `clock clk_i` and `reset ~rst_ni`: reset is asserted to establish the
initial state and is then held inactive for the whole proof. This module states the same thing as
an assumption: rst_ni is low in the very first clock cycle and high in every cycle after it.

It is bound into the checker top level, so nothing in check/ or the RTL has to change.
*/

module formal_reset (
  input logic clk_i,
  input logic rst_ni
);
  logic in_reset = 1'b1;
  always_ff @(posedge clk_i) in_reset <= 1'b0;

  ResetProtocol: assume property (@(posedge clk_i) rst_ni == ~in_reset);
endmodule

bind top formal_reset formal_reset_i (.clk_i(clk_i), .rst_ni(rst_ni));
