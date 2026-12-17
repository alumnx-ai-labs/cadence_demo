"""
Regression Triage Agent  -  Case Study 3
========================================
Last night's regression of the motor-drive PWM block (rtl/pwm_hb.v) has failures.
The agent reads the logs, sorts every failure into a category (design bug / testbench bug /
infrastructure), checks the archive of past tickets (its memory), reruns tests to confirm,
and drafts tickets. An engineer approves each draft before it is filed.

Run:
    py triage_agent.py --check         only check that the tools work
    py triage_agent.py                 live triage of regression/nightly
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
NIGHT = ROOT / "regression" / "nightly"
TICKETS = ROOT / "tickets"
WORK = ROOT / "work"
DRAFTS = WORK / "drafts"
READABLE = {"docs/pwm_spec.md": ROOT / "docs" / "pwm_spec.md",
            "changes/commits_since_last_good.md": ROOT / "changes" / "commits_since_last_good.md",
            "rtl/pwm_hb.v": ROOT / "rtl" / "pwm_hb.v", "tb/tb_pwm_hb.v": ROOT / "tb" / "tb_pwm_hb.v"}

os.system("")
C = {"b": "\033[94m", "g": "\033[92m", "y": "\033[93m", "r": "\033[91m", "m": "\033[95m",
     "c": "\033[96m", "bold": "\033[1m", "x": "\033[0m"}
def say(tag, msg, col="x"): print(f"{C[col]}{C['bold']}[{tag}]{C['x']} {C[col]}{msg}{C['x']}")
def banner(msg): print(f"\n{C['m']}{C['bold']}{'=' * 78}\n {msg}\n{'=' * 78}{C['x']}")
STATE = {"drafts": [], "reruns": 0, "memory_lookups": 0, "triage": None}

# ============================================================================
# 1. TOOLS
# ============================================================================
def t_list_failures():
    return (NIGHT / "summary.txt").read_text(encoding="utf-8")

def t_read_log(test):
    p = NIGHT / f"{test.upper()[:3]}.log"
    return p.read_text(encoding="utf-8") if p.exists() else f"ERROR: no log for {test}. Logs: {sorted(f.stem for f in NIGHT.glob('R*.log'))}"

def t_search_logs(text):
    hits = [f.stem for f in sorted(NIGHT.glob("R*.log")) if text.lower() in f.read_text(encoding="utf-8").lower()]
    return f"{len(hits)} logs contain '{text}': {', '.join(hits) if hits else '-'}"

def t_search_past_tickets(text):
    STATE["memory_lookups"] += 1
    hits = []
    for f in sorted(TICKETS.glob("*.md")):
        body = f.read_text(encoding="utf-8")
        if text.lower() in body.lower():
            hits.append(f"{f.stem}: {body.splitlines()[0].lstrip('# ').strip()}")
    return "\n".join(hits) if hits else f"No past ticket mentions '{text}'."

def t_read_past_ticket(ticket_id):
    p = TICKETS / f"{ticket_id.upper()}.md"
    return p.read_text(encoding="utf-8") if p.exists() else f"ERROR: unknown ticket. Known: {sorted(f.stem for f in TICKETS.glob('*.md'))}"

def t_read_file(path):
    p = READABLE.get(path.replace("\\", "/"))
    return p.read_text(encoding="utf-8") if p else f"ERROR: readable files are {list(READABLE)}"

def t_rerun_test(test):
    STATE["reruns"] += 1
    t = test.upper()[:3]
    WORK.mkdir(exist_ok=True)
    r = subprocess.run(["iverilog", "-g2012", "-o", "rerun.vvp", str(ROOT / "tb" / "tb_pwm_hb.v"), str(ROOT / "rtl" / "pwm_hb.v")],
                       cwd=WORK, capture_output=True, text=True)
    if r.returncode: return "COMPILE ERROR:\n" + r.stdout + r.stderr
    s = subprocess.run(["vvp", "-n", "rerun.vvp", f"+TEST={t}"], cwd=WORK, capture_output=True, text=True).stdout
    s = "\n".join(l for l in s.splitlines() if not l.startswith("VCD") and "$finish" not in l)
    return f"Rerun of {t} on this machine (not the grid), same commit:\n{s}"

def t_draft_ticket(category, title, body, tests):
    if category not in ("design", "testbench", "infrastructure"):
        return "REJECTED: category must be design, testbench or infrastructure."
    DRAFTS.mkdir(parents=True, exist_ok=True)
    n = len(STATE["drafts"]) + 1
    p = DRAFTS / f"draft_{n}_{category}.md"
    p.write_text(f"# DRAFT  [{category}]  {title}\nTests: {', '.join(tests)}\nStatus: DRAFT - waiting for engineer approval\n\n{body}\n", encoding="utf-8")
    STATE["drafts"].append({"file": str(p.relative_to(ROOT)), "category": category, "title": title, "tests": tests})
    return f"OK: draft saved as {p.relative_to(ROOT)}. It is NOT filed until an engineer approves it."

def t_finish(triage_table):
    failing = [l.split()[0] for l in t_list_failures().splitlines() if re.match(r"R\d\d_", l) and " PASS " not in l]
    missing = [t for t in failing if t.split("_")[0] not in triage_table]
    if missing:
        return f"REJECTED: the triage table must cover every failing test. Missing: {', '.join(missing)}"
    STATE["triage"] = triage_table
    WORK.mkdir(exist_ok=True)
    (WORK / "TRIAGE.md").write_text("# Triage of nightly 2026-12-02\n\n" + triage_table + "\n", encoding="utf-8")
    return "ACCEPTED: work/TRIAGE.md written. Stop now."

TOOLS = {"list_failures": t_list_failures, "read_log": t_read_log, "search_logs": t_search_logs,
         "search_past_tickets": t_search_past_tickets, "read_past_ticket": t_read_past_ticket, "read_file": t_read_file,
         "rerun_test": t_rerun_test, "draft_ticket": t_draft_ticket, "finish": t_finish}
TOOLS = {k: traceable(run_type="tool", name=k)(v) for k, v in TOOLS.items()}
S = lambda **p: {"type": "object", "properties": p, "required": list(p)}
TOOL_SCHEMAS = [
    {"name": "list_failures", "description": "Read the nightly summary: every test, its status and first message.", "input_schema": S()},
    {"name": "read_log", "description": "Read one nightly log, e.g. R03.", "input_schema": S(test={"type": "string"})},
    {"name": "search_logs", "description": "List the nightly logs that contain a piece of text.", "input_schema": S(text={"type": "string"})},
    {"name": "search_past_tickets", "description": "MEMORY: search the archive of past tickets for a piece of text.", "input_schema": S(text={"type": "string"})},
    {"name": "read_past_ticket", "description": "MEMORY: read one past ticket, e.g. PWM-118.", "input_schema": S(ticket_id={"type": "string"})},
    {"name": "read_file", "description": "Read the spec, the recent commits, the design or the testbench (read-only).", "input_schema": S(path={"type": "string", "enum": list(READABLE)})},
    {"name": "rerun_test", "description": "Rerun one test on this machine with the same design and testbench.", "input_schema": S(test={"type": "string"})},
    {"name": "draft_ticket", "description": "Draft a ticket. It is only filed after an engineer approves it.",
     "input_schema": S(category={"type": "string", "enum": ["design", "testbench", "infrastructure"]}, title={"type": "string"},
                       body={"type": "string", "description": "Symptom, evidence (log lines), root cause, suggested fix, related past tickets."},
                       tests={"type": "array", "items": {"type": "string"}})},
    {"name": "finish", "description": "Submit the triage table (markdown) covering EVERY failing test: category, evidence, past ticket, action.",
     "input_schema": S(triage_table={"type": "string"})},
]
SYSTEM = """You are a regression triage engineer for the motor-drive PWM block (rtl/pwm_hb.v) of an electric car.
Last night's regression has failures. Your job is to explain every one of them, not to fix them.

