"""Chunks → embeddings using the OpenAI embeddings API."""

from __future__ import annotations

from typing import List


async def embed_chunks(
    chunks: List[dict],
    model: str = "text-embedding-3-small",
    api_key: str | None = None,
    batch_size: int = 100,
) -> List[dict]:
    """
    Embed a list of chunk dicts (each must have "text" key).
    Adds an "embedding" key to each chunk dict.
    Processes in batches to avoid API limits.

    Returns the same list with embeddings added in-place.
    """
    try:
        from openai import AsyncOpenAI
    except ImportError as exc:
        raise ImportError("openai package is required for embeddings.") from exc

    client = AsyncOpenAI(api_key=api_key) if api_key else AsyncOpenAI()

    for i in range(0, len(chunks), batch_size):
        batch = chunks[i : i + batch_size]
        texts = [c["text"] for c in batch]

        response = await client.embeddings.create(
            model=model,
            input=texts,
        )

        for chunk, embed_data in zip(batch, response.data):
            chunk["embedding"] = embed_data.embedding

    return chunks


def embed_chunks_sync(
    chunks: List[dict],
    model: str = "text-embedding-3-small",
    api_key: str | None = None,
    batch_size: int = 100,
) -> List[dict]:
    """Synchronous wrapper around embed_chunks for CLI usage."""
    import asyncio
    return asyncio.run(embed_chunks(chunks, model=model, api_key=api_key, batch_size=batch_size))
