# Case Study 2 - VER-1430: verify the camera FIFO (two AI agents)

The XLINK chip (Case Study 1) also has a 4-byte FIFO that buffers rear-camera video bytes on their way to memory.
The design team has handed it over. The first tests pass. Are we done?

| Folder / file | Role |
|---|---|
| `ticket/VER-1430.md` | The task and its definition of done |
| `docs/fifo_spec.md` | FIFO specification + the 18 coverage scenarios |
| `rtl/fifo4.v` | The design under test (as handed over) |
| `tb/tb_fifo4.v` | Testbench: reference model + coverage; includes `tests.vh` |
| `tests/first_tests.vh` | The first 3 tests (they pass) |
| `guide/` | Edit guide and checkpoints for the hands-on part |
| `agents.py` | Test Writer + Coverage Analyst agents |
| `wave_plot.py` | Waveform picture from wave.vcd |

## Build it yourself (VS Code, Command Prompt terminal)
```
mkdir mywork
copy rtl\fifo4.v mywork\fifo4.v
copy tests\first_tests.vh mywork\tests.vh
cd mywork
iverilog -g2012 -Wall -I. -o sim.vvp ..\tb\tb_fifo4.v fifo4.v
vvp -n sim.vvp          -> 3/3 pass, coverage 10 of 18
   (then follow guide\HOW_TO_EDIT.txt: targeted tests 1, fix 1, fix 2, targeted tests 2 -> 10/10, 18 of 18)
py ..\wave_plot.py wave.vcd waveform.png 225 330
```

## AI agents
```
py agents.py --check
set ANTHROPIC_API_KEY=<your-key>
py agents.py                                         (agents verify rtl\fifo4.v and write work\BUG_REPORT.md)
py agents.py --rerun --design guide\final_fifo4.v    (the agents' tests on the fixed design, no AI)
```
