import hashlib
import logging
import re
import threading
import time
import uuid
from collections.abc import Callable
from functools import lru_cache
from typing import Any

import chromadb
from chromadb.config import Settings as ChromaSettings
from langchain_huggingface import HuggingFaceEmbeddings

from app.config import get_settings

logger = logging.getLogger(__name__)
_VALID_NAME = re.compile(r'[a-zA-Z0-9][a-zA-Z0-9._-]*[a-zA-Z0-9]')
_LEGACY_ID_LENGTH = 40


class _Singleton[T]:
    """`lru_cache` alone lets concurrent first calls run the factory twice, which breaks Chroma."""

    def __init__(self, factory: Callable[[], T]):
        self._cached = lru_cache(maxsize=1)(factory)
        self._lock = threading.Lock()

    def __call__(self) -> T:
        with self._lock:
            return self._cached()

    def cache_clear(self) -> None:
        self._cached.cache_clear()


def _load_embeddings() -> HuggingFaceEmbeddings:
    settings = get_settings()
    logger.info('Loading embedding model: %s', settings.embedding_model)
    return HuggingFaceEmbeddings(
        model_name=settings.embedding_model,
        model_kwargs={'device': 'cpu'},
        encode_kwargs={'normalize_embeddings': True},
    )


def _create_chroma_client() -> Any:
    settings = get_settings()
    logger.info('Initializing ChromaDB at: %s', settings.chroma_persist_dir)
    return chromadb.PersistentClient(
        path=settings.chroma_persist_dir, settings=ChromaSettings(anonymized_telemetry=False)
    )


get_embeddings = _Singleton(_load_embeddings)
get_chroma_client = _Singleton(_create_chroma_client)


def _collection_name(user_id: str, namespace: str = 'memory') -> str:
    legacy = f'{namespace}_{user_id.replace("-", "_")}'
    if len(user_id) <= _LEGACY_ID_LENGTH and _VALID_NAME.fullmatch(legacy) and '..' not in legacy:
        return legacy
    # The dot prefix cannot collide with a legacy `namespace_...` name.
    return f'{namespace}.h.{hashlib.sha256(user_id.encode()).hexdigest()[:32]}'


def _get_collection(user_id: str, namespace: str = 'memory'):
    client = get_chroma_client()
    name = _collection_name(user_id, namespace)
    return client.get_or_create_collection(name=name, metadata={'hnsw:space': 'cosine'})


def store_memory(user_id: str, text: str, metadata: dict | None = None) -> str:
    collection = _get_collection(user_id, 'memory')
    embeddings = get_embeddings()
    doc_id = f'mem_{uuid.uuid4().hex[:12]}'
    embedding = embeddings.embed_query(text)
    meta = {'type': 'memory', 'timestamp': time.time(), **(metadata or {})}
    collection.add(ids=[doc_id], embeddings=[embedding], documents=[text], metadatas=[meta])
    logger.info('Stored memory %s for user=%s (%d chars)', doc_id, user_id, len(text))
    return doc_id


def query_memory(user_id: str, query: str, k: int = 5, namespace: str = 'memory') -> list[dict]:
    collection = _get_collection(user_id, namespace)
    if collection.count() == 0:
        return []
    query_embedding = get_embeddings().embed_query(query)
    results = collection.query(
        query_embeddings=[query_embedding],
        n_results=min(k, collection.count()),
        include=['documents', 'metadatas', 'distances'],
    )
    hits = []
    for i in range(len(results['ids'][0])):
        hits.append(
            {
                'id': results['ids'][0][i],
                'text': results['documents'][0][i],
                'metadata': results['metadatas'][0][i],
                'distance': results['distances'][0][i],
            }
        )
    logger.info('Memory query for user=%s returned %d results', user_id, len(hits))
    return hits


def store_document_chunks(user_id: str, chunks: list[dict]) -> int:
    collection = _get_collection(user_id, 'documents')
    embeddings = get_embeddings()
    ids = [f'doc_{uuid.uuid4().hex[:12]}' for _ in chunks]
    texts = [c['text'] for c in chunks]
    metas = [c['metadata'] for c in chunks]
    embeds = embeddings.embed_documents(texts)
    collection.add(ids=ids, embeddings=embeds, documents=texts, metadatas=metas)
    logger.info('Stored %d document chunks for user=%s', len(chunks), user_id)
    return len(chunks)


def list_user_documents(user_id: str) -> list[dict]:
    collection = _get_collection(user_id, 'documents')
    if collection.count() == 0:
        return []
    all_meta = collection.get(include=['metadatas'])
    seen: dict[str, dict] = {}
    for meta in all_meta['metadatas']:
        doc_id = meta.get('doc_id', 'unknown')
        if doc_id not in seen:
            seen[doc_id] = {
                'doc_id': doc_id,
                'title': meta.get('title', 'Untitled'),
                'source': meta.get('source', 'unknown'),
                'chunks': 0,
            }
        seen[doc_id]['chunks'] += 1
    return list(seen.values())
