import logging
from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, File, UploadFile

from app.config import get_settings
from app.deps import UserId
from app.document_ingestion import ingest_document
from app.errors import AppError, log_exception
from app.memory_manager import list_user_documents, query_memory, store_memory
from app.models import MemoryQueryRequest, MemoryStoreRequest

logger = logging.getLogger(__name__)
router = APIRouter()


def _storage[T](operation: Callable[[], T]) -> T:
    try:
        return operation()
    except Exception as exc:
        log_exception(logger, 'Vector storage operation failed', exc)
        raise AppError(503, 'Memory storage is unavailable', 'storage_unavailable') from None


# Plain `def` routes: chroma and the embedding model block.
@router.post('/memory/store')
def api_store_memory(request: MemoryStoreRequest, user_id: UserId):
    doc_id = _storage(lambda: store_memory(user_id, request.text, dict(request.metadata)))
    return {'id': doc_id, 'status': 'stored'}


@router.post('/memory/query')
def api_query_memory(request: MemoryQueryRequest, user_id: UserId):
    results = _storage(lambda: query_memory(user_id, request.query, request.k))
    return {'results': results, 'count': len(results)}


@router.get('/memory/recent')
def api_get_recent_memory(user_id: UserId):
    results = _storage(lambda: query_memory(user_id, 'goals plans', 3))
    return {'results': results, 'count': len(results)}


@router.post('/documents/upload')
def upload_document(user_id: UserId, file: Annotated[UploadFile, File()]):
    if not file.filename:
        raise AppError(400, 'No filename provided')
    max_bytes = get_settings().max_upload_bytes
    file_bytes = file.file.read(max_bytes + 1)
    if not file_bytes:
        raise AppError(400, 'Empty file')
    if len(file_bytes) > max_bytes:
        raise AppError(413, 'The file is too large', 'too_large')
    result = ingest_document(user_id, file.filename, file_bytes)
    return {
        'doc_id': result.doc_id,
        'title': result.title,
        'source': result.source,
        'chunks_added': result.chunks_added,
        'total_chars': result.total_chars,
    }


@router.get('/documents/list')
def api_list_documents(user_id: UserId):
    docs = _storage(lambda: list_user_documents(user_id))
    return {'documents': docs, 'count': len(docs)}
