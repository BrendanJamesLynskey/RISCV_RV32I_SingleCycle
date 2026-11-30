#!/bin/bash
# Run the repo testbench (32 tests) and the directed audit tests (28 checks) with Icarus Verilog.
set -e
cd "$(dirname "$0")"
OUT=$(mktemp -d)
iverilog -g2012 -I ../rtl -o "$OUT/sim" \
  ../rtl/alu.v ../rtl/regfile.v ../rtl/decoder.v \
  ../rtl/imem.v ../rtl/dmem.v ../rtl/gpio.v \
  ../rtl/uart.v ../rtl/timer.v ../rtl/csr.v \
  ../rtl/brv32_core.v ../rtl/brv32_mcu.v \
  tb_brv32_mcu.v
cp ../firmware/firmware.hex .
vvp "$OUT/sim" | tee "$OUT/main.log"
rm -f firmware.hex
grep -q "ALL TESTS PASSED" "$OUT/main.log"
(cd audit && python3 run_audit.py)
