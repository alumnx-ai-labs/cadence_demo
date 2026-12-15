# Case Study 3 - Nightly regression triage (motor-drive PWM)

The same car's electric motor is driven by a PWM block with dead-time (rtl/pwm_hb.v).
Last night's regression failed: 1 of 11 tests passed. Triage means explaining every failure before anyone fixes anything.

| Folder / file | Role |
|---|---|
| `regression/nightly/` | Last night's logs (one per test) and summary.txt |
| `tickets/` | Archive of past tickets (the team's memory) |
| `changes/commits_since_last_good.md` | What changed since the last passing night |
| `docs/pwm_spec.md` | Specification |
| `rtl/pwm_hb.v`, `tb/tb_pwm_hb.v` | Design and testbench as of last night |
| `regress.py` | Run all 11 tests locally, one log per test |
| `triage_agent.py` | The triage agent |
| `guide/` | Triage sheet, edit guide, fixed files |

## Triage it yourself (VS Code, Command Prompt terminal)
```
type regression\nightly\summary.txt
findstr /m /c:"terminated by scheduler" regression\nightly\*.log
findstr /i /c:"ws-117" tickets\*.md
findstr /m /c:"dead-time" regression\nightly\*.log
findstr /i /c:"dead-time" tickets\*.md
iverilog -g2012 -o work\sim.vvp tb\tb_pwm_hb.v rtl\pwm_hb.v
cd work & vvp -n sim.vvp +TEST=R08 & cd ..
py regress.py --design mywork\pwm_hb.v --tb mywork\tb_pwm_hb.v --out regression\mine     (after the fixes)
```

## Triage agent
```
py triage_agent.py --check
set ANTHROPIC_API_KEY=<your-key>
py triage_agent.py
```