How to work:
- Start with list_failures. Do NOT debug the first failure first: sort them.
- Step 1, did the test run at all? A test with no result is an infrastructure problem until proven otherwise.
- Step 2, group failures by their error message (search_logs helps).
- Step 3, MEMORY: before you draft anything, search_past_tickets for each group. If a known ticket covers it, link it
  instead of opening a duplicate. If an old bug has come back, say so.
- Step 4, design or testbench? Compare the failing check with docs/pwm_spec.md and the recent commits.
  If the test expects something the spec does not say, the TESTBENCH is wrong.
- Use rerun_test to confirm (for example, to show an infrastructure failure passes on another machine).
- You may NOT edit any file. You may only draft tickets: one per root cause, never one per failing test.
- Before EVERY tool call, write 1-2 short sentences of reasoning (engineers are watching).
- End with finish(triage_table): one row per failing test with category, evidence, past ticket and action."""

# ============================================================================
# 2. AGENT LOOP
# ============================================================================
@traceable(run_type="chain", name="xlink_case3_triage_agent")
def run_agent(client, model, max_turns):
    messages, log = [{"role": "user", "content": "Triage last night's regression (regression/nightly)."}], []
    for turn in range(1, max_turns + 1):
        banner(f"TURN {turn}")
        resp = client.messages.create(model=model, max_tokens=8000, system=SYSTEM, tools=TOOL_SCHEMAS, messages=messages)
        blocks, results = [], []
        for b in resp.content:
            if b.type == "text" and b.text.strip():
                say("THINK", b.text.strip(), "y"); blocks.append({"type": "text", "text": b.text})
            elif b.type == "tool_use":
                args = b.input or {}
                shown = {k: (v if k not in ("body", "triage_table") else f"<{len(v.splitlines())} lines>") for k, v in args.items()}
                tag = "MEMORY" if b.name in ("search_past_tickets", "read_past_ticket") else "ACT"
                say(tag, f"{b.name}({json.dumps(shown) if shown else ''})", "c" if tag == "MEMORY" else "b")
                out = TOOLS[b.name](**args)
                lines = out.splitlines()
                say("OBSERVE", "\n          ".join(lines[:24]) + (f"\n          ... ({len(lines) - 24} more lines)" if len(lines) > 24 else ""),
                    "r" if any(w in out for w in ("FAIL", "ERROR", "REJECTED", "NO RESULT")) else "g")
                blocks.append({"type": "tool_use", "id": b.id, "name": b.name, "input": args})
                results.append({"type": "tool_result", "tool_use_id": b.id, "content": out})
                log.append({"turn": turn, "tool": b.name, "result": out[:3000]})
        messages.append({"role": "assistant", "content": blocks})
        if not results or STATE["triage"]:
            return log
        messages.append({"role": "user", "content": results})
    return log

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=os.environ.get("AGENT_MODEL", "claude-haiku-5-5"))
    ap.add_argument("--max-turns", type=int, default=30)
    ap.add_argument("--no-prompt", action="store_true")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    missing = [t for t in ("iverilog", "vvp") if not shutil.which(t)]
    if missing: sys.exit(f"Not found on PATH: {', '.join(missing)}. Run the set PATH line from the setup first.")
    if a.check:
        s = t_list_failures().splitlines()[-1]
        print("  python   :", sys.version.split()[0])
        print("  nightly  :", s)
        print("  rerun R01:", [l for l in t_rerun_test("R01").splitlines() if l.startswith("RESULT")][0])
        try:
            import anthropic  # noqa: F401
            print("  packages : anthropic OK")
        except ImportError as e:
            print("  packages : MISSING ->", e)
        return
    shutil.rmtree(WORK / "drafts", ignore_errors=True); (WORK / "TRIAGE.md").unlink(missing_ok=True)
    import anthropic
    client = wrap_anthropic(anthropic.Anthropic())
    banner(f"TRIAGE AGENT   model={a.model}   regression/nightly")
    t0 = time.time()
    log = run_agent(client, a.model, a.max_turns)
    banner("SUMMARY")
    print(f"  drafts: {len(STATE['drafts'])}  memory lookups: {STATE['memory_lookups']}  reruns: {STATE['reruns']}  wall time: {time.time() - t0:.0f}s")
    (WORK / "run_log.json").write_text(json.dumps({"drafts": STATE["drafts"], "log": log}, indent=2), encoding="utf-8")
    if STATE["triage"]: say("TRIAGE", "work/TRIAGE.md is ready.", "c")
    else: say("RESULT", "no triage table submitted - human attention needed", "r")
    filed = WORK / "filed"; filed.mkdir(parents=True, exist_ok=True)
    for d in STATE["drafts"]:
        say("REVIEW", f"{d['category']}: {d['title']}  ({d['file']})", "c")
        if a.no_prompt or not sys.stdin.isatty(): continue
        ans = input(f"{C['bold']}Engineer: file this ticket? [y/N] {C['x']}").strip().lower()
        if ans == "y":
            src = ROOT / d["file"]; dst = filed / src.name.replace("draft_", "ticket_")
            dst.write_text(src.read_text(encoding="utf-8").replace("Status: DRAFT - waiting for engineer approval", f"Status: FILED by engineer at {time.ctime()}"), encoding="utf-8")
            say("HUMAN", f"filed as {dst.relative_to(ROOT)}", "g")
        else:
            say("HUMAN", "not filed", "y")

if __name__ == "__main__":
    main()
