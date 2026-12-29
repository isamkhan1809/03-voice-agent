# 03 · A real-time voice agent

![time per stage](latency.png)

Streaming speech-to-text, then an LLM, then text-to-speech, built on
[Pipecat](https://github.com/pipecat-ai/pipecat). It answers fast and stops the moment you talk
over it. **Everything runs locally on a MacBook Air M3**: no API keys and no per-minute cost.

## The numbers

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

## How it works

```
mic (20 ms frames) ─▶ Silero VAD ─▶ Whisper (MLX) ─▶ user turn ─▶ Ollama LLM (streaming)
                                                                        │ first clause
speaker ◀── transport out ◀── Piper / Kokoro TTS (streaming) ◀──────────┘
   ▲                                                     
   └── barge-in: VAD hears you while the bot talks → InterruptionFrame → audio stops,
       LLM + TTS cancelled, assistant history trimmed to what was spoken
```

```
agent.py                 talk to it with your mic and speakers
bench.py                 scripted, repeatable benchmark (questions synthesized with macOS `say`)
plot.py                  latency.png from results/
voice/pipeline.py        the Pipecat pipeline and the service options
voice/latency.py         an observer that timestamps every stage of every turn, and barge-ins
voice/sim_transport.py   a stand-in mic and speaker that run in real time, for the benchmark
voice/fast_first_chunk.py  sends the first clause of each reply to TTS early
results/                 one .jsonl per setup (every turn) and a summary .json
```

## Run it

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

Part of a series of three hard AI projects: [01 · LLM from scratch](https://github.com/isamkhan1809/01-llm-from-scratch) · [02 · AI code reviewer](https://github.com/isamkhan1809/02-ai-code-reviewer) · [03 · real-time voice agent](https://github.com/isamkhan1809/03-voice-agent)
