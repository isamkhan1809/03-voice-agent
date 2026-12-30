<p align="center">
  <img src="https://capsule-render.vercel.app/api?type=waving&height=220&text=Real-Time+Voice+Agent&fontAlign=50&fontAlignY=40&color=timeGradient&customColorList=6,8,12,14,20&fontColor=ffffff&fontSize=40&animation=fadeIn&desc=03+%C2%B7+speech+%E2%86%92+LLM+%E2%86%92+speech+in+under+a+second&descAlignY=62&descSize=16" width="100%" />
</p>

<p align="center">
  <img src="https://readme-typing-svg.demolab.com?font=JetBrains+Mono&weight=600&size=22&pause=1000&color=9333EA&center=true&vCenter=true&multiline=true&repeat=true&width=720&height=120&lines=A+voice+agent+that+answers+in+853+ms;Streaming+STT+%E2%80%A2+LLM+%E2%80%A2+TTS+on+Pipecat;Talk+over+it+and+it+stops+in+~330+ms;100%25+local+on+a+MacBook+Air+M3+%E2%80%A2+%240+per+minute" alt="Typing SVG" />
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.13-9333ea?style=for-the-badge&logo=python&logoColor=white" />
  <img src="https://img.shields.io/badge/Pipecat-1.19-9333ea?style=for-the-badge" />
  <img src="https://img.shields.io/badge/Whisper-MLX-9333ea?style=for-the-badge&logo=openai&logoColor=white" />
  <img src="https://img.shields.io/badge/Ollama-Qwen2.5-9333ea?style=for-the-badge&logo=ollama&logoColor=white" />
  <img src="https://img.shields.io/badge/TTS-Piper_%7C_Kokoro-9333ea?style=for-the-badge" />
  <img src="https://img.shields.io/badge/VAD-Silero-9333ea?style=for-the-badge" />
  <img src="https://img.shields.io/badge/Apple_M3-local-9333ea?style=for-the-badge&logo=apple&logoColor=white" />
</p>

<p align="center">
  <img src="assets/stats.svg" width="100%" alt="853 ms median, 9 of 10 under 1 s, barge-in about 330 ms, $0" />
</p>

---

## Overview

