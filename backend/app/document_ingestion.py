import io
import logging
import re
import uuid
from dataclasses import dataclass
from pathlib import Path

from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.config import get_settings
from app.errors import AppError, log_exception
from app.memory_manager import store_document_chunks

logger = logging.getLogger(__name__)
SUPPORTED_EXTENSIONS = {'.pdf', '.txt', '.md', '.markdown'}
CHUNK_SIZE = 512
MAX_FILENAME_LENGTH = 150
_TEXT_CONTROL_BYTES = {9, 10, 11, 12, 13, 27}
_splitter = RecursiveCharacterTextSplitter(
    chunk_size=CHUNK_SIZE,
    chunk_overlap=64,
    length_function=len,
    separators=['\n\n', '\n', '. ', ' ', ''],
    keep_separator=True,
)


@dataclass
class IngestionResult:
    doc_id: str
    title: str
    source: str
    chunks_added: int
    total_chars: int


def sanitize_filename(filename: str) -> str:
    name = re.split(r'[\\/]', filename)[-1]
    name = ''.join(c for c in name if c.isprintable() and c not in '<>:"|?*').strip().lstrip('.')
    suffix = Path(name).suffix
    if len(name) > MAX_FILENAME_LENGTH:
        name = name[: MAX_FILENAME_LENGTH - len(suffix)] + suffix
    return name


def _too_large() -> AppError:
    return AppError(413, 'The document is too large to index', 'too_large')


def _extract_text_from_pdf(file_bytes: bytes, max_chars: int) -> str:
    from pypdf import PdfReader

    if not file_bytes.startswith(b'%PDF-'):
        raise AppError(400, 'The file is not a valid PDF')
    pages = []
    total = 0
    try:
        for page in PdfReader(io.BytesIO(file_bytes)).pages:
            text = page.extract_text()
            if text:
                pages.append(text.strip())
                total += len(pages[-1])
            if total > max_chars:
                break
    except Exception as exc:
        log_exception(logger, 'PDF extraction failed', exc)
        raise AppError(400, 'The PDF is corrupt or unreadable') from None
    return '\n\n'.join(pages)


def _extract_text_from_txt(file_bytes: bytes) -> str:
    control = sum(1 for b in file_bytes if b < 32 and b not in _TEXT_CONTROL_BYTES)
    if b'\x00' in file_bytes or control > len(file_bytes) * 0.05:
        raise AppError(400, 'The file looks binary, not text')
    try:
        return file_bytes.decode('utf-8')
    except UnicodeDecodeError:
        return file_bytes.decode('latin-1')


def ingest_document(user_id: str, filename: str, file_bytes: bytes) -> IngestionResult:
    filename = sanitize_filename(filename)
    ext = Path(filename).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise AppError(400, f'Unsupported file format. Supported: {", ".join(sorted(SUPPORTED_EXTENSIONS))}')
    max_chunks = get_settings().max_document_chunks
    max_chars = max_chunks * CHUNK_SIZE
    is_pdf = ext == '.pdf'
    raw_text = _extract_text_from_pdf(file_bytes, max_chars) if is_pdf else _extract_text_from_txt(file_bytes)
    if not raw_text.strip():
        raise AppError(400, 'No text content could be extracted from the file')
    if len(raw_text) > max_chars:
        raise _too_large()
    text_chunks = _splitter.split_text(raw_text)
    if len(text_chunks) > max_chunks:
        raise _too_large()
    doc_id = f'doc_{uuid.uuid4().hex[:12]}'
    title = Path(filename).stem
    logger.info('Ingesting %s for user=%s (%d chars)', doc_id, user_id, len(raw_text))
    chunks = []
    for idx, chunk_text in enumerate(text_chunks):
        chunks.append(
            {
                'text': chunk_text,
                'metadata': {
                    'doc_id': doc_id,
                    'title': title,
                    'source': filename,
                    'chunk_index': idx,
                    'total_chunks': len(text_chunks),
                    'type': 'document',
                },
            }
        )
    try:
        stored = store_document_chunks(user_id, chunks)
    except Exception as exc:
        log_exception(logger, 'Document storage failed', exc)
        raise AppError(503, 'Document storage is unavailable', 'storage_unavailable') from None
    logger.info('Ingestion complete: doc_id=%s chunks=%d', doc_id, stored)
    return IngestionResult(
        doc_id=doc_id, title=title, source=filename, chunks_added=stored, total_chars=len(raw_text)
    )
