#!/bin/sh
# Regenerate schematic, BOM and board, then run ERC and DRC. Usage: gen/build.sh [output-dir-for-reports]
set -e
cd "$(dirname "$0")/.."
KICAD=/Applications/KiCad/KiCad.app/Contents
OUT=${1:-/tmp/s21-carrier}
mkdir -p "$OUT"
python3 gen/gen_sch.py
# The BOM comes from the schematic's fields (src() in gen_sch.py): never edit bom.csv by hand.
"$KICAD/MacOS/kicad-cli" sch export bom -o output/bom.csv \
  --fields 'Reference,${QUANTITY},Value,Manufacturer,MPN,Mouser,Note,${DNP},${EXCLUDE_FROM_BOARD},Description,Footprint' \
  --labels 'Refs,Qty,Value,Manufacturer,MPN,Mouser,Note,DNP,Not on board,Description,Footprint' \
  --group-by 'MPN,${DNP}' --ref-delimiter ' ' --ref-range-delimiter '' s21-carrier.kicad_sch >/dev/null 2>&1
"$KICAD/MacOS/kicad-cli" sch export netlist -o "$OUT/board.net" s21-carrier.kicad_sch >/dev/null 2>&1
"$KICAD/Frameworks/Python.framework/Versions/Current/bin/python3" gen/gen_pcb.py "$OUT/board.net" 2>/dev/null | head -1
"$KICAD/MacOS/kicad-cli" sch erc --severity-all -o "$OUT/erc.rpt" s21-carrier.kicad_sch 2>/dev/null | grep Found
"$KICAD/MacOS/kicad-cli" pcb drc --severity-all --schematic-parity -o "$OUT/drc.rpt" s21-carrier.kicad_pcb 2>/dev/null | grep Found
