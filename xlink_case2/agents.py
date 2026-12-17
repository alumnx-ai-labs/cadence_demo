"""
Camera FIFO Verification Agents  -  Case Study 2
================================================
Two Claude agents verify the camera FIFO (rtl/fifo4.v) against docs/fifo_spec.md:

  TEST WRITER       writes the tests (work/tests.vh), runs the simulator, reads the results,
                    and writes the bug report.
  COVERAGE ANALYST  reads the coverage report, lists the scenarios no test has reached yet,
                    and tells the Test Writer exactly what stimulus would reach them.

Goal: every test passes or every failure is explained in a bug report, AND 18 of 18 coverage
scenarios are hit. The agents may NOT edit the design, the testbench or the spec.

Run:
    py agents.py --check                          only check that the tools work
    py agents.py                                  live: agents verify rtl/fifo4.v
    py agents.py --rerun --design guide\\final_fifo4.v
                                                  rerun the agents' tests (work/tests.vh) on another
                                                  design, no AI needed (e.g. after the designer's fix)
Options: --model <id>   --max-turns N   --no-prompt
"""
import argparse, json, os, re, shutil, subprocess, sys, time
from pathlib import Path

def _load_dotenv():
    """Load KEY=VALUE lines from the repo-root .env without overriding real env vars or empty values."""
    p = Path(__file__).resolve().parent.parent / ".env"
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            k, sep, v = line.strip().partition("=")
            if sep and not k.startswith("#") and v.strip():
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
_load_dotenv()

# Optional LangSmith tracing: set LANGSMITH_TRACING=true and LANGSMITH_API_KEY to turn it on.
# Without the package or the env vars, these are no-ops.
try:
    from langsmith import traceable
    from langsmith.wrappers import wrap_anthropic
except ImportError:
    def traceable(*_a, **_k): return lambda f: f
    def wrap_anthropic(c): return c

ROOT = Path(__file__).resolve().parent
WORK = ROOT / "work"
TB = ROOT / "tb" / "tb_fifo4.v"
SPEC = ROOT / "docs" / "fifo_spec.md"
TICKET = ROOT / "ticket" / "VER-1430.md"
READABLE = {"ticket/VER-1430.md": TICKET, "docs/fifo_spec.md": SPEC, "tb/tb_fifo4.v": TB,
            "work/tests.vh": WORK / "tests.vh"}

os.system("")
C = {"b": "\033[94m", "g": "\033[92m", "y": "\033[93m", "r": "\033[91m", "m": "\033[95m",
     "c": "\033[96m", "bold": "\033[1m", "x": "\033[0m"}
