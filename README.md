# Cadence Demo - XLINK case studies

Three hands-on case studies where a Claude agent works on realistic chip-verification tasks, using open-source EDA tools.

| Folder | Case | Run the check |
|---|---|---|
| [xlink_case1](xlink_case1) | XLINK-1427: add a customer feature to existing IP RTL | `python agent.py --check` |
| [xlink_case2](xlink_case2) | VER-1430: FIFO verification and coverage | `python agents.py --check` |
| [xlink_case3](xlink_case3) | PWM regression failure triage | `python triage_agent.py --check` |

Each case folder has its own README with the details.

## Setup (Windows, Command Prompt)

### 1. Install OSS CAD Suite (Icarus Verilog, Yosys)

1. Download `oss-cad-suite-windows-x64-20261214.tgz` (562 MB) from
   https://github.com/YosysHQ/oss-cad-suite-build/releases/tag/2026-12-14
   (all releases: https://github.com/YosysHQ/oss-cad-suite-build/releases).
   If github.com is blocked on the target network, download it elsewhere and carry it on a USB drive.
2. Optional, verify the download:
   ```
   cd /d %USERPROFILE%\Downloads
   certutil -hashfile oss-cad-suite-windows-x64-20261214.tgz SHA256
   ```
   Expected: `e74a05aefd41193e52de77e0ffa2c5ddb99a3460b6f92727e6a836943a0b3dfb`
3. Extract:
   ```
   mkdir %USERPROFILE%\eda
   tar -xzf oss-cad-suite-windows-x64-20261214.tgz -C %USERPROFILE%\eda
   ```
4. Activate and check:
   ```
   %USERPROFILE%\eda\oss-cad-suite\environment.bat
   iverilog -V
   yosys -V
   ```

Note: `cd` does not switch drives in Command Prompt; use `cd /d`.

### 2. Create the Python virtual environment

Requires Python 3.10 or newer (tested with 3.14).

```
cd /d "<path to this repo>"
py -m venv .venv
.venv\Scripts\activate.bat
python -m pip install anthropic matplotlib langsmith
```

A venv cannot be copied between machines; recreate it on each one.

### 3. API keys and LangSmith tracing (.env)

```
copy .env.example .env
```

Edit `.env` and fill in `ANTHROPIC_API_KEY`. The three agents read this file automatically; real environment variables take priority. `.env` is git-ignored.

LangSmith tracing is optional. To trace a run (model calls, tool calls and the agent loop show up in the LangSmith project `cadence-demo`), set in `.env`:

```
LANGSMITH_TRACING=true
LANGSMITH_API_KEY=lsv2_...
```

With tracing off or no key, the agents behave exactly as before. `.env.example` ships with tracing set to `false`, so remember to switch it to `true` in your own `.env`.

After a run, open the `cadence-demo` project at https://smith.langchain.com. Each run appears as one trace named `xlink_case1_feature_agent`, `xlink_case2_test_writer_agent` or `xlink_case3_triage_agent`, with the model calls and tool calls nested under it.

Running a case for real calls the Anthropic API and uses credits, for example:

```
cd xlink_case3
python triage_agent.py --no-prompt
```

If a run crashes with `UnicodeEncodeError ... charmap` (a terminal that is not using UTF-8, for example when output is piped), run `set PYTHONIOENCODING=utf-8` first and retry.

### 4. Every new terminal

Order matters: activate OSS CAD first, then the venv, so the venv's `python` comes first on PATH.

```
%USERPROFILE%\eda\oss-cad-suite\environment.bat
cd /d "<path to this repo>"
.venv\Scripts\activate.bat
```

Then use `python` (not `py`).

### 5. Verify each case

```
cd xlink_case1
python agent.py --check

cd ..\xlink_case2
python agents.py --check

cd ..\xlink_case3
python triage_agent.py --check
```

Expected results:

- Case 1: lint clean, regression 13/13, synthesis clean, packages OK. A "Verilator not available" note is normal; lint falls back to Icarus and Yosys.
- Case 2: simulate 3/3 pass, coverage 10 of 18 scenarios (the starting point), packages OK.
- Case 3: nightly 1 passed / 8 failed / 2 no result (the sample data to triage), rerun R01 passes, packages OK.
