# Case Study 1 - XLINK-1427: an agent adds a customer feature to existing IP RTL

A realistic Cadence-IP-team task: the released **XLINK interface controller** has an APB
register block (`rtl/xlink_csr.v`, v1.0). A customer asks for a **link idle-timeout interrupt**
(ticket `ticket/XLINK-1427.md`). A Claude agent modifies the existing RTL and drives it through
the team's sign-off checklist:

    lint clean  ->  regression 13/13  ->  synthesis 0 latches  ->  submit for human review

| Open-source tool used here | Cadence tool it stands in for |
|---|---|
| Verilator `--lint-only -Wall` + Yosys latch check | Jasper Superlint / HAL |
| Icarus Verilog (`iverilog` + `vvp`) | Xcelium simulator |
| Yosys `synth` | Genus synthesis |

## 1. Install (one time)
**Windows without admin rights:** download the portable YosysHQ **OSS CAD Suite**
(`oss-cad-suite-windows-x64-<date>.exe` from github.com/YosysHQ/oss-cad-suite-build/releases),
extract it to `%USERPROFILE%\eda`, install Python from python.org (per-user, no admin), then
double-click `start_demo_windows.bat`. Verilator is optional: if it does not run, lint falls back
to Icarus -Wall + Yosys latch check automatically.

| OS | Command |
|---|---|
| Windows (no admin) | OSS CAD Suite portable + `start_demo_windows.bat` (see above) |
| Ubuntu / WSL | `sudo apt install iverilog verilator yosys` |
| macOS | `brew install icarus-verilog verilator yosys` |
| Any OS (one bundle) | Download YosysHQ **OSS CAD Suite** (contains yosys, iverilog, verilator, gtkwave) and add its `bin` to PATH |

Tested with Icarus Verilog 12.0, Verilator 5.020, Yosys 0.33. Then:
```
pip install -r requirements.txt
export ANTHROPIC_API_KEY=sk-ant-...        (Windows cmd: set ANTHROPIC_API_KEY=sk-ant-...)
```

## 2. Run
```
python agent.py --check                          # only checks the tools work
python agent.py --offline                        # no key: recorded Claude replies, REAL lint/sim/synth (~7 s)
python agent.py                                  # live: agent starts from released v1.0 RTL
python agent.py --seed seeds/rushed_attempt.v    # live: agent debugs a colleague's buggy attempt (guaranteed fixes)
python agent.py --model <model-id>               # try another Claude model
```
Outputs in `work/`: `xlink_csr.v` (new RTL), `REVIEW.md` (summary + diff for the reviewer),
`waveform.png`, `wave.vcd`, `synth.log`, `run_log.json`.

## 3. Run the flow by hand (what an engineer types without the agent)
```
cd work
cp ../reference/xlink_csr_golden.v xlink_csr.v
verilator --lint-only -Wall ../lint/waivers.vlt xlink_csr.v                       # lint
iverilog -g2012 -Wall -Wno-timescale -o sim.vvp ../tb/tb_xlink_csr.v xlink_csr.v  # compile
vvp -n sim.vvp                                                                    # regression -> RESULT: PASS (13/13)
yosys -p "read_verilog xlink_csr.v; synth -top xlink_csr; stat"                   # synthesis
python ../wave_plot.py wave.vcd waveform.png 640 1010                             # waveform of test F06
```
Try the same with `../seeds/rushed_attempt.v` to see 1 latch, 6 failing tests and 17 latches in synthesis.

## Files
| File | Role |
|---|---|
| `ticket/XLINK-1427.md` | The Jira ticket: customer problem + definition of done |
| `docs/xlink_csr_spec.md` | Register specification v1.1 (APB rules, register map, timeout rules) |
| `rtl/xlink_csr.v` | Released v1.0 RTL (starting point) |
| `tb/tb_xlink_csr.v` | Verification team's regression: 4 legacy + 9 feature tests, cycle-accurate reference model |
| `lint/waivers.vlt` | Approved lint waivers |
| `agent.py` | The agent: 6 tools, sign-off gate, loop, offline replay, human approval prompt |
| `seeds/rushed_attempt.v` | Buggy first attempt (4 bugs) for the `--seed` demo |
| `reference/xlink_csr_golden.v` | Correct answer - presenter only |
| `offline/recorded_run.json` | Recorded Claude replies for `--offline` |
| `wave_plot.py` | VCD -> PNG waveform plotter |
| `start_demo_windows.bat` | Windows launcher: loads OSS CAD Suite, installs packages, checks tools, opens a ready window |

## 4. Build it yourself (the deck walks through it, in a VS Code Command Prompt terminal)
```
mkdir mywork
copy rtl\xlink_csr.v mywork\xlink_csr.v
cd mywork
   (open mywork\xlink_csr.v in VS Code, make EDIT 1-5 from guide\HOW_TO_EDIT.txt, save)
iverilog -g2012 -Wall -Wno-timescale -o lint.vvp xlink_csr.v                    (lint: no output = clean)
iverilog -g2012 -Wall -Wno-timescale -o sim.vvp ..\tb\tb_xlink_csr.v xlink_csr.v
vvp -n sim.vvp                           -> 10/13 (F09 F11 F13 fail) -> FIX 1 -> 12/13 -> FIX 2 -> 13/13
yosys -p "read_verilog xlink_csr.v; synth -top xlink_csr; stat" | findstr /i "cells DFF LATCH"
py ..\wave_plot.py wave.vcd waveform.png 640 1010
```
Checkpoints: `guide\after_edits_1_to_5.v` (2 bugs), `guide\after_fix_1.v` (1 bug), `guide\final.v` (correct).

## 5. Let the AI agent do it
```
set ANTHROPIC_API_KEY=<your-key>
py agent.py                               (task 1: implement the feature from v1.0)
py agent.py --seed seeds\two_bugs.v       (task 2: debug the draft with the same 2 bugs)
```
