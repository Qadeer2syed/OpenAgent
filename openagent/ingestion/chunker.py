"""Text → overlapping chunks with token-aware sizing."""

from __future__ import annotations

import re
from typing import List


def chunk_text(
    text: str,
    chunk_size: int = 500,
    overlap: int = 50,
    source: str = "",
) -> List[dict]:
    """
    Split text into overlapping chunks.

    Uses tiktoken for token counting so chunk_size is in tokens.
    Falls back to approximate word-count if tiktoken is unavailable.

    Returns a list of dicts: {"text": str, "source": str, "chunk_index": int}
    """
    if not text or not text.strip():
        return []

    try:
        import tiktoken
        enc = tiktoken.get_encoding("cl100k_base")
        tokens = enc.encode(text)
        chunks = _chunk_tokens(tokens, enc, chunk_size, overlap)
    except ImportError:
        # Fallback: split by words, approximate 0.75 tokens/word
        words = text.split()
        word_chunk = max(1, int(chunk_size * 0.75))
        word_overlap = max(0, int(overlap * 0.75))
        chunks = _chunk_words(words, word_chunk, word_overlap)

    return [
        {"text": chunk, "source": source, "chunk_index": i}
        for i, chunk in enumerate(chunks)
        if chunk.strip()
    ]


def _chunk_tokens(tokens: list, enc, chunk_size: int, overlap: int) -> List[str]:
    chunks = []
    start = 0
    total = len(tokens)
    while start < total:
        end = min(start + chunk_size, total)
        chunk_tokens = tokens[start:end]
        chunk_text = enc.decode(chunk_tokens)
        chunks.append(chunk_text)
        if end == total:
            break
        start += chunk_size - overlap
    return chunks


def _chunk_words(words: list, chunk_size: int, overlap: int) -> List[str]:
    chunks = []
    start = 0
    total = len(words)
    while start < total:
        end = min(start + chunk_size, total)
        chunk = " ".join(words[start:end])
        chunks.append(chunk)
        if end == total:
            break
        start += chunk_size - overlap
    return chunks
