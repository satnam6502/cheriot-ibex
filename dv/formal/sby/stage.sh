#!/usr/bin/env bash
# Copyright lowRISC contributors.
# Licensed under the Apache License, Version 2.0 (see LICENSE for details).
# SPDX-License-Identifier: Apache-2.0

# Assemble a self-contained copy of everything a formal tool needs to check a set of psgen
# properties against the Sail specification: the Ibex RTL (as resolved and patched by
# `make fusesoc`), the Sail generated specification (as built by `make sv`), the checker in check/
# and a psgen property file. The same tree is used for sby and uploaded to Aristotle.
#
# usage: stage.sh <output dir> <psgen .sv file>
#
# Layout of the output directory:
#   rtl/      Ibex RTL and the include files it needs
#   spec/     Sail generated specification, Sail SV library and the stubs/glue from spec/
#   check/    Copy of check/ (top.sv is the top level module `top`, with `default disable iff
#             (~rst_ni)` added) plus sby/reset_assume.sv
#   build/    psgen.sv, which check/top.sv includes as "../build/psgen.sv"
#   files.f   Source files in compilation order, relative to the output directory
#   incdirs.f Include directories, relative to the output directory
#   aristotle.f  files.f and incdirs.f as a simulator filelist (top module, define, -I, sources)

set -euo pipefail

FORMAL_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
OUT=$1
PSGEN_SV=$2
: "${LOWRISC_SAIL_SRC:?LOWRISC_SAIL_SRC must point at the lowRISC Sail compiler source}"

SCR_DIR=$FORMAL_DIR/build/fusesoc/default-vcs
SCR=$SCR_DIR/lowrisc_ibex_ibex_formal_0.1.scr
[ -f "$SCR" ] || { echo "run 'make fusesoc' first" >&2; exit 1; }
[ -f "$FORMAL_DIR/build/ibexspec.sv" ] || { echo "run 'make sv' first" >&2; exit 1; }

rm -rf "$OUT"
mkdir -p "$OUT/rtl" "$OUT/spec" "$OUT/build"
: > "$OUT/files.f"

# RTL: every source file of the fusesoc file list, and every header of its include directories
while read -r line; do
  case "$line" in
    +incdir+*) cp "$SCR_DIR/${line#+incdir+}"/*.svh "$OUT/rtl/" 2>/dev/null || true
               cp "$SCR_DIR/${line#+incdir+}"/prim_assert.sv "$OUT/rtl/" 2>/dev/null || true ;;
    "") ;;
    *) base=$(basename "$line")
       [ ! -e "$OUT/rtl/$base" ] || { echo "duplicate RTL file name $base" >&2; exit 1; }
       cp "$SCR_DIR/$line" "$OUT/rtl/$base"
       echo "rtl/$base" >> "$OUT/files.f" ;;
  esac
done < "$SCR"

# Specification
cp "$FORMAL_DIR/build/ibexspec.sv" "$FORMAL_DIR/build/sail_genlib_ibexspec.sv" \
   "$FORMAL_DIR/build/extracted.sv" "$LOWRISC_SAIL_SRC/lib/sv/sail.sv" \
   "$FORMAL_DIR/spec/stub.sv" "$FORMAL_DIR/spec/cheri.sv" "$FORMAL_DIR/spec/spec_api.sv" \
   "$FORMAL_DIR/sby/sail_extra_stubs.sv" "$OUT/spec/"
chmod u+w "$OUT"/spec/*
python3 "$FORMAL_DIR/sby/fix_spec.py" "$OUT/spec/ibexspec.sv"

# Checker and properties
cp -r "$FORMAL_DIR/check" "$OUT/check"
cp "$PSGEN_SV" "$OUT/build/psgen.sv"
cp "$FORMAL_DIR/sby/reset_assume.sv" "$OUT/check/reset_assume.sv"

# Reset, part 2 (part 1 is the protocol assumption in reset_assume.sv). verify.tcl's `reset ~rst_ni`
# makes JasperGold start checking in the first cycle after reset, and the proofs rely on that:
# memory_initial is $rose(rst_ni), and lemmas such as Ibex_Memory_Idle_Rev are false in the reset
# cycle itself. A tool without a reset command sees the reset cycle, so the properties of `top`
# (psgen's and the assumptions of check/) are disabled while rst_ni is low.
CLOCKING='default clocking @(posedge clk_i); endclocking'
[ "$(grep -cxF "$CLOCKING" "$OUT/check/top.sv")" = 1 ] || { echo "unexpected check/top.sv" >&2; exit 1; }
sed -i "s|^$CLOCKING\$|&\ndefault disable iff (~rst_ni); // added by sby/stage.sh|" "$OUT/check/top.sv"
grep -q '^default disable iff (~rst_ni);' "$OUT/check/top.sv"

# Same order as verify.tcl, with the extra stubs next to spec/stub.sv and the reset protocol
# (the equivalent of verify.tcl's `reset ~rst_ni`) last
cat >> "$OUT/files.f" <<EOF
spec/ibexspec.sv
spec/stub.sv
spec/sail_extra_stubs.sv
spec/extracted.sv
spec/cheri.sv
spec/spec_api.sv
check/peek/alt_lsu.sv
check/top.sv
check/reset_assume.sv
EOF
printf 'rtl\nspec\ncheck\n' > "$OUT/incdirs.f"

# The same information as a simulator style filelist, which is what `aristotle submit` reads
{
  echo "--top top"
  echo "-D SYNTHESIS"
  sed 's|^|-I |' "$OUT/incdirs.f"
  cat "$OUT/files.f"
} > "$OUT/aristotle.f"

echo "staged $(wc -l < "$OUT/files.f") source files in $OUT"
