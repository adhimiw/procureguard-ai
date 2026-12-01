---
tags: [code, tools, simulation]
module: src/tools/margin_simulator.py
---
# margin_simulator

Deterministic BOM gross-margin shock calculator and live commodity index synchronizer (`yfinance` with offline fallback).

## Formula
- `Post-Shock Gross Margin (%) = [Selling Price - (Material Qty * New Material Rate + Other Mfg Cost)] / Selling Price * 100`
- Cross-references `Meeting_Notes_<vendor_id>.docx` to surface informal surcharge or freight bottleneck warnings during simulations.

## Connected Modules
- Depends on: [[config]], [[data_factory]], [[parsers]]
- Used by: [[registry]], [[app]], [[run_benchmark]]
- Back to [[Home]]
