"""Talk to the voice agent with your microphone and speakers.

    python agent.py

Use headphones: on laptop speakers the mic hears the bot and it will interrupt itself.
Each turn's latency breakdown is printed and appended to results/live.jsonl.
"""
from __future__ import annotations

import asyncio
import os
import sys

from dotenv import load_dotenv
from loguru import logger

from pipecat.frames.frames import LLMRunFrame
from pipecat.pipeline.worker import PipelineParams, PipelineWorker
from pipecat.transports.local.audio import LocalAudioTransport, LocalAudioTransportParams
from pipecat.workers.runner import WorkerRunner

from voice.latency import LatencyRecorder
from voice.pipeline import AgentConfig, make_pipeline

load_dotenv()
logger.remove()
logger.add(sys.stderr, level=os.getenv("LOG_LEVEL", "WARNING"))


async def main():
    cfg = AgentConfig()
    os.makedirs("results", exist_ok=True)
    rec = LatencyRecorder(cfg.vad_stop_secs, "results/live.jsonl", on_turn=lambda t: print(
        f"[{t['total_ms']} ms] {t['stages_ms']}  you said: «{t['transcript']}»", flush=True))
    transport = LocalAudioTransport(LocalAudioTransportParams(
        audio_in_enabled=True, audio_out_enabled=True, audio_in_sample_rate=16000, audio_out_sample_rate=24000))
    pipeline, context = make_pipeline(transport, cfg)
    worker = PipelineWorker(pipeline, observers=[rec], idle_timeout_secs=None,
                            params=PipelineParams(enable_metrics=True, audio_in_sample_rate=16000,
                                                  audio_out_sample_rate=24000))
    runner = WorkerRunner()
    await runner.add_workers(worker)
    context.add_message({"role": "developer", "content": "Greet the user in one short sentence."})
    await worker.queue_frames([LLMRunFrame()])
    print(f"Listening (STT {cfg.stt_model}, LLM {cfg.llm_model}, TTS {cfg.tts}). Ctrl-C to quit.")
    await runner.run()


if __name__ == "__main__":
    asyncio.run(main())
