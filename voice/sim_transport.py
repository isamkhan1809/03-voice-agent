"""A stand-in for the microphone and speaker, so latency can be measured the same way every run.

Input: plays a script of WAV files into the pipeline in real time (20 ms frames), with silence
between them, exactly as a microphone would. It knows the instant each utterance's last voiced
sample went in, which is the true "you stopped talking" moment.
Output: consumes the bot's audio at real-time speed (like a speaker) and records it to a WAV.
"""
from __future__ import annotations

import asyncio
import time
import wave

import numpy as np
from pipecat.frames.frames import ClientConnectedFrame, Frame, InputAudioRawFrame, OutputAudioRawFrame, StartFrame
from pipecat.transports.base_input import BaseInputTransport
from pipecat.transports.base_output import BaseOutputTransport
from pipecat.transports.base_transport import BaseTransport, TransportParams

SR = 16000
FRAME = SR // 50  # 20 ms


def load_wav(path: str) -> np.ndarray:
    with wave.open(path) as w:
        assert w.getframerate() == SR and w.getsampwidth() == 2 and w.getnchannels() == 1, path
        return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)


def voiced_end(samples: np.ndarray, thresh: int = 300) -> int:
    """Index just after the last sample louder than `thresh` (trailing silence trimmed)."""
    idx = np.nonzero(np.abs(samples) > thresh)[0]
    return int(idx[-1]) + 1 if len(idx) else len(samples)


class SimInput(BaseInputTransport):
    """A microphone that never stops: 20 ms frames of silence, with queued utterances mixed in."""

    def __init__(self, params: TransportParams, script, recorder):
        super().__init__(params)
        self.script = script      # async callable(mic) that drives the conversation
        self.recorder = recorder
        self._pending = np.zeros(0, dtype=np.int16)
        self._speech_end_at = -1   # sample index (within _pending) of the end of voiced audio
        self._speech_start_at = -1
        self._tasks = []

    async def start(self, frame: StartFrame):
        await super().start(frame)
        await self.set_transport_ready(frame)
        await self.push_frame(ClientConnectedFrame())
        self._tasks = [self.create_task(self._clock()), self.create_task(self.script(self))]

    async def _clock(self):
        t_next = time.monotonic()
        while True:
            chunk = self._pending[:FRAME]
            self._pending = self._pending[FRAME:]
            if self._speech_start_at >= 0:
                if self._speech_start_at < FRAME:
                    self.recorder.speech_start_hint = time.time()
                    self._speech_start_at = -1
                else:
                    self._speech_start_at -= FRAME
            if self._speech_end_at >= 0:
                if self._speech_end_at <= FRAME:
                    self.recorder.speech_end_hint = time.time()
                    self._speech_end_at = -1
                else:
                    self._speech_end_at -= FRAME
            if len(chunk) < FRAME:
                chunk = np.pad(chunk, (0, FRAME - len(chunk)))
            await self.push_audio_frame(InputAudioRawFrame(audio=chunk.tobytes(), sample_rate=SR, num_channels=1))
            t_next += 0.02
            await asyncio.sleep(max(0, t_next - time.monotonic()))

    async def silence(self, secs: float):
        await asyncio.sleep(secs)

    async def say(self, samples: np.ndarray):
        """Queue an utterance and return once it has been fully 'spoken' into the mic."""
        self._speech_end_at = voiced_end(samples)
        loud = np.nonzero(np.abs(samples) > 300)[0]
        self._speech_start_at = int(loud[0]) if len(loud) else 0
        self._pending = samples.copy()
        while len(self._pending):
            await asyncio.sleep(0.01)

    async def _stop_tasks(self):
        for t in self._tasks:
            await self.cancel_task(t)
        self._tasks = []

    async def stop(self, frame):
        await super().stop(frame)
        await self._stop_tasks()

    async def cancel(self, frame):
        await super().cancel(frame)
        await self._stop_tasks()


class SimOutput(BaseOutputTransport):
    def __init__(self, params: TransportParams, wav_path: str | None = None):
        super().__init__(params)
        self.wav_path = wav_path
        self._chunks: list[bytes] = []

    async def start(self, frame: StartFrame):
        await super().start(frame)
        await self.set_transport_ready(frame)

    async def write_frame(self, frame: Frame) -> bool:
        if isinstance(frame, OutputAudioRawFrame):
            self._chunks.append(frame.audio)
            # play at real-time speed, like a speaker would
            await asyncio.sleep(len(frame.audio) / 2 / frame.sample_rate)
            return True
        return False

    def save(self, sample_rate: int):
        if self.wav_path and self._chunks:
            with wave.open(self.wav_path, "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(sample_rate)
                w.writeframes(b"".join(self._chunks))


class SimTransport(BaseTransport):
    def __init__(self, script, recorder, wav_path=None):
        super().__init__()
        self.params = TransportParams(audio_in_enabled=True, audio_in_sample_rate=SR,
                                      audio_out_enabled=True, audio_out_sample_rate=24000)
        self._in = SimInput(self.params, script, recorder)
        self._out = SimOutput(self.params, wav_path)

    def input(self):
        return self._in

    def output(self):
        return self._out
