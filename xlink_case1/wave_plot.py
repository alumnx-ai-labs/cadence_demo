"""
wave_plot.py - turn a VCD waveform file into a PNG "logic analyzer" picture.
(A tiny stand-in for GTKWave / Surfer so the demo needs no extra GUI tool.)

Usage:  python wave_plot.py work/wave.vcd work/waveform.png [start_ns] [end_ns]
Shows the signals listed in ORDER (edit it to add more).
"""
import sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ORDER = ["pclk", "psel", "penable", "pwrite", "paddr", "pwdata", "link_en", "link_up", "rx_activity",
         "idle_cnt", "tmo_evt", "int_sts_q", "irq"]
HEX = {"paddr", "pwdata"}


def parse_vcd(path):
    id2name, width, changes, t = {}, {}, {}, 0
    scope_depth = 0
    with open(path, encoding="utf-8", errors="replace") as f:
        tokens = f.read().split()
    # convert VCD time units to ns
    units = {"s": 1e9, "ms": 1e6, "us": 1e3, "ns": 1, "ps": 1e-3, "fs": 1e-6}
    k = tokens.index("$timescale")
    ts = "".join(tokens[k + 1:tokens.index("$end", k)])
    num = "".join(c for c in ts if c.isdigit()); unit = ts[len(num):]
    to_ns = int(num) * units[unit]
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok == "$scope":
            scope_depth += 1; i += 4; continue
        if tok == "$upscope":
            scope_depth -= 1; i += 2; continue
        if tok == "$var":
            # $var wire 8 ! count [7:0] $end
            w, ident, name = int(tokens[i + 2]), tokens[i + 3], tokens[i + 4]
            if ident not in id2name and name not in changes:
                id2name[ident] = name; width[name] = w; changes[name] = []
            j = i
            while tokens[j] != "$end": j += 1
            i = j + 1; continue
        if tok.startswith("#"):
            t = int(tok[1:]) * to_ns; i += 1; continue
        if tok.startswith("b"):
            val, ident = tok[1:], tokens[i + 1]
            if ident in id2name:
                v = int(val, 2) if set(val) <= {"0", "1"} else None
                changes[id2name[ident]].append((t, v))
            i += 2; continue
        if tok[0] in "01xzXZ" and len(tok) > 1 and tok[1:] in id2name:
            v = int(tok[0]) if tok[0] in "01" else None
            changes[id2name[tok[1:]]].append((t, v))
            i += 1; continue
        i += 1
    return changes, width


def plot(vcd, png, start_ns=640, end_ns=1010):
    changes, width = parse_vcd(vcd)
    names = [n for n in ORDER if n in changes]
    fig, ax = plt.subplots(figsize=(16, 0.75 * len(names) + 1))
    t0, t1 = start_ns, end_ns
    for row, name in enumerate(reversed(names)):
        y = row * 1.5
        pts = changes[name]
        # build segments clipped to [t0, t1]
        segs, cur = [], None
        for (t, v) in pts:
            if t <= t0: cur = v; continue
            segs.append((t, v))
        timeline = [(t0, cur)] + [s for s in segs if s[0] < t1]
        timeline.append((t1, timeline[-1][1]))
        if width[name] == 1:
            xs, ys = [], []
            for k in range(len(timeline) - 1):
                (ta, va), (tb, _) = timeline[k], timeline[k + 1]
                lvl = y + (0.8 if va == 1 else 0)
                xs += [ta, tb]; ys += [lvl, lvl]
            color = "#d62728" if name in ("irq", "tmo_evt") else "#1f77b4"
            ax.plot(xs, ys, color=color, lw=1.6, drawstyle="steps-post")
        else:
            for k in range(len(timeline) - 1):
                (ta, va), (tb, _) = timeline[k], timeline[k + 1]
                if tb <= ta: continue
                d = min((t1 - t0) / 300, (tb - ta) / 4)
                ax.fill([ta, ta + d, tb - d, tb, tb - d, ta + d],
                        [y + .4, y + .8, y + .8, y + .4, y, y], color="#e8f1fb", ec="#2c7fb8", lw=1)
                if (tb - ta) > (t1 - t0) / 70:
                    ax.text((ta + tb) / 2, y + .4, "x" if va is None else (hex(va) if name in HEX else str(va)),
                            ha="center", va="center", fontsize=8)
        ax.text(t0 - (t1 - t0) * 0.01, y + .4, name, ha="right", va="center", fontsize=11, fontweight="bold")
    ax.set_xlim(t0, t1); ax.set_ylim(-0.5, len(names) * 1.5)
    ax.set_yticks([]); ax.set_xlabel("time (ns)")
    for s in ["top", "right", "left"]: ax.spines[s].set_visible(False)
    ax.grid(axis="x", ls=":", alpha=.4)
    ax.set_title("xlink_csr v1.1 - test F06: TIMEOUT=20, irq rises on the 20th idle cycle", fontsize=13)
    plt.subplots_adjust(left=0.08, right=0.98, top=0.93, bottom=0.08); plt.savefig(png, dpi=130); plt.close()
    return png


if __name__ == "__main__":
    a = sys.argv
    plot(a[1], a[2], *(int(x) for x in a[3:5]))
    print("waveform saved to", a[2])
