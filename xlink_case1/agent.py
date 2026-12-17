"""
XLINK-1427 Feature Agent  -  Cadence Agentic AI session, Case Study 1
=====================================================================
A realistic IP-team task: add a customer-requested feature (link idle-timeout
interrupt) to an EXISTING APB register block, and get it through the team's
sign-off checklist:  lint clean -> regression green -> synthesis clean -> review.

The agent loop:    think -> call a tool -> read the tool's report -> fix -> repeat
Tools (open-source stand-ins for the Cadence tools used at work):
    run_lint        Verilator -Wall + latch check   (~ Jasper Superlint / HAL)
    run_regression  Icarus Verilog simulation        (~ Xcelium regression)
    run_synthesis   Yosys logic synthesis            (~ Genus)
    submit_for_review  writes the review package; REFUSED unless all checks are green

Run:
    python agent.py --offline                          # recorded Claude replies, REAL tools, no API key
    python agent.py                                    # live: agent starts from released v1.0 RTL
    python agent.py --seed seeds/rushed_attempt.v      # live: agent must debug a buggy first attempt
Options: --model <id>   --max-turns N   --no-prompt
"""
import argparse, difflib, json, os, re, shutil, subprocess, sys, time
from pathlib import Path
from types import SimpleNamespace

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
RTL_RELEASED = ROOT / "rtl" / "xlink_csr.v"          # v1.0, what customers have today
RTL = WORK / "xlink_csr.v"                            # the agent's working copy
TB = ROOT / "tb" / "tb_xlink_csr.v"
WAIVERS = ROOT / "lint" / "waivers.vlt"
READABLE = {
    "ticket/XLINK-1427.md": ROOT / "ticket" / "XLINK-1427.md",
    "docs/xlink_csr_spec.md": ROOT / "docs" / "xlink_csr_spec.md",
    "work/xlink_csr.v": RTL,
    "tb/tb_xlink_csr.v": TB,
    "lint/waivers.vlt": WAIVERS,
}

# ---------------- console colours ----------------
os.system("")
C = {"b": "\033[94m", "g": "\033[92m", "y": "\033[93m", "r": "\033[91m", "m": "\033[95m",
     "c": "\033[96m", "dim": "\033[2m", "bold": "\033[1m", "x": "\033[0m"}
