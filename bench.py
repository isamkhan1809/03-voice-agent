"""Scripted benchmark: talk to the agent with recorded questions, measure every stage, test barge-in.

    python bench.py                          # default local stack
    python bench.py --llm qwen2.5:1.5b       # try another option for one stage
    python bench.py --stt mlx-community/distil-whisper-large-v3

Writes results/<run>.jsonl (one line per turn / barge-in) and results/<run>_bot.wav.
Questions are synthesized with macOS `say` (cached in audio/).
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import statistics
import subprocess
import sys
import time

from loguru import logger

from pipecat.frames.frames import EndFrame
from pipecat.pipeline.worker import PipelineWorker
from pipecat.pipeline.worker import PipelineParams
from pipecat.workers.runner import WorkerRunner

from voice.latency import LatencyRecorder
from voice.pipeline import AgentConfig, make_pipeline
from voice.sim_transport import load_wav
from voice.sim_transport import SimTransport

WARMUP = "Hello there, can you hear me?"
QUESTIONS = [
    "What is the capital of France?",
    "Give me one tip for sleeping better.",
    "How many legs does a spider have?",
    "What should I cook for dinner tonight?",
    "Why is the sky blue?",
    "Can you recommend a good book?",
    "What's a fun fact about octopuses?",
    "How far away is the moon?",
    "What is the boiling point of water?",
    "Tell me a short joke.",
]
LONG_ASK = "Tell me a long story about a dragon who learns to bake bread."
INTERRUPT = "Wait, stop. What time is it in Tokyo?"


def tts_wav(text: str, voice: str = "Samantha") -> str:
    os.makedirs("audio", exist_ok=True)
    path = f"audio/{abs(hash((text, voice))) % 10**10}.wav"
    if not os.path.exists(path):
        subprocess.run(["say", "-v", voice, "-o", path, "--data-format=LEI16@16000", text], check=True)
    return path


async def wait_for(cond, timeout: float, poll: float = 0.05) -> bool:
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout:
        if cond():
            return True
        await asyncio.sleep(poll)
    return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stt")
    ap.add_argument("--llm")
    ap.add_argument("--voice")
    ap.add_argument("--tts", choices=["kokoro", "piper"])
    ap.add_argument("--questions", type=int, default=len(QUESTIONS))
    ap.add_argument("--bargeins", type=int, default=3)
    ap.add_argument("--name", default=None)
    ap.add_argument("--no-fast-first-chunk", action="store_true", help="wait for whole sentences before TTS")
    args = ap.parse_args()

    cfg = AgentConfig()
    if args.stt:
        cfg.stt_model = args.stt
    if args.llm:
        cfg.llm_model = args.llm
    if args.voice:
        cfg.tts_voice = args.voice
    if args.tts:
        cfg.tts = args.tts
    if args.no_fast_first_chunk:
        cfg.fast_first_chunk = False
    run = args.name or (f"{cfg.stt_model.split('/')[-1].replace('-mlx', '')}__{cfg.llm_model.replace(':', '-')}__{cfg.tts}"
                        f"{'' if cfg.fast_first_chunk else '-sentence'}")
    os.makedirs("results", exist_ok=True)
    log_path = f"results/{run}.jsonl"
    if os.path.exists(log_path):
        os.remove(log_path)
    logger.remove()
    logger.add(sys.stderr, level="WARNING")

    rec = LatencyRecorder(cfg.vad_stop_secs, log_path,
                          on_turn=lambda t: print(f"  turn {t['total_ms']:>5} ms  {t['stages_ms']}  «{t['transcript']}»", flush=True))
    clips = {q: load_wav(tts_wav(q)) for q in [WARMUP, *QUESTIONS, LONG_ASK, INTERRUPT]}
    worker_box = {}

    async def answered(n_before: int, timeout=30.0) -> bool:
        ok = await wait_for(lambda: len(rec.turns) > n_before, timeout)
        await wait_for(lambda: not rec.bot_speaking, 40.0)
        return ok

    async def script(mic):
        await mic.silence(1.0)
        print("warmup (loads models, not counted)")
        n = len(rec.turns); await mic.say(clips[WARMUP]); await answered(n, 90); await mic.silence(0.8)
        warm = len(rec.turns)
        for q in QUESTIONS[: args.questions]:
            n = len(rec.turns)
            await mic.say(clips[q])
            if not await answered(n):
                print(f"  no answer to: {q}")
            await mic.silence(0.8)
        for i in range(args.bargeins):
            n = len(rec.turns)
            await mic.say(clips[LONG_ASK])
            await wait_for(lambda: len(rec.turns) > n, 30)
            await mic.silence(1.5)  # let it talk for a moment, then talk over it
            if rec.bot_speaking:
                b = len(rec.bargeins)
                await mic.say(clips[INTERRUPT])
                await wait_for(lambda: len(rec.bargeins) > b, 10)
                print(f"  barge-in: audio stopped {rec.bargeins[-1]['stop_after_speech_start_ms'] if len(rec.bargeins) > b else '??'} ms after you started talking")
            n2 = len(rec.turns)
            await wait_for(lambda: len(rec.turns) > n2, 30)
            await wait_for(lambda: not rec.bot_speaking, 40)
            await mic.silence(1.0)
        rec.warmup_turns = warm
        await worker_box["w"].queue_frames([EndFrame()])

    transport = SimTransport(script, rec, wav_path=f"results/{run}_bot.wav")
    box = {}

    async def go():
        pipeline, context = make_pipeline(transport, cfg)
        box["context"] = context
        worker = PipelineWorker(pipeline, observers=[rec], idle_timeout_secs=None,
                                params=PipelineParams(enable_metrics=True, audio_in_sample_rate=16000,
                                                      audio_out_sample_rate=24000))
        worker_box["w"] = worker
        runner = WorkerRunner()
        await runner.add_workers(worker)
        await runner.run()

    print(f"run: {run}")
    asyncio.run(go())
    context = box["context"]
    transport.output().save(24000)

    turns = rec.turns[getattr(rec, "warmup_turns", 1):]
    # barge-in answers and the long stories are not part of the plain Q&A latency set
    qa = [t for t in turns if t["transcript"] and "dragon" not in t["transcript"].lower()
          and "tokyo" not in t["transcript"].lower()]
    summary = {"run": run, "config": cfg.__dict__, "turns": len(qa),
               "total_ms_median": statistics.median([t["total_ms"] for t in qa]) if qa else None,
               "total_ms_p90": sorted(t["total_ms"] for t in qa)[int(0.9 * (len(qa) - 1))] if qa else None,
               "under_1s": sum(t["total_ms"] < 1000 for t in qa),
               "stages_ms_median": {k: statistics.median([t["stages_ms"][k] for t in qa if k in t["stages_ms"]])
                                    for k in (qa[0]["stages_ms"] if qa else {})},
               "bargein_stop_ms": [b["stop_after_speech_start_ms"] for b in rec.bargeins],
               "bargein_stop_after_vad_ms": [b["stop_after_user_started_ms"] for b in rec.bargeins],
               "history_after_bargein": [m for m in context.get_messages() if m.get("role") == "assistant"][-4:]}
    json.dump(summary, open(f"results/{run}_summary.json", "w"), indent=2, default=str)
    print(json.dumps({k: v for k, v in summary.items() if k != "history_after_bargein"}, indent=2, default=str))


if __name__ == "__main__":
    main()
