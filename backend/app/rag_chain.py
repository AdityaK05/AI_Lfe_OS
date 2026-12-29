import asyncio
import logging
from collections.abc import AsyncIterator

from langchain_core.messages import SystemMessage

from app.chain import UNTRUSTED_CONTENT_RULE, stream_chat, to_langchain_messages, trim_history
from app.errors import log_exception
from app.llm_router import LLMRouter
from app.memory_manager import get_embeddings, query_memory
from app.models import Message

logger = logging.getLogger(__name__)
RAG_SYSTEM_PROMPT = (
    'You are Nova — an advanced personal AI operating system.\n\n'
    "You have access to the user's personal knowledge base. Below is relevant context\n"
    'retrieved from their documents and past conversations. Use this context to provide\n'
    'informed, personalized responses.\n\n'
    'RETRIEVED CONTEXT:\n{context}\n\n'
    'INSTRUCTIONS:\n'
    "- Use the retrieved context when it is relevant to the user's question.\n"
    '- If the context does not contain the answer, say so and answer from general knowledge.\n'
    '- Always cite the source document when using retrieved information.\n'
    "- Do NOT fabricate information that isn't in the context or your training data.\n"
    '- Use markdown formatting for structured responses.\n'
    '- Be direct and actionable.'
)

def _mmr_rerank(query_embedding: list[float], results: list[dict], k: int=5, lambda_mult: float=0.7) -> list[dict]:
    if len(results) <= k:
        return results
    import numpy as np
    query_vec = np.array(query_embedding)
    doc_vecs = []
    for r in results:
        if 'embedding' in r:
            doc_vecs.append(np.array(r['embedding']))
        else:
            doc_vecs.append(query_vec)
    selected: list[int] = []
    remaining = list(range(len(results)))
    for _ in range(min(k, len(results))):
        best_idx = None
        best_score = -float('inf')
        for idx in remaining:
            relevance = 1 - results[idx].get('distance', 0.5)
            max_sim = 0.0
            for sel_idx in selected:
                sim = 1 - abs(results[idx].get('distance', 0.5) - results[sel_idx].get('distance', 0.5))
                max_sim = max(max_sim, sim)
            score = lambda_mult * relevance - (1 - lambda_mult) * max_sim
            if score > best_score:
                best_score = score
                best_idx = idx
        if best_idx is not None:
            selected.append(best_idx)
            remaining.remove(best_idx)
    return [results[i] for i in selected]

def _build_context(chunks: list[dict]) -> str:
    if not chunks:
        return '(No relevant documents found in your knowledge base.)'
    parts = []
    for i, chunk in enumerate(chunks, 1):
        source = chunk.get('metadata', {}).get('source', 'unknown')
        title = chunk.get('metadata', {}).get('title', 'Untitled')
        text = chunk.get('text', '')
        parts.append(f'[{i}] Source: {title} ({source})\n{text}')
    return '\n\n---\n\n'.join(parts)

def retrieve_context(user_id: str, query: str, k: int=5) -> list[dict]:
    memory_hits = query_memory(user_id, query, k=k * 2, namespace='memory')
    doc_hits = query_memory(user_id, query, k=k * 2, namespace='documents')
    all_hits = memory_hits + doc_hits
    if not all_hits:
        return []
    embeddings = get_embeddings()
    query_embedding = embeddings.embed_query(query)
    return _mmr_rerank(query_embedding, all_hits, k=k)

async def stream_rag_chat(
    messages: list[Message], model_name: str, user_id: str, router: LLMRouter
) -> AsyncIterator[str]:
    history = trim_history(messages)
    last_user_msg = next((m.content for m in reversed(history) if m.role == 'user'), '')
    chunks = None
    if last_user_msg:
        try:
            chunks = await asyncio.to_thread(retrieve_context, user_id, last_user_msg, 5)
        except Exception as exc:
            log_exception(logger, 'RAG retrieval failed, using plain chat', exc)
    if chunks is None:
        async for token in stream_chat(history, model_name, router):
            yield token
        return
    logger.info('RAG context: %d chunks retrieved for user=%s', len(chunks), user_id)
    # str.format does not re-scan substituted values, so braces in documents are safe.
    system_prompt = RAG_SYSTEM_PROMPT.format(context=_build_context(chunks)) + '\n\n' + UNTRUSTED_CONTENT_RULE
    lc_messages = [SystemMessage(content=system_prompt), *to_langchain_messages(history)]
    async for token in router.stream_with_fallback(model_name, lc_messages):
        yield token
