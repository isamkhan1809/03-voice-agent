"""Builds the voice pipeline: mic -> VAD -> STT -> LLM -> TTS -> speaker, all local by default.

Every stage streams:
  * VAD (Silero) decides when you start / stop talking, 20 ms at a time
  * STT (Whisper on Apple's MLX) transcribes the segment the moment VAD says you stopped
  * LLM (Ollama, OpenAI-compatible) streams tokens
  * TTS (Kokoro) starts speaking the first sentence while the LLM is still writing the rest
Barge-in: when VAD hears you while the bot talks, Pipecat sends an InterruptionFrame that
stops the audio, cancels the LLM / TTS in flight, and the assistant aggregator keeps only
the words that were actually spoken in the chat history.
"""
from __future__ import annotations

import os
from dataclasses import dataclass

from pipecat.audio.vad.silero import SileroVADAnalyzer
from pipecat.audio.vad.vad_analyzer import VADParams
from pipecat.pipeline.pipeline import Pipeline
from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.processors.aggregators.llm_response_universal import (
    LLMContextAggregatorPair,
    LLMUserAggregatorParams,
)
from pipecat.turns.user_start.vad_user_turn_start_strategy import VADUserTurnStartStrategy
from pipecat.turns.user_start.transcription_user_turn_start_strategy import TranscriptionUserTurnStartStrategy
from pipecat.turns.user_stop.speech_timeout_user_turn_stop_strategy import SpeechTimeoutUserTurnStopStrategy
from pipecat.turns.user_turn_strategies import UserTurnStrategies

SYSTEM_PROMPT = (
    "You are a friendly voice assistant. Your replies are spoken aloud, so answer in one or two short "
    "sentences of plain speech: no lists, no markdown, no emojis. Begin with a short phrase of a few "
    "words (it is spoken while you write the rest). If asked for something long, start with the most "
    "important part."
)


@dataclass
class AgentConfig:
    stt_model: str = os.getenv("STT_MODEL", "mlx-community/whisper-base.en-mlx")
    llm_model: str = os.getenv("LLM_MODEL", "qwen2.5:3b")
    llm_base_url: str = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434/v1")
    tts: str = os.getenv("TTS", "kokoro")               # kokoro | piper
    tts_voice: str = os.getenv("TTS_VOICE", "")          # default: af_heart (kokoro), en_US-lessac-medium (piper)
    vad_stop_secs: float = float(os.getenv("VAD_STOP_SECS", "0.2"))
    turn_timeout_secs: float = float(os.getenv("TURN_TIMEOUT_SECS", "0.2"))
    smart_turn: bool = os.getenv("SMART_TURN", "0") == "1"
    fast_first_chunk: bool = os.getenv("FAST_FIRST_CHUNK", "1") == "1"


def make_services(cfg: AgentConfig):
    from pipecat.services.kokoro.tts import KokoroTTSService
    from pipecat.services.ollama.llm import OLLamaLLMService
    from pipecat.services.whisper.stt import WhisperSTTServiceMLX
    from pipecat.transcriptions.language import Language

    stt = WhisperSTTServiceMLX(settings=WhisperSTTServiceMLX.Settings(model=cfg.stt_model, language=Language.EN))
    llm = OLLamaLLMService(base_url=cfg.llm_base_url,
                           settings=OLLamaLLMService.Settings(model=cfg.llm_model, system_instruction=SYSTEM_PROMPT))
    if cfg.tts == "piper":
        from pipecat.services.piper.tts import PiperTTSService
        tts = PiperTTSService(settings=PiperTTSService.Settings(voice=cfg.tts_voice or "en_US-lessac-medium"))
    else:
        tts = KokoroTTSService(settings=KokoroTTSService.Settings(voice=cfg.tts_voice or "af_heart"))
    if cfg.fast_first_chunk:
        from voice.fast_first_chunk import install
        install(tts)
    return stt, llm, tts


def make_pipeline(transport, cfg: AgentConfig, extra_processors_after_output=()):
    stt, llm, tts = make_services(cfg)
    vad = SileroVADAnalyzer(params=VADParams(stop_secs=cfg.vad_stop_secs))
    if cfg.smart_turn:
        strategies = UserTurnStrategies()  # Pipecat default: VAD + Smart Turn v3 model
    else:
        strategies = UserTurnStrategies(
            start=[VADUserTurnStartStrategy(), TranscriptionUserTurnStartStrategy()],
            stop=[SpeechTimeoutUserTurnStopStrategy(user_speech_timeout=cfg.turn_timeout_secs)],
        )
    context = LLMContext()
    user_agg, assistant_agg = LLMContextAggregatorPair(
        context, user_params=LLMUserAggregatorParams(vad_analyzer=vad, user_turn_strategies=strategies))
    pipeline = Pipeline([
        transport.input(),
        stt,
        user_agg,
        llm,
        tts,
        transport.output(),
        *extra_processors_after_output,
        assistant_agg,
    ])
    return pipeline, context
