"""Animated SVG charts for the README, from results/*_summary.json.

    python assets/make_charts.py   ->  assets/latency.svg, assets/stats.svg
"""
import glob
import json
import os
import statistics
import sys

sys.path.insert(0, os.path.dirname(__file__))
from svgchart import PALETTE, stacked_hbars, stat_cards, svg  # noqa: E402

STAGES = ["vad", "stt", "turn end", "llm first token", "tts first audio"]
COLORS = ["#64748b", PALETTE[1], PALETTE[0], PALETTE[3], PALETTE[2]]


def label(run):
    stt, llm, tts = run.split("__")
    tts = tts.replace("-sentence", " (sentences)")
    stt = stt.replace("whisper-", "whisper ").replace("-q4", "")
    return f"{stt} · {llm.replace('qwen2.5-', 'qwen ')} · {tts}"


def main():
    runs = [json.load(open(f)) for f in glob.glob("results/*_summary.json")]
    runs = sorted([r for r in runs if r.get("turns")], key=lambda r: r["total_ms_median"])
    rows = [(label(r["run"]), r["stages_ms_median"], f"{r['total_ms_median']:.0f} ms") for r in runs]
    body, h = stacked_hbars(24, 36, 912, rows, STAGES, COLORS, goal=1000,
                            title="Median time from end of speech to first bot audio · 6 setups · MacBook Air M3",
                            row_h=40, label_w=400)
    open("assets/latency.svg", "w").write(svg(960, int(h) + 10, body, "Latency per stage"))

    best = runs[0]
    barge = best["bargein_stop_ms"]
    cards = [(f"{best['total_ms_median']:.0f} ms", "median response"),
             (f"{best['under_1s']}/{best['turns']}", "turns under 1 s"),
             (f"{statistics.median(barge):.0f} ms", "barge-in: audio stops"),
             (f"{runs[-1]['total_ms_median'] / best['total_ms_median']:.1f}×", "faster than start"),
             ("$0", "API cost (all local)")]
    open("assets/stats.svg", "w").write(svg(960, 102, stat_cards(12, 12, 936, cards), "Benchmark summary"))
    print("assets/latency.svg assets/stats.svg")


if __name__ == "__main__":
    main()