def say(tag, msg, col="x"): print(f"{C[col]}{C['bold']}[{tag}]{C['x']} {C[col]}{msg}{C['x']}")
def banner(msg): print(f"\n{C['m']}{C['bold']}{'=' * 78}\n {msg}\n{'=' * 78}{C['x']}")
def sh(cmd):
    r = subprocess.run(cmd, cwd=WORK, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
    return r.returncode, (r.stdout + r.stderr).replace(str(WORK) + os.sep, "").replace(str(ROOT) + os.sep, "")

# Sign-off state: the gate for submit_for_review
SIGNOFF = {"lint": False, "regression": False, "synthesis": False}
STATS = {"rtl_edits": 0, "lint_runs": 0, "regressions": 0, "synth_runs": 0}

# ============================================================================
# 1. TOOLS
# ============================================================================
def t_read_file(path):
    p = READABLE.get(path.replace("\\", "/"))
    return p.read_text(encoding="utf-8") if p else f"ERROR: readable files are {list(READABLE)}"

def t_write_rtl(code):
    old = RTL.read_text(encoding="utf-8").splitlines() if RTL.exists() else []
    RTL.write_text(encoding="utf-8", data=code)
    STATS["rtl_edits"] += 1
    for k in SIGNOFF: SIGNOFF[k] = False           # any edit invalidates previous sign-off
    diff = list(difflib.unified_diff(old, code.splitlines(), "before", "after", lineterm="", n=0))
    changed = sum(1 for l in diff[2:] if l[:1] in "+-")
    say("DIFF", f"agent changed {changed} line(s) in work/xlink_csr.v", "c")
    shown = [l for l in diff[2:] if not l.startswith("@@")]
    for line in shown[:40]:
        print(f"    {C['g' if line.startswith('+') else 'r']}{line}{C['x']}")
    if len(shown) > 40: print(f"    {C['dim']}... ({len(shown) - 40} more diff lines){C['x']}")
    return f"Wrote {len(code.splitlines())} lines to work/xlink_csr.v. Previous sign-off results are now invalid."

def verilator_ok():
    """Verilator is optional (it is the hardest tool to get working natively on Windows)."""
    if os.environ.get("XLINK_NO_VERILATOR") or not shutil.which("verilator"):
        return False
    try:
        return sh(["verilator", "--version"])[0] == 0
    except OSError:
        return False
USE_VERILATOR = None   # decided at start-up

def latch_signals(ylog):
    """Signals Yosys says it inferred a latch for. Works for old ('Latch inferred ...') and new
    ('Warning: Latch inferred ...') log formats; ignores 'No latch inferred ...' (that is a good sign)."""
    found = {}
    for l in ylog.splitlines():
        m = re.match(r"^(?:Warning:\s*)?Latch inferred for signal `(.+?)'", l.strip())
        if m:
            sig = re.sub(r"\s*\[[^\]]*\]$", "", m.group(1)).split("\\")[-1] or m.group(1)
            found[sig] = found.get(sig, 0) + 1
    return found

def t_run_lint():
    STATS["lint_runs"] += 1
    if USE_VERILATOR:
        rc, out = sh(["verilator", "--lint-only", "-Wall", str(WAIVERS), "xlink_csr.v"])
        flow = "Verilator -Wall + latch check"
    else:   # fallback lint: Icarus -Wall elaboration + Yosys latch check
        rc, out = sh(["iverilog", "-g2012", "-Wall", "-Wno-timescale", "-o", "lint.vvp", "xlink_csr.v"])
        out = "\n".join("%Warning: " + l for l in out.splitlines() if l.strip())
        rc = rc or (1 if out else 0)
        flow = "Icarus -Wall + latch check"
    issues = [l for l in out.splitlines() if l.startswith("%")]
    _, ylog = sh(["yosys", "-p", "read_verilog xlink_csr.v; proc; check"])
    latches = latch_signals(ylog)
    issues += [f"%Warning-LATCH: inferred latch on signal '{sig}' ({n} bit-slice(s)) - signal not assigned in every branch"
               for sig, n in latches.items()]
    if rc == 0 and not latches:
        SIGNOFF["lint"] = True
        return f"LINT CLEAN: 0 warnings, 0 inferred latches ({flow})."
    detail = "\n".join(l for l in out.splitlines() if not l.strip().startswith("...")) if rc else ""
    return f"LINT FAILED: {len(issues)} issue(s)\n" + "\n".join(issues) + (f"\n--- details ---\n{detail[:2500]}" if detail else "")

def t_run_regression():
    STATS["regressions"] += 1
    rc, out = sh(["iverilog", "-g2012", "-Wall", "-Wno-timescale", "-o", "sim.vvp", str(TB), "xlink_csr.v"])
    if rc != 0:
        return "COMPILE FAILED:\n" + out[:3000]
    rc, out = sh(["vvp", "-n", "sim.vvp"])
    lines = [l for l in out.splitlines() if "VCD info" not in l and "$finish" not in l and l.strip()]
    res = "\n".join(lines)
    if "RESULT: PASS" in res: SIGNOFF["regression"] = True
    return res[:6000]

def parse_stat(log):
    """Read Yosys 'stat' output. Handles both layouts:
       old: 'Number of cells:  280' and '$_DFF_PN0_   16'   (name, then count)
       new: '256 cells'            and '16   $_DFF_PN0_'   (count, then name)"""
    cells = None
    for m in re.finditer(r"Number of cells:\s+(\d+)|^\s*(\d+)\s+cells\s*$", log, re.M):
        cells = int(m.group(1) or m.group(2))          # keep the LAST report (final netlist)
    marks = [m.end() for m in re.finditer(r"Number of cells:\s+\d+|^\s*\d+\s+cells\s*$", log, re.M)]
    block = log[marks[-1]:] if marks else ""
    types = {}
    for line in block.splitlines():
        m = re.match(r"^\s*(\d+)\s+(\$_\w+)\s*$", line) or None
        if m: types[m.group(2)] = int(m.group(1)); continue
        m = re.match(r"^\s*(\$_\w+)\s+(\d+)\s*$", line)
        if m: types[m.group(1)] = int(m.group(2))
    flops = sum(n for t, n in types.items() if re.match(r"\$_(?:S|A)?DFF", t))
    latch = sum(n for t, n in types.items() if t.startswith("$_DLATCH"))
    return cells, flops, latch

def t_run_synthesis():
    STATS["synth_runs"] += 1
    rc, log = sh(["yosys", "-p", "read_verilog xlink_csr.v; synth -top xlink_csr; check; stat"])
    (WORK / "synth.log").write_text(encoding="utf-8", data=log)
    if rc != 0:
        return "SYNTHESIS FAILED:\n" + "\n".join(l for l in log.splitlines() if "ERROR" in l)[:2000]
    cells, flops, latch = parse_stat(log)
    # ABC's "network is combinational" notice is harmless; ignore tool-internal ABC lines
    probs = [l.strip() for l in log.splitlines() if "Warning:" in l and not l.strip().startswith("ABC:")]
    ok = latch == 0 and not probs and cells is not None
    if ok: SIGNOFF["synthesis"] = True
    return (f"SYNTHESIS {'CLEAN' if ok else 'HAS ISSUES'}: cells={cells if cells is not None else '?'}, "
            f"flip-flops={flops}, latches={latch}" + ("\n" + "\n".join(probs[:10]) if probs else ""))

def t_submit_for_review(summary):
    missing = [k for k, v in SIGNOFF.items() if not v]
    if missing:
        return ("REJECTED by sign-off gate: these checks are not green on the CURRENT RTL: "
                f"{', '.join(missing)}. Run them (after your last edit) before submitting.")
    diff = "".join(difflib.unified_diff(RTL_RELEASED.read_text(encoding="utf-8").splitlines(True), RTL.read_text(encoding="utf-8").splitlines(True),
                                        "rtl/xlink_csr.v (v1.0)", "work/xlink_csr.v (v1.1)"))
    (WORK / "REVIEW.md").write_text(encoding="utf-8", data=
        f"# Code review request: XLINK-1427\n\n## Agent summary\n{summary}\n\n"
        f"## Sign-off checklist\n- [x] Lint clean\n- [x] Regression green (13/13)\n- [x] Synthesis clean (0 latches)\n"
        f"- [ ] Human reviewer approval\n\n## Diff vs released v1.0\n```diff\n{diff}```\n")
    return "SUBMITTED: review package written to work/REVIEW.md. Waiting for human reviewer."

TOOLS = {"read_file": t_read_file, "write_rtl": t_write_rtl, "run_lint": t_run_lint,
         "run_regression": t_run_regression, "run_synthesis": t_run_synthesis,
         "submit_for_review": t_submit_for_review}
TOOLS = {k: traceable(run_type="tool", name=k)(v) for k, v in TOOLS.items()}
NOARGS = {"type": "object", "properties": {}}
TOOL_SCHEMAS = [
    {"name": "read_file", "description": "Read the ticket, the spec, the current RTL, the regression testbench (read-only) or the lint waivers.",
     "input_schema": {"type": "object", "properties": {"path": {"type": "string", "enum": list(READABLE)}}, "required": ["path"]}},
    {"name": "write_rtl", "description": "Overwrite work/xlink_csr.v with the COMPLETE new Verilog source. Invalidates previous sign-off results.",
     "input_schema": {"type": "object", "properties": {"code": {"type": "string"}}, "required": ["code"]}},
    {"name": "run_lint", "description": "Run the team lint flow (Verilator -Wall with approved waivers + inferred-latch check).", "input_schema": NOARGS},
    {"name": "run_regression", "description": "Compile and run the full regression (legacy L-tests + new F-tests). Returns per-test PASS/FAIL with failure details.", "input_schema": NOARGS},
    {"name": "run_synthesis", "description": "Synthesize with Yosys. Reports cells, flip-flops and latches.", "input_schema": NOARGS},
    {"name": "submit_for_review", "description": "Submit the change for human code review. Only accepted when lint, regression and synthesis are all green on the current RTL.",
     "input_schema": {"type": "object", "properties": {"summary": {"type": "string", "description": "Change summary for the reviewer: what changed, which bugs were found and fixed, results."}}, "required": ["summary"]}},
]

SYSTEM_PROMPT = """You are an RTL design agent on the Interface Controller IP team.
Your job: implement Jira ticket XLINK-1427 in work/xlink_csr.v (an existing, released APB register block)
and get it through the team's definition of done: lint clean, regression green, synthesis clean, then submit for review.

How to work:
- Start by reading the ticket and the spec. Read the current RTL before editing it. You may read the testbench.
- Modify the existing RTL; keep v1.0 behaviour and ports unchanged (backward compatibility).
- Loop: write_rtl -> run_lint -> run_regression -> run_synthesis. When something fails, find the ROOT CAUSE
  in the spec, group failures that share a cause, and fix only what the evidence points to.
- You may NOT modify the testbench, the spec or the lint waivers.
- Before EVERY tool call, write 1-3 short sentences of reasoning (an audience of engineers is watching).
- Always send the COMPLETE file to write_rtl.
- When all three checks are green on the current RTL, call submit_for_review with a short summary, then stop."""

# ============================================================================
# 2. AGENT LOOP
# ============================================================================
@traceable(run_type="chain", name="xlink_case1_feature_agent")
def run_agent(client, model, user_msg, max_turns):
    messages, log = [{"role": "user", "content": user_msg}], []
    for turn in range(1, max_turns + 1):
        banner(f"TURN {turn}")
        resp = client.messages.create(model=model, max_tokens=8000, system=SYSTEM_PROMPT,
                                      tools=TOOL_SCHEMAS, messages=messages)
        blocks, results = [], []
        for b in resp.content:
            if b.type == "text" and b.text.strip():
                say("THINK", b.text.strip(), "y"); blocks.append({"type": "text", "text": b.text})
            elif b.type == "tool_use":
                args = b.input or {}
                shown = {k: (v if k not in ("code", "summary") else f"<{len(v.splitlines())} lines>") for k, v in args.items()}
                say("ACT", f"{b.name}({json.dumps(shown) if shown else ''})", "b")
                out = TOOLS[b.name](**args)
                bad = any(w in out for w in ("FAIL", "ERROR", "REJECTED", "HAS ISSUES"))
                lines = out.splitlines()
                say("OBSERVE", "\n          ".join(lines[:34]) + (f"\n          ... ({len(lines) - 34} more lines)" if len(lines) > 34 else ""), "r" if bad else "g")
                blocks.append({"type": "tool_use", "id": b.id, "name": b.name, "input": args})
                results.append({"type": "tool_result", "tool_use_id": b.id, "content": out})
                log.append({"turn": turn, "tool": b.name, "result": out[:3000]})
        messages.append({"role": "assistant", "content": blocks})
        if not results:
            return log
        messages.append({"role": "user", "content": results})
    return log

# ============================================================================
# 3. OFFLINE REPLAY (recorded Claude replies; the EDA tools still run for real)
# ============================================================================
class ReplayClient:
    def __init__(self, path):
        self.script, self.i, self.messages = json.loads(Path(path).read_text(encoding="utf-8")), 0, self
    def create(self, **_):
        step = self.script[min(self.i, len(self.script) - 1)]; self.i += 1
        time.sleep(0.5)
        return SimpleNamespace(content=[
            SimpleNamespace(type="text", text=b["text"]) if b["type"] == "text" else
            SimpleNamespace(type="tool_use", id=f"toolu_{self.i}_{n}", name=b["name"], input=b.get("input", {}))
            for n, b in enumerate(step)])

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=os.environ.get("AGENT_MODEL", "claude-haiku-5-5"))
    ap.add_argument("--seed", help="start from this RTL instead of the released v1.0")
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--max-turns", type=int, default=25)
    ap.add_argument("--no-prompt", action="store_true", help="skip the human approval prompt at the end")
    ap.add_argument("--check", action="store_true", help="only check that the EDA tools work, then exit")
    a = ap.parse_args()

    global USE_VERILATOR
    WORK.mkdir(exist_ok=True)
    missing = [t for t in ("iverilog", "vvp", "yosys") if not shutil.which(t)]
    if missing:
        sys.exit(f"Not found on PATH: {', '.join(missing)}. On Windows, run oss-cad-suite\\environment.bat "
                 "in this window first (see README).")
    USE_VERILATOR = verilator_ok()
    if not USE_VERILATOR:
        say("NOTE", "Verilator not available - lint uses Icarus -Wall + Yosys latch check instead.", "y")
    if a.check:
        shutil.copy(ROOT / "reference" / "xlink_csr_golden.v", RTL)
        print("  python   :", sys.version.split()[0], sys.executable)
        print("  lint     :", t_run_lint())
        print("  regress  :", t_run_regression().splitlines()[-2])
        print("  synthesis:", t_run_synthesis())
        try:
            import anthropic, matplotlib  # noqa: F401
            print("  packages : anthropic + matplotlib OK")
        except ImportError as e:
            print("  packages : MISSING ->", e, "(run: python -m pip install -r requirements.txt)")
        RTL.unlink(missing_ok=True)
        return
    for f in ("xlink_csr.v", "lint.vvp", "sim.vvp", "wave.vcd", "waveform.png", "REVIEW.md", "synth.log", "run_log.json"):
        (WORK / f).unlink(missing_ok=True)
    shutil.copy(ROOT / a.seed if a.seed else RTL_RELEASED, RTL)

    user_msg = ("You have been assigned Jira ticket XLINK-1427. The working copy work/xlink_csr.v currently holds "
                + ("a rushed first attempt by a colleague (it may contain bugs)." if a.seed else "the released v1.0 RTL.")
                + " Implement the ticket and get it through sign-off.")
    if a.offline:
        client = ReplayClient(ROOT / "offline" / "recorded_run.json")
        banner("OFFLINE REPLAY - recorded Claude replies, REAL Verilator / Icarus / Yosys runs")
    else:
        import anthropic
        client = wrap_anthropic(anthropic.Anthropic())
        banner(f"XLINK-1427 FEATURE AGENT   model={a.model}   start={'seed: ' + a.seed if a.seed else 'released v1.0'}")

    t0 = time.time()
    log = run_agent(client, a.model, user_msg, a.max_turns)
    submitted = (WORK / "REVIEW.md").exists()

    banner("SIGN-OFF SUMMARY")
    for k, v in SIGNOFF.items():
        say("OK " if v else "NO ", f"{k}", "g" if v else "r")
    print(f"  RTL edits: {STATS['rtl_edits']}  lint runs: {STATS['lint_runs']}  regressions: {STATS['regressions']}"
          f"  synthesis runs: {STATS['synth_runs']}  wall time: {time.time() - t0:.0f}s")
    (WORK / "run_log.json").write_text(encoding="utf-8", data=json.dumps({"stats": STATS, "signoff": SIGNOFF, "log": log}, indent=2))
    if (WORK / "wave.vcd").exists():
        from wave_plot import plot
        say("WAVE", f"saved {plot(str(WORK / 'wave.vcd'), str(WORK / 'waveform.png'), 640, 1010)}", "c")
    if submitted:
        say("REVIEW", "work/REVIEW.md is ready for the human reviewer (human-in-the-loop).", "c")
        if not a.no_prompt and sys.stdin.isatty():
            ans = input(f"{C['bold']}Reviewer: approve this change? [y/N] {C['x']}").strip().lower()
            approved = ans == "y"
            with open(WORK / "REVIEW.md", "a", encoding="utf-8") as f:
                f.write(f"\n## Reviewer decision\n{'APPROVED' if approved else 'CHANGES REQUESTED'} at {time.ctime()}\n")
            say("HUMAN", "approved - ready to merge" if approved else "changes requested", "g" if approved else "y")
    else:
        say("RESULT", "not submitted - human attention needed", "r")

if __name__ == "__main__":
    main()
