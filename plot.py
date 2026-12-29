"""Chart the time each stage takes, from results/*_summary.json and results/*.jsonl.

    python plot.py            # -> latency.png (stage breakdown per configuration) and per-turn chart
"""
from __future__ import annotations

import glob
import json

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

STAGES = ["vad", "stt", "turn end", "llm first token", "tts first audio", "playout"]
COLORS = ["#9aa4b2", "#2a6fdb", "#7b61ff", "#e8710a", "#18a058", "#d14d72"]


def main():
    runs = []
    for f in sorted(glob.glob("results/*_summary.json")):
        s = json.load(open(f))
        if s.get("turns") and not s["run"].startswith("smoke"):
            runs.append(s)
    if not runs:
        raise SystemExit("no results/*_summary.json yet: run bench.py first")
    runs.sort(key=lambda s: s["total_ms_median"])
    best = runs[0]

    fig, axes = plt.subplots(2, 1, figsize=(11, 3 + 0.55 * len(runs) + 3.2),
                             gridspec_kw={"height_ratios": [max(1.5, 0.55 * len(runs)), 3]})
    ax = axes[0]
    for i, s in enumerate(runs):
        left = 0
        for st, c in zip(STAGES, COLORS):
            v = s["stages_ms_median"].get(st, 0)
            ax.barh(i, v, left=left, color=c, label=st if i == 0 else None)
            if v > 60:
                ax.text(left + v / 2, i, f"{v:.0f}", ha="center", va="center", color="white", fontsize=8)
            left += v
        ax.text(left + 15, i, f"{s['total_ms_median']:.0f} ms", va="center", fontsize=9, fontweight="bold")
    ax.axvline(1000, color="red", ls="--", lw=1)
    ax.text(1005, len(runs) - 0.5, "1 s goal", color="red", fontsize=8, va="top")
    ax.set_yticks(range(len(runs)), [s["run"].replace("__", "\n", 1) for s in runs], fontsize=8)
    ax.invert_yaxis()
    ax.set_xlabel("median ms from end of your speech to first bot audio")
    ax.set_title("Voice agent latency by stage (all local on a MacBook Air M3)")
    ax.legend(ncol=6, fontsize=8, loc="lower right", bbox_to_anchor=(1, 1.08))

    turns = [json.loads(l) for l in open(f"results/{best['run']}.jsonl") if '"turn"' in l]
    turns = [t for t in turns if t["transcript"] and "dragon" not in t["transcript"].lower()
             and "tokyo" not in t["transcript"].lower()][1:]
    ax = axes[1]
    for i, t in enumerate(turns):
        left = 0
        for st, c in zip(STAGES, COLORS):
            v = t["stages_ms"].get(st, 0)
            ax.barh(i, v, left=left, color=c)
            left += v
        ax.text(left + 15, i, f"{t['total_ms']} ms", va="center", fontsize=8)
    ax.axvline(1000, color="red", ls="--", lw=1)
    ax.set_yticks(range(len(turns)), [t["transcript"][:38] for t in turns], fontsize=8)
    ax.invert_yaxis()
    ax.set_xlabel("ms")
    ax.set_title(f"Every turn, fastest setup ({best['run'].replace('__', ' + ')})\n"
                 f"barge-in: bot audio stopped {', '.join(str(x) for x in best['bargein_stop_ms'])} ms "
                 f"after you started talking", fontsize=10)
    fig.tight_layout()
    fig.savefig("latency.png", dpi=150)
    print("latency.png")


if __name__ == "__main__":
    main()
