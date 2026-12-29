"""Per-stage latency marks for every turn, plus barge-in timing.

Marks (wall clock), anchored at the moment you actually stop talking:
    speech_end      last voiced audio sent (known exactly in the benchmark; VAD stop - stop_secs live)
    vad_stop        VAD decides you stopped
    stt_final       final transcript out of Whisper
    llm_request     user turn closed, context sent to the LLM
    llm_first_token first streamed token
    tts_first_audio first synthesized audio chunk
    bot_speaking    first audio reaches the speaker (BotStartedSpeaking)
"""
from __future__ import annotations

import json
import time

from pipecat.frames.frames import (
    BotStartedSpeakingFrame,
    BotStoppedSpeakingFrame,
    InterruptionFrame,
    LLMContextFrame,
    LLMTextFrame,
    TranscriptionFrame,
    TTSAudioRawFrame,
    VADUserStartedSpeakingFrame,
    VADUserStoppedSpeakingFrame,
)
from pipecat.observers.base_observer import BaseObserver, FramePushed

STAGES = [  # (name, from mark, to mark)
    ("vad", "speech_end", "vad_stop"),
    ("stt", "vad_stop", "stt_final"),
    ("turn end", "stt_final", "llm_request"),
    ("llm first token", "llm_request", "llm_first_token"),
    ("tts first audio", "llm_first_token", "tts_first_audio"),
    ("playout", "tts_first_audio", "bot_speaking"),
]


class LatencyRecorder(BaseObserver):
    def __init__(self, vad_stop_secs: float, log_path: str | None = None, on_turn=None):
        super().__init__()
        self.vad_stop_secs = vad_stop_secs
        self.log_path = log_path
        self.on_turn = on_turn
        self.turns: list[dict] = []
        self.bargeins: list[dict] = []
        self.bot_speaking = False
        self._cur: dict = {}
        self._seen: set[int] = set()
        self._barge: dict | None = None
        self.transcripts: list[str] = []
        self.speech_end_hint: float | None = None    # set by the simulated transport
        self.speech_start_hint: float | None = None
        self._last_vad: dict = {}

    def _mark(self, key: str, t: float):
        self._cur.setdefault(key, t)

    async def on_push_frame(self, data: FramePushed):
        f = data.frame
        if f.id in self._seen:
            return
        self._seen.add(f.id)
        now = time.time()
        if isinstance(f, (VADUserStartedSpeakingFrame, VADUserStoppedSpeakingFrame)):
            # the same event can arrive as two frame objects (downstream + upstream copies)
            if now - self._last_vad.get(type(f), 0) < 0.15:
                return
            self._last_vad[type(f)] = now
        if isinstance(f, VADUserStartedSpeakingFrame):
            if self.bot_speaking and self._barge is None:
                self._barge = {"user_started": now, "speech_start": self.speech_start_hint or now - 0.2,
                               "speech_start_exact": self.speech_start_hint is not None}
            self.speech_start_hint = None
        elif isinstance(f, InterruptionFrame) and self._barge is not None:
            self._barge.setdefault("interruption", now)
        elif isinstance(f, VADUserStoppedSpeakingFrame):
            self._cur = {"speech_end": self.speech_end_hint or now - self.vad_stop_secs,
                         "speech_end_exact": self.speech_end_hint is not None}
            self.speech_end_hint = None
            self._mark("vad_stop", now)
        elif isinstance(f, TranscriptionFrame) and self._cur:
            self._mark("stt_final", now)
            self.transcripts.append(f.text)
            self._cur["transcript"] = (self._cur.get("transcript", "") + " " + f.text).strip()
        elif isinstance(f, LLMContextFrame) and "stt_final" in self._cur:
            self._mark("llm_request", now)
        elif isinstance(f, LLMTextFrame) and "llm_request" in self._cur:
            self._mark("llm_first_token", now)
        elif isinstance(f, TTSAudioRawFrame) and "llm_first_token" in self._cur:
            self._mark("tts_first_audio", now)
        elif isinstance(f, BotStartedSpeakingFrame):
            self.bot_speaking = True
            if "tts_first_audio" in self._cur and "bot_speaking" not in self._cur:
                self._mark("bot_speaking", now)
                self._finish_turn()
        elif isinstance(f, BotStoppedSpeakingFrame):
            self.bot_speaking = False
            if self._barge is not None:
                self._barge["bot_stopped"] = now
                b = self._barge
                b["stop_after_user_started_ms"] = round(1000 * (now - b["user_started"]))  # from VAD start
                b["stop_after_speech_start_ms"] = round(1000 * (now - b["speech_start"]))  # from first sound
                if "interruption" in b:
                    b["interruption_after_user_started_ms"] = round(1000 * (b["interruption"] - b["user_started"]))
                self.bargeins.append(b)
                self._write({"type": "bargein", **b})
                self._barge = None

    def _finish_turn(self):
        c = self._cur
        stages = {name: round(1000 * (c[b] - c[a])) for name, a, b in STAGES if a in c and b in c}
        rec = {"type": "turn", "transcript": c.get("transcript", ""), "stages_ms": stages,
               "total_ms": round(1000 * (c["bot_speaking"] - c["speech_end"])),
               "speech_end_exact": c.get("speech_end_exact", False)}
        self.turns.append(rec)
        self._write(rec)
        if self.on_turn:
            self.on_turn(rec)
        self._cur = {}

    def _write(self, rec: dict):
        if self.log_path:
            with open(self.log_path, "a") as f:
                f.write(json.dumps(rec) + "\n")
