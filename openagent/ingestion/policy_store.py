"""ChromaDB storage + retrieval with LRU cache.

Namespaces:
  - "policies"       — config/policies/ documents
  - "supporting_docs" — config/supporting_docs/ documents

Cache is keyed on (query, namespace, top_k). Cleared on ingest.
"""

from __future__ import annotations

import hashlib
from functools import lru_cache
from pathlib import Path
from typing import List, Optional


_CACHE_SIZE = 256


class PolicyStore:
    def __init__(self, persist_dir: str = "data/chroma"):
        self._persist_dir = persist_dir
        self._client = None
        self._collections: dict = {}
        # LRU cache is applied per-instance via a closure below
        self._search_cached = lru_cache(maxsize=_CACHE_SIZE)(self._search_impl)

    def _get_client(self):
        if self._client is None:
            try:
                import chromadb
            except ImportError as exc:
                raise ImportError(
                    "chromadb is required. Install with: pip install chromadb"
                ) from exc
            Path(self._persist_dir).mkdir(parents=True, exist_ok=True)
            self._client = chromadb.PersistentClient(path=self._persist_dir)
        return self._client

    def _get_collection(self, namespace: str):
        if namespace not in self._collections:
            client = self._get_client()
            self._collections[namespace] = client.get_or_create_collection(
                name=namespace,
                metadata={"hnsw:space": "cosine"},
            )
        return self._collections[namespace]

    def upsert_chunks(self, chunks: List[dict], namespace: str) -> None:
        """Insert or update chunks in the given namespace. Each chunk must have
        text, embedding, source, and chunk_index. chunk_id is generated from source+index."""
        collection = self._get_collection(namespace)
        ids = []
        embeddings = []
        documents = []
        metadatas = []

        for chunk in chunks:
            chunk_id = _make_chunk_id(chunk["source"], chunk["chunk_index"])
            ids.append(chunk_id)
            embeddings.append(chunk["embedding"])
            documents.append(chunk["text"])
            metadatas.append({
                "source": chunk["source"],
                "chunk_index": chunk["chunk_index"],
                "namespace": namespace,
            })

        collection.upsert(ids=ids, embeddings=embeddings, documents=documents, metadatas=metadatas)
        # Invalidate cache after any write
        self.clear_cache()

    def delete_chunks(self, chunk_ids: List[str], namespace: str) -> None:
        """Delete chunks by their IDs from the given namespace."""
        collection = self._get_collection(namespace)
        if chunk_ids:
            collection.delete(ids=chunk_ids)
        self.clear_cache()

    def search(self, query: str, namespace: str = "policies", top_k: int = 5) -> List[str]:
        """Semantic search with LRU cache. Returns list of text excerpts."""
        # Use a hashable cache key
        cache_key = (query, namespace, top_k)
        return self._search_cached(*cache_key)

    def _search_impl(self, query: str, namespace: str, top_k: int) -> List[str]:
        """Internal search — hits the vector store. Called through the LRU cache."""
        try:
            embedding = _embed_query(query)
        except Exception:
            # If embedding fails, return empty result rather than crashing
            return []

        collection = self._get_collection(namespace)
        try:
            results = collection.query(
                query_embeddings=[embedding],
                n_results=min(top_k, collection.count()),
                include=["documents"],
            )
            return results["documents"][0] if results["documents"] else []
        except Exception:
            return []

    def get_all_chunks(self, namespace: str = "policies") -> List[str]:
        """Retrieve all document texts in a namespace (used by eval scenario generator)."""
        collection = self._get_collection(namespace)
        count = collection.count()
        if count == 0:
            return []
        results = collection.get(include=["documents"], limit=count)
        return results.get("documents", [])

    def get_chunk_ids_for_source(self, source: str, namespace: str) -> List[str]:
        """Return all chunk IDs that belong to a given source file."""
        collection = self._get_collection(namespace)
        results = collection.get(
            where={"source": source},
            include=["metadatas"],
        )
        return results.get("ids", [])

    def clear_cache(self) -> None:
        """Invalidate the search LRU cache (called after ingest)."""
        self._search_cached.cache_clear()


def _make_chunk_id(source: str, chunk_index: int) -> str:
    """Stable, unique chunk ID from source path + index."""
    raw = f"{source}::{chunk_index}"
    return hashlib.sha256(raw.encode()).hexdigest()[:32]


def _embed_query(query: str) -> List[float]:
    """Embed a single query string synchronously."""
    from openai import OpenAI
    client = OpenAI()
    response = client.embeddings.create(
        model="text-embedding-3-small",
        input=[query],
    )
    return response.data[0].embedding
