# Compressed HINTs: the RTL and the formal specification disagree

This directory reproduces, with SymbiYosys instead of JasperGold, a mismatch between the RTL and
the Sail specification that `dv/formal` checks it against. It also holds a proposed change to
that specification.

- The RTL decodes every compressed HINT as a NOP since
  [#105](https://github.com/microsoft/cheriot-ibex/pull/105).
- The specification that `flake.lock` pins (lowRISC's `cheriot-sail`, branch `formal`) still
  decompresses a HINT to its base instruction and executes it.

The properties are the ones `make psgen` generates from `thm/`; nothing is written by hand.

## Background

This came out of formally verifying CHERIoT-Ibex with
[Aristotle](https://aristotle.harmonic.fun) against the properties that `dv/formal` generates
from the Sail model. The first target was the R-type `add`: the `Base` case of
`thm/riscv.proof` restricted to `` `IS_ADD ``, which gives the properties `ADD_Fast`,
`ADD_NoErr`, `ADD_Addr`, `ADD_Data`, `ADD_CSR` and `ADD_PC` (the `Base_R_*` properties for one
encoding).

- Aristotle proved `ADD_Data` (the core and the Sail model write the same value), with no bound
  on the number of cycles. The job is public:
  <https://aristotle.harmonic.fun/projects/b19fdee5-d34d-46e9-a890-de24586f7732>. It read the
  tree that `stage.sh` builds, after front-end edits that it proposed and asked about first.
  Four helper lemmas of the flow were hypotheses: `ADD_Fast`, `Ibex_AluInstrMatch`,
  `Ibex_DecompressionMatchWbexc` and `Ibex_DTI_SingleWbSource`. sby proved those separately.
- `ADD_PC` and `ADD_CSR` are false on `main`. sby found the counterexamples as a bounded check;
  they were not submitted to Aristotle. The cause is the HINT mismatch, which is not specific to
  `add`, so this directory reproduces it on the unmodified `Base` properties.

Until the specification follows the RTL, a run over these properties cannot come out clean, with
any tool. The HINT check below was run with sby only.

## What is checked

A bounded model check from reset, 10 clock cycles deep, with no helper lemma assumed, of 15
properties of the `Base` step of `thm/riscv.proof`:
`Base_{I,R,Shift}_{Fast,NoErr,Addr,CSR,PC}`. These cover the instructions that the compressed
decoder expands a HINT to (`addi`, `add`, `slli`, `srli`, `srai`). The `Data` properties are left
out because they take much longer and a HINT writes no data.

## Results

Tabby CAD Suite (Yosys 0.70 with the Verific front-end, SBY 0.70, Yices 2.7.0) on Ubuntu 22.04.

| Configuration | Result | Time |
|---|---|---|
| `main` (`7263188d`) | **FAIL**: `Base_I_CSR`, `Base_I_PC`, `Base_R_CSR`, `Base_R_PC`, `Base_Shift_Addr`, `Base_Shift_CSR`, `Base_Shift_PC` | 9 min |
| `main` with `rtl/ibex_compressed_decoder.sv` from `64a626ca`, the commit before #105 | pass | 9 min |
| `main` with `sail-riscv-compressed-hints.patch` applied to the specification | pass | 9 min |

A pass means that no counterexample exists within 10 cycles. It is not a proof.

The counterexamples. In each one the HINT is the first instruction after reset, at PC `0x80`:

| Instruction | RTL | Pinned specification | Properties |
|---|---|---|---|
| `c.add x0, x16` (`0x9042`) | retires as `add x0, x0, x0`, next PC `0x82` | illegal instruction: `mcause` 2, next PC `mtvec` | `Base_R_PC`, `Base_R_CSR` |
| `c.addi x18, 0` (`0x0901`) | retires as `addi x0, x0, 0`, next PC `0x82` | illegal instruction | `Base_I_PC`, `Base_I_CSR` |
| `c.slli x22, 0` (`0x0b02`) | retires as `slli x0, x0, 0`, next PC `0x82` | illegal instruction | `Base_Shift_PC`, `Base_Shift_CSR` |
| `c.slli x9, 0` (`0x0482`) | retires as `slli x0, x0, 0`, writes no register | writes `x9` | `Base_Shift_Addr` |

There are two causes, both in `sail-riscv/model/` of the pinned specification:

1. Every register field is decoded through `encdec_r`, which does not match when bit 4 is set
   under RV32E (`riscv_insts_begin.sail`). A HINT that names `x16`-`x31` is therefore an illegal
   instruction. The RTL does not look at the register of a HINT.
2. `C_SLLI`, `C_SRLI` and `C_SRAI` with a zero shift amount decompress to a shift by zero
   (`riscv_insts_cext.sail`), which writes the register and so clears its tag. The RTL writes
   nothing.

### A wider check

`top_jobs.json` is a second job with 19 properties: `Top_{Addr,CSR,PC}`, which state the
agreement for every instruction, and the properties of the encodings next to the HINTs
(`Illegal_{Fast,Addr,CSR,PC}`, `Special_EBreak_{Fast,Addr,CSR,PC}`,
`CheriJump_CJalR_{Addr,CSR,PC}` and `Base_Lui_{Fast,NoErr,Addr,CSR,PC}`). It is 8 cycles deep,
because the solver did not finish the ninth cycle within an hour.

| Configuration | Result |
|---|---|
| `main` (`7263188d`) | **FAIL**: `Top_Addr`, `Top_CSR`, `Top_PC`, on `c.srai x10, 0` (`0x8501`) and `c.addi x16, 0` (`0x0801`) as the first instruction |
| `main` with the patched specification | pass |

Run it like the first job, with `sby/top_jobs.json` in `J` and `top_bmc` in place of `base_bmc`
in the paths. `CheriJump_CJalR_FastErr` and `CheriJump_CJalR_FastNormal` are left out: they chain
two `|->`, which the Verific import of yosys does not support.

## Proposed change to the specification

`sail-riscv-compressed-hints.patch` is a patch for `lowRISC/sail-riscv`, branch `ibex`, at
`5fca3f99` (the revision that `lowrisc/cheriot-sail` `ac58b3f8` uses). It gives the HINT
encodings their own clauses in `riscv_insts_cext.sail`, with the register field matched as plain
bits and `decompress` returning `None()`, as `C_NOP` already does:

| HINT | Change |
|---|---|
| `c.addi rd, 0`, `rd != x0` | new clause `C_ADDI_HINT` |
| `c.slli rd, 0` | new clause `C_SLLI_HINT` |
| `c.mv x0, rs2`, `rs2 != x0` | new clause `C_MV_HINT` |
| `c.add x0, rs2`, `rs2 != x0` | new clause `C_ADD_HINT` |
| `c.srli rd', 0` and `c.srai rd', 0` | `decompress` returns `None()` for a zero shift amount |

This is what the upstream model (`CHERIoT-Platform/cheriot-sail`) does through
`riscv_insts_hints.sail`, which `dv/formal/Sources.mk` does not include.

## Running it

Prerequisites: the tools of the `dv/formal` flow (the lowRISC fork of the Sail compiler, psgen,
the pinned `lowrisc/cheriot-sail` checkout with its submodule, fusesoc) and Tabby CAD Suite
(`yosys` with Verific, `sby`, `yices`). JasperGold is not needed.

```sh
export LOWRISC_SAIL_SRC=<lowrisc/sail checkout, branch lowrisc>
export LOWRISC_CHERIOT_SAIL_SRC=<lowrisc/cheriot-sail checkout, branch formal, with submodules>
cd dv/formal
make sv psgen fusesoc
J="sby/hints_jobs.json --psgen build/psgen.sv"

# 1. main: fails
sby/run_jobs.py $J --build build/hints/main

# 2. main with the compressed decoder from before #105: passes
sby/run_jobs.py $J --build build/hints/pre105 --no-run
git show 64a626ca:rtl/ibex_compressed_decoder.sv \
    > build/hints/pre105/base_bmc/src/rtl/ibex_compressed_decoder.sv
sby/run_jobs.py $J --build build/hints/pre105 --no-stage

# 3. main with the patched specification: passes
git -C $LOWRISC_CHERIOT_SAIL_SRC/sail-riscv apply $PWD/sby/sail-riscv-compressed-hints.patch
make sv
sby/run_jobs.py $J --build build/hints/patched
```

Each run writes `<build>/base_bmc/result.json` with the status and the failed properties, and
the traces of a failing run are in `<build>/base_bmc/base_bmc/engine_0/trace<n>.vcd`. To print
one:

```sh
sby/vcd_dump.py build/hints/main/base_bmc/base_bmc/engine_0/trace0.vcd \
    instr_rdata_i wbexc_decompressed_instr finishing_executed spec_real_write dut_real_write \
    addr_match pc_match csrs_match wbexc_dut_cmp_post_pc wbexc_spec_cmp_post_pc \
    wbexc_spec_cmp_post_mcause
```

The columns are simulation times, 10 per clock cycle. The HINT is the low half of
`instr_rdata_i` and retires at time 50. Values are in hex.

With JasperGold the same counterexamples should appear when the seven properties above are
proved in the existing flow (`make jg`); this was not run.

Each staged tree (`<build>/base_bmc/src`) also has `aristotle.f`, the file list that
`aristotle submit` reads (top module, define, include directories, sources), so the same tree
can be given to Aristotle:

```sh
aristotle submit --prompt-file <prompt> --project-dir <copy of <build>/base_bmc/src>
```

The copy must live outside `build/`, because `aristotle submit` leaves out files that git
ignores.

## Files

| File | Purpose |
|---|---|
| `hints_jobs.json` | the sby job: which properties, bounded check, depth, engine |
| `top_jobs.json` | the wider sby job, see "A wider check" |
| `run_jobs.py` | selects the job's properties, stages the sources, writes the `.sby` file, runs sby |
| `select_props.py` | keeps the chosen psgen properties and drops the rest; property text is not edited |
| `stage.sh` | copies the RTL (`make fusesoc`), the specification (`make sv`), `check/` and the property file into one tree, with a file list for yosys and one for Aristotle |
| `yosys_read.sh` | the `verific` commands that read that tree |
| `fix_spec.py`, `sail_extra_stubs.sv` | what Verific needs to elaborate the Sail output: two dead functions removed, one write-only variable moved into the module, a stub for `sail_print_string` |
| `reset_assume.sv` | `rst_ni` is low in the first cycle and high afterwards, the equivalent of `reset ~rst_ni` in `verify.tcl` |
| `vcd_dump.py` | prints signals of a trace as a table |
| `sail-riscv-compressed-hints.patch` | the proposed change to the specification |

## Differences from the JasperGold flow

All of them are made by `stage.sh` on a copy of the sources:

- `verify.tcl` says `reset ~rst_ni`. Here `reset_assume.sv` constrains `rst_ni`, and
  `default disable iff (~rst_ni)` is added to `check/top.sv`, so that the properties are not
  evaluated in the reset cycle.
- The sources are read as one compilation unit with `SYNTHESIS` defined, as in `verify.tcl`.
- `fix_spec.py` and `sail_extra_stubs.sv`, see above.
