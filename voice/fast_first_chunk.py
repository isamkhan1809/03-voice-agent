"""Send the first clause of each reply to TTS early.

Pipecat's default aggregator waits for a full sentence before calling TTS. For the *first* chunk
of a reply this aggregator also cuts at a comma, colon, semicolon or dash once there are at least
`min_words` words, so the speaker starts sooner. Later chunks are whole sentences, which sound
more natural.
"""
from __future__ import annotations

from collections.abc import AsyncIterator

from pipecat.utils.text.base_text_aggregator import Aggregation, TextType
from pipecat.utils.text.simple_text_aggregator import SimpleTextAggregator

CLAUSE_END = ",;:—"


class FastFirstChunkAggregator(SimpleTextAggregator):
    def __init__(self, min_words: int = 3, **kwargs):
        super().__init__(**kwargs)
        self.min_words = min_words
        self._first_sent = False

    async def aggregate(self, text: str) -> AsyncIterator[Aggregation]:
        if self._aggregation_type == TextType.TOKEN:
            async for a in super().aggregate(text):
                yield a
            return
        for char in text:
            if not self._first_sent and char in CLAUSE_END and len(self._text.split()) >= self.min_words:
                chunk = (self._text + char).strip(" ")
                self._text = ""
                self._first_sent = True
                yield Aggregation(text=chunk, type=TextType.SENTENCE)
                continue
            self._text += char
            result = await self._check_sentence_with_lookahead(char)
            if result:
                self._first_sent = True
                yield result

    async def flush(self):
        self._first_sent = False  # flush marks the end of a reply
        return await super().flush()

    async def handle_interruption(self):
        self._first_sent = False
        await super().handle_interruption()

    async def reset(self):
        self._first_sent = False
        await super().reset()


def install(tts, min_words: int = 3) -> None:
    """Swap the TTS service's sentence aggregator for this one (Pipecat 1.19 internals)."""
    old = tts._text_aggregator
    tts._text_aggregator = FastFirstChunkAggregator(min_words=min_words, aggregation_type=old._aggregation_type,
                                                    language=old.language)
