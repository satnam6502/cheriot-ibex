#!/usr/bin/env bash
# Copyright lowRISC contributors.
# Licensed under the Apache License, Version 2.0 (see LICENSE for details).
# SPDX-License-Identifier: Apache-2.0

# Print the yosys commands that read a tree staged by stage.sh through the Verific front-end.
# All files go into a single `verific -sv` call so that they form one compilation unit (the Sail
# generated types and functions live in compilation-unit scope). `-sv` defines SYNTHESIS, which is
# what verify.tcl passes to JasperGold and turns the RTL's own prim_assert macros into no-ops.
#
# usage: yosys_read.sh <staged dir>

set -euo pipefail
DIR=$(cd "$1" && pwd)
echo "verific -vlog-incdir $(sed "s|^|$DIR/|" "$DIR/incdirs.f" | tr '\n' ' ')"
echo "verific -sv $(sed "s|^|$DIR/|" "$DIR/files.f" | tr '\n' ' ')"
# Flatten in Verific: the checker is full of hierarchical references into the core
echo "verific -import -flatten top"