def say(tag, msg, col="x"): print(f"{C[col]}{C['bold']}[{tag}]{C['x']} {C[col]}{msg}{C['x']}")
def banner(msg, col="m"): print(f"\n{C[col]}{C['bold']}{'=' * 78}\n {msg}\n{'=' * 78}{C['x']}")
def sh(cmd):
    r = subprocess.run(cmd, cwd=WORK, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
    return r.returncode, (r.stdout + r.stderr).replace(str(WORK) + os.sep, "").replace(str(ROOT) + os.sep, "")

STATE = {"last_log": "", "coverage": (0, 18), "runs": 0, "test_edits": 0, "analyst_calls": 0}

def coverage_of(log):
    m = re.search(r"COVERAGE after .*?: (\d+) of (\d+)", log)
    return (int(m.group(1)), int(m.group(2))) if m else (0, 18)

# ============================================================================
# 1. TOOLS
# ============================================================================
def t_read_file(path):
    p = READABLE.get(path.replace("\\", "/"))
    if not p: return f"ERROR: readable files are {list(READABLE)}"
    return p.read_text(encoding="utf-8") if p.exists() else "(file is empty - no tests written yet)"

def t_write_tests(code):
    for bad in ("module", "endmodule", "$finish", "initial"):
        if re.search(r"\b" + re.escape(bad) + r"\b", code):
            return f"REJECTED: tests.vh is pasted inside the testbench's initial block; it must not contain '{bad}'."
    (WORK / "tests.vh").write_text(code, encoding="utf-8")
    STATE["test_edits"] += 1
    return f"OK: wrote work/tests.vh ({len(code.splitlines())} lines). Now call run_tests."

def t_run_tests():
    STATE["runs"] += 1
    rc, out = sh(["iverilog", "-g2012", "-Wall", "-I.", "-o", "sim.vvp", str(TB), "fifo4.v"])
    if rc != 0 or "error" in out.lower():
        return "COMPILE ERROR (fix tests.vh):\n" + out[:3000]
    rc, out = sh(["vvp", "-n", "sim.vvp"])
    out = "\n".join(l for l in out.splitlines() if not l.startswith("VCD info") and "$finish" not in l)
    STATE["last_log"] = out
    STATE["coverage"] = coverage_of(out)
    return out[:6000]

ANALYST_PROMPT = """You are the COVERAGE ANALYST on a verification team. You do not write tests.
You receive the latest simulation log of the camera FIFO. Your job:
1. Read the COVERAGE section: list each scenario that has NOT been hit.
2. For each one, say the exact stimulus that would hit it, in terms of the testbench tasks
   (do_reset, cyc(wr, rd, data), idle). Example: "write when full: do_reset, 4 x cyc(1,0,..), then cyc(1,0,8'h99)".
3. If tests FAIL, note which scenario each failing test exercises (that is where a bug may hide).
4. Be short: a numbered list, at most 12 lines. If coverage is 18 of 18, say so in one line.
You may call read_file for docs/fifo_spec.md or tb/tb_fifo4.v if you need them."""

def t_ask_coverage_analyst(note=""):
    STATE["analyst_calls"] += 1
    if not STATE["last_log"]:
        return "The Coverage Analyst needs a simulation log first: call run_tests."
    banner("COVERAGE ANALYST  (second agent)", "c")
    msgs = [{"role": "user", "content": f"Note from the Test Writer: {note}\n\nLatest simulation log:\n{STATE['last_log']}"}]
    tools = [s for s in TOOL_SCHEMAS if s["name"] == "read_file"]
    for _ in range(4):
        resp = CLIENT.messages.create(model=MODEL, max_tokens=2000, system=ANALYST_PROMPT, tools=tools, messages=msgs)
        blocks, results, text = [], [], []
        for b in resp.content:
            if b.type == "text" and b.text.strip():
                text.append(b.text.strip()); blocks.append({"type": "text", "text": b.text})
            elif b.type == "tool_use":
                say("ANALYST ACT", f"{b.name}({json.dumps(b.input)})", "c")
                out = t_read_file(**(b.input or {}))
                blocks.append({"type": "tool_use", "id": b.id, "name": b.name, "input": b.input})
                results.append({"type": "tool_result", "tool_use_id": b.id, "content": out})
        msgs.append({"role": "assistant", "content": blocks})
        if not results:
            reply = "\n".join(text)
            say("ANALYST", reply, "c")
            banner("back to the TEST WRITER", "m")
            return "Coverage Analyst says:\n" + reply
        msgs.append({"role": "user", "content": results})
    return "Coverage Analyst did not finish."

def t_submit_bug_report(report):
    n, total = STATE["coverage"]
    if STATE["runs"] == 0 or n < total:
        return (f"REJECTED: coverage is {n} of {total}. The report is accepted only after a run that hits "
                f"all {total} scenarios. Ask the Coverage Analyst what is missing.")
    (WORK / "BUG_REPORT.md").write_text(report + "\n\n## Last simulation log\n```\n" + STATE["last_log"] + "\n```\n", encoding="utf-8")
    return "ACCEPTED: work/BUG_REPORT.md written for the human reviewer. Stop now."

TOOLS = {"read_file": t_read_file, "write_tests": t_write_tests, "run_tests": t_run_tests,
         "ask_coverage_analyst": t_ask_coverage_analyst, "submit_bug_report": t_submit_bug_report}
TOOLS = {k: traceable(run_type="tool", name=k)(v) for k, v in TOOLS.items()}
TOOL_SCHEMAS = [
    {"name": "read_file", "description": "Read one project file.",
     "input_schema": {"type": "object", "properties": {"path": {"type": "string", "enum": list(READABLE)}}, "required": ["path"]}},
    {"name": "write_tests", "description": "Write the COMPLETE work/tests.vh (Verilog statements pasted inside the testbench's initial block).",
     "input_schema": {"type": "object", "properties": {"code": {"type": "string"}}, "required": ["code"]}},
    {"name": "run_tests", "description": "Compile and run the testbench with work/tests.vh on the design. Returns PASS/FAIL per test, mismatches and the coverage report.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "ask_coverage_analyst", "description": "Hand the latest log to the Coverage Analyst agent. It returns the unhit scenarios and the stimulus to reach them.",
     "input_schema": {"type": "object", "properties": {"note": {"type": "string"}}}},
    {"name": "submit_bug_report", "description": "Submit the bug report for human review. Only accepted when the last run hit 18 of 18 coverage scenarios.",
     "input_schema": {"type": "object", "properties": {"report": {"type": "string", "description": "Markdown: for each failing test, the spec rule broken, the evidence from the log, and the likely cause. Or state that no bugs were found."}}, "required": ["report"]}},
]

WRITER_PROMPT = """You are the TEST WRITER on a verification team. Ticket VER-1430: verify the camera FIFO
(work/fifo4.v, which you may NOT read or edit: you test it as a black box) against docs/fifo_spec.md.

How to work:
- Read the ticket, the spec and tb/tb_fifo4.v (it explains the tasks cyc, idle, do_reset, done and the coverage scenarios).
- Write tests into work/tests.vh with write_tests. Start each test with do_reset and end it with done("NAME").
  An integer i is declared for loops. Do not declare new variables.
- run_tests, then call ask_coverage_analyst to learn which scenarios are still unhit, add targeted tests, run again.
  Repeat until coverage is 18 of 18.
- You may NOT edit the design, the testbench or the spec. If a test fails, do not change the test to make it pass:
  check it against the spec. If the test is right, the design has a bug.
- Before EVERY tool call, write 1-2 short sentences of reasoning (engineers are watching).
- Finish with submit_bug_report: for each bug, the spec rule broken, the failing test, the log evidence and the
  likely cause in the design. Then stop."""

# ============================================================================
# 2. AGENT LOOP
# ============================================================================
@traceable(run_type="chain", name="xlink_case2_test_writer_agent")
def run_writer(user_msg, max_turns):
    messages, log = [{"role": "user", "content": user_msg}], []
    for turn in range(1, max_turns + 1):
        banner(f"TEST WRITER  turn {turn}")
        resp = CLIENT.messages.create(model=MODEL, max_tokens=8000, system=WRITER_PROMPT, tools=TOOL_SCHEMAS, messages=messages)
        blocks, results = [], []
        for b in resp.content:
            if b.type == "text" and b.text.strip():
                say("THINK", b.text.strip(), "y"); blocks.append({"type": "text", "text": b.text})
            elif b.type == "tool_use":
                args = b.input or {}
                shown = {k: (v if k not in ("code", "report") else f"<{len(v.splitlines())} lines>") for k, v in args.items()}
                say("ACT", f"{b.name}({json.dumps(shown) if shown else ''})", "b")
                out = TOOLS[b.name](**args)
                bad = any(w in out for w in ("FAIL", "ERROR", "REJECTED"))
                lines = out.splitlines()
                say("OBSERVE", "\n          ".join(lines[:30]) + (f"\n          ... ({len(lines) - 30} more lines)" if len(lines) > 30 else ""), "r" if bad else "g")
                blocks.append({"type": "tool_use", "id": b.id, "name": b.name, "input": args})
                results.append({"type": "tool_result", "tool_use_id": b.id, "content": out})
                log.append({"turn": turn, "tool": b.name, "result": out[:3000]})
        messages.append({"role": "assistant", "content": blocks})
        if not results or (WORK / "BUG_REPORT.md").exists():
            return log
        messages.append({"role": "user", "content": results})
    return log

def prepare(design):
    WORK.mkdir(exist_ok=True)
    shutil.copy(ROOT / design, WORK / "fifo4.v")

def main():
    global CLIENT, MODEL
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=os.environ.get("AGENT_MODEL", "claude-haiku-5-5"))
    ap.add_argument("--design", default="rtl/fifo4.v", help="design to verify")
    ap.add_argument("--max-turns", type=int, default=30)
    ap.add_argument("--no-prompt", action="store_true")
    ap.add_argument("--check", action="store_true", help="only check that the tools work")
    ap.add_argument("--rerun", action="store_true", help="rerun work/tests.vh on --design, no AI")
    a = ap.parse_args(); MODEL = a.model
    missing = [t for t in ("iverilog", "vvp") if not shutil.which(t)]
    if missing:
        sys.exit(f"Not found on PATH: {', '.join(missing)}. Run the set PATH line from the setup first.")
    if a.check:
        prepare(a.design); shutil.copy(ROOT / "tests" / "first_tests.vh", WORK / "tests.vh")
        out = t_run_tests()
        print("  python   :", sys.version.split()[0])
        print("  simulate :", [l for l in out.splitlines() if l.startswith("RESULT")][-1] if "RESULT" in out else out[:400])
        print("  coverage :", "%d of %d scenarios" % STATE["coverage"])
        try:
            import anthropic, matplotlib  # noqa: F401
            print("  packages : anthropic + matplotlib OK")
        except ImportError as e:
            print("  packages : MISSING ->", e, "(run: py -m pip install --user -r requirements.txt)")
        for f in ("tests.vh", "fifo4.v", "sim.vvp", "wave.vcd"): (WORK / f).unlink(missing_ok=True)
        return
    if a.rerun:
        if not (WORK / "tests.vh").exists(): sys.exit("work/tests.vh not found: run the agents first.")
        prepare(a.design); banner(f"RERUN of the agents' tests on {a.design}")
        print(t_run_tests()); return
    for f in ("tests.vh", "BUG_REPORT.md", "run_log.json", "sim.vvp", "wave.vcd"): (WORK / f).unlink(missing_ok=True)
    prepare(a.design)
    import anthropic
    CLIENT = wrap_anthropic(anthropic.Anthropic())
    banner(f"VER-1430 VERIFICATION AGENTS   model={MODEL}   design={a.design}")
    t0 = time.time()
    log = run_writer("You have been assigned ticket VER-1430. Verify the camera FIFO. work/tests.vh is empty.", a.max_turns)
    banner("SUMMARY")
    n, total = STATE["coverage"]
    res = [l for l in STATE["last_log"].splitlines() if l.startswith("RESULT")]
    say("COVERAGE", f"{n} of {total} scenarios", "g" if n == total else "r")
    say("TESTS", res[-1] if res else "no run", "g" if res and "PASS" in res[-1] else "y")
    print(f"  test edits: {STATE['test_edits']}  simulation runs: {STATE['runs']}  analyst calls: {STATE['analyst_calls']}  wall time: {time.time() - t0:.0f}s")
    (WORK / "run_log.json").write_text(json.dumps({"state": {k: v for k, v in STATE.items() if k != 'last_log'}, "log": log}, indent=2), encoding="utf-8")
    if (WORK / "BUG_REPORT.md").exists():
        say("REVIEW", "work/BUG_REPORT.md is ready for the human reviewer.", "c")
        if not a.no_prompt and sys.stdin.isatty():
            ans = input(f"{C['bold']}Reviewer: send this bug report to the design team? [y/N] {C['x']}").strip().lower()
            with open(WORK / "BUG_REPORT.md", "a", encoding="utf-8") as f:
                f.write(f"\n## Reviewer decision\n{'APPROVED - sent to design team' if ans == 'y' else 'NOT APPROVED'} at {time.ctime()}\n")
            say("HUMAN", "approved" if ans == "y" else "not approved", "g" if ans == "y" else "y")
    else:
        say("RESULT", "no bug report submitted - human attention needed", "r")

CLIENT = MODEL = None
if __name__ == "__main__":
    main()