Streaming speech-to-text, then an LLM, then text-to-speech, built on
[Pipecat](https://github.com/pipecat-ai/pipecat). It answers fast and stops the moment you talk
over it. **Everything runs locally on a MacBook Air M3**: no API keys and no per-minute cost.

---

## Time per stage

<p align="center">
  <img src="assets/latency.svg" width="100%" alt="Animated stacked bars: time per stage for six setups against the 1 second goal" />
</p>

Measured with `bench.py`: 10 spoken questions and 3 interruptions per setup, fed into the agent in
real time. "Total" is from the moment the question audio goes silent to the first audio of the
answer.

| Setup (STT + LLM + TTS) | median | p90 | under 1 s |
|---|---|---|---|
| **Whisper base.en + Qwen2.5 1.5B + Piper** | **853 ms** | 988 ms | **9 / 10** |
| Whisper base.en + Qwen2.5 3B + Piper | 950 ms | 1,087 ms | 5 / 10 |
| Whisper small.en + Qwen2.5 3B + Piper | 1,029 ms | 1,140 ms | 5 / 10 |
| Whisper base.en + Qwen2.5 3B + Kokoro | 1,780 ms | 2,101 ms | 0 / 10 |
| Whisper base.en + Qwen2.5 3B + Kokoro, whole sentences | 1,962 ms | 2,573 ms | 0 / 10 |
| Whisper large-v3-turbo + Qwen2.5 3B + Kokoro, whole sentences (starting point) | 2,707 ms | 3,169 ms | 0 / 10 |

**Barge-in:** when you talk over it, the bot's audio stops **~330 ms after you start speaking**
(325–347 ms over every interruption in every run). Of that, ~250 ms is the VAD confirming it is
really speech (`start_secs` 0.2 plus Silero's window); once VAD fires, audio stops within 3–17 ms.
The LLM and TTS in flight are cancelled, and the chat history keeps only what was actually said.
After one interruption the history held `"Once upon a time,"`, not the full story it was writing.

### Where the time goes (fastest setup, medians)

| stage | ms | what it is |
|---|---|---|
| VAD | 244 | Silero hears silence for `stop_secs` (0.2 s) |
| STT | 105 | Whisper base.en on Apple's MLX transcribes the whole utterance |
| turn end | 97 | the end-of-turn timer (0.2 s after VAD stop) runs out |
| LLM first token | 87 | Qwen2.5 1.5B via Ollama, prompt already cached |
| TTS first audio | 309 | LLM writes the first clause, Piper synthesizes it |
| playout | 1 | first audio chunk to the speaker |

What moved the number, in order:
1. **STT: 1,029 → 104 ms.** Whisper pads every clip to 30 s, so a big model costs ~1 s even for a
   2 s question. base.en is 10× faster and transcribed every test question correctly.
2. **TTS: Kokoro → Piper, ~1,200 → ~300–400 ms.** Kokoro sounds nicer but takes ~300–450 ms of CPU
   for even a short phrase; Piper is several times faster.
3. **Speak the first clause, not the first sentence.** `voice/fast_first_chunk.py` sends the first
   few words to TTS at the first comma, and the system prompt asks for a short opening phrase.
4. **A smaller LLM.** 1.5B shaves ~100 ms more, but it is the weakest link for quality: it
   sometimes refused harmless requests and made up the time in Tokyo. 3B is the better default if
   you can live with ~950 ms.

---

## Features

| Feature | Details |
|---|---|
| **Streaming pipeline** | Pipecat frames flow mic → VAD → STT → LLM → TTS → speaker, nothing waits for a full reply |
| **Voice activity detection** | Silero VAD with a 0.2 s stop window |
| **Speech-to-text** | Whisper on Apple MLX (base.en by default, any size via `STT_MODEL`) |
| **LLM** | Qwen2.5 1.5B or 3B through Ollama's streaming API |
| **Text-to-speech** | Piper (fast) or Kokoro (nicer voice), both local |
| **Fast first chunk** | First clause goes to TTS at the first comma, so audio starts sooner |
| **Barge-in** | Talk over it: audio stops, LLM and TTS are cancelled, history trimmed to what was said |
| **Per-stage latency observer** | Timestamps every stage of every turn to `.jsonl` |
| **Repeatable benchmark** | Simulated real-time mic, 10 questions + 3 interruptions per setup |

---

## Architecture

```
┌──────────────────────────────────────────────────────────────────────┐
│                        Real-time voice agent                         │
│                                                                      │
│  mic (20 ms frames)                                                  │
│      │                                                               │
│      ▼                                                               │
│  Silero VAD ──▶ Whisper (MLX) ──▶ user turn ──▶ Ollama LLM (stream)  │
│      │                                                │              │
│      │ barge-in                                       │ first clause │
│      ▼                                                ▼              │
│  InterruptionFrame ──cancel──▶  LLM + TTS    Piper / Kokoro TTS      │
│                                                       │              │
│                                                       ▼              │
│                                       transport out ──▶ speaker      │
│                                                                      │
│  voice/latency.py observes every frame → results/*.jsonl → charts    │
└──────────────────────────────────────────────────────────────────────┘
```

---

## Project Structure

```
03-voice-agent/
├── agent.py                  # talk to it with your mic and speakers
├── bench.py                  # scripted, repeatable benchmark (macOS `say` questions)
├── plot.py                   # static latency.png
├── voice/
│   ├── pipeline.py           # the Pipecat pipeline and service options
│   ├── latency.py            # observer: timestamps every stage, and barge-ins
│   ├── sim_transport.py      # real-time stand-in mic and speaker for the benchmark
│   └── fast_first_chunk.py   # first clause of each reply to TTS early
├── assets/                   # animated SVG charts + generator
└── results/                  # one .jsonl per setup + summary .json
```

---

## Quick Start

```bash
brew install portaudio ollama
ollama serve &
ollama pull qwen2.5:1.5b && ollama pull qwen2.5:3b
python3 -m venv .venv
CFLAGS=-I/opt/homebrew/include LDFLAGS=-L/opt/homebrew/lib .venv/bin/pip install -r requirements.txt
cp .env.example .env            # pick STT / LLM / TTS here
.venv/bin/python agent.py       # talk to it (use headphones, or it hears itself)
```

Benchmark and chart:

```bash
.venv/bin/python bench.py --tts piper --llm qwen2.5:1.5b
.venv/bin/python bench.py --stt mlx-community/whisper-small.en-mlx --tts piper
.venv/bin/python plot.py
```

Models download on first use (Whisper from Hugging Face, Kokoro and Piper voices from GitHub /
Hugging Face). The first turn of each run loads them and is left out of the numbers.

---

## Configuration

| Environment Variable | Default | Description |
|---|---|---|
| `STT_MODEL` | `mlx-community/whisper-base.en-mlx` | any MLX Whisper model |
| `LLM_MODEL` | `qwen2.5:3b` | any Ollama model (`qwen2.5:1.5b` is fastest) |
| `OLLAMA_BASE_URL` | `http://localhost:11434/v1` | local model server |
| `TTS` | `kokoro` | `kokoro` or `piper` (`piper` is fastest) |
| `TTS_VOICE` | `af_heart` / `en_US-lessac-medium` | voice for the chosen TTS |
| `VAD_STOP_SECS` | `0.2` | silence before VAD says you stopped |
| `TURN_TIMEOUT_SECS` | `0.2` | extra wait before the turn ends |
| `SMART_TURN` | `0` | `1` uses Pipecat's Smart Turn model for pauses |
| `FAST_FIRST_CHUNK` | `1` | send the first clause to TTS early |

---

## Honest caveats

- The benchmark speaks synthetic questions (macOS `say`) into a simulated microphone, so it has
  no room noise, no echo and perfect pronunciation. A real mic will add misheard words, and
  laptop speakers without headphones will trigger barge-in on the bot's own voice.
- The live `agent.py` uses the same pipeline and logs the same per-stage numbers to
  `results/live.jsonl`, but I did not record live-mic numbers for this README.
- The "turn end" rule is simple (0.2 s of silence after VAD). It is fast but can cut you off if
  you pause mid-sentence; `SMART_TURN=1` switches to Pipecat's Smart Turn model, which is
  smarter about pauses and slower.

---

<p align="center">
  <b>Part of a series of three hard AI projects</b><br/>
  <a href="https://github.com/isamkhan1809/01-llm-from-scratch">01 · LLM from scratch</a> ·
  <a href="https://github.com/isamkhan1809/02-ai-code-reviewer">02 · AI code reviewer</a> ·
  <a href="https://github.com/isamkhan1809/03-voice-agent">03 · real-time voice agent</a>
</p>

<p align="center">
  <img src="https://capsule-render.vercel.app/api?type=waving&height=120&section=footer&color=timeGradient&customColorList=6,8,12,14,20&animation=fadeIn" width="100%" />
</p>
