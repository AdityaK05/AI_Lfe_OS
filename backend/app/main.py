import json
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import APIRouter, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from app.chain import stream_chat, to_langchain_messages, trim_history
from app.clerk_middleware import ClerkMiddleware
from app.config import get_settings
from app.database import init_db
from app.deps import UserId
from app.errors import get_request_id, log_exception, register_error_handlers
from app.graph import get_graph
from app.llm_router import LLMRouter, get_supported_models
from app.middleware import (
    BodyLimitMiddleware,
    QueryStringLogFilter,
    RequestContextMiddleware,
    UnhandledErrorMiddleware,
)
from app.models import ChatRequest
from app.rag_chain import stream_rag_chat
from app.rate_limit import SlidingWindowLimiter
from app.routes_actions import router as actions_router
from app.routes_integrations import router as integrations_router
from app.routes_memory import router as memory_router
from app.routes_productivity import router as productivity_router

logging.basicConfig(level=logging.INFO, format='%(asctime)s │ %(name)-20s │ %(levelname)-7s │ %(message)s')
logger = logging.getLogger(__name__)
_access_log_filter = QueryStringLogFilter()

CHAT_ERROR = 'The model is unavailable right now. Try again in a moment or choose a different model.'
CHAT_INTERRUPTED = 'The response was interrupted. Send your message again to retry.'
AGENT_ERROR = 'The agent could not finish. Try again, or choose a different model.'

core_router = APIRouter()


def _sse(payload: dict[str, Any]) -> str:
    return f'data: {json.dumps(payload)}\n\n'


def _event_stream(generator: AsyncIterator[str]) -> StreamingResponse:
    return StreamingResponse(
        generator, media_type='text/event-stream', headers={'Connection': 'keep-alive', 'X-Accel-Buffering': 'no'}
    )


async def _chat_events(payload: ChatRequest, user_id: str, request_id: str) -> AsyncIterator[str]:
    router = LLMRouter()
    model = payload.model.value
    started = False
    try:
        if payload.use_rag and get_settings().rag_enabled:
            tokens = stream_rag_chat(payload.messages, model, user_id, router)
        else:
            tokens = stream_chat(payload.messages, model, router)
        async for token in tokens:
            started = True
            yield _sse({'token': token, 'done': False})
        yield _sse({'token': '', 'done': True, 'model': router.model_used or model})
    except Exception as exc:
        log_exception(logger, f'Chat streaming failed (request_id={request_id})', exc)
        message = CHAT_INTERRUPTED if started else CHAT_ERROR
        yield _sse({'token': '', 'done': True, 'error': message, 'request_id': request_id})


async def _agent_events(payload: ChatRequest, user_id: str, request_id: str) -> AsyncIterator[str]:
    proposed: list[dict[str, Any]] = []
    announced: set[int] = set()

    def approvals() -> list[str]:
        events = []
        while proposed:
            item = proposed.pop(0)
            if item['id'] in announced:
                continue
            announced.add(item['id'])
            action = {key: item[key] for key in ('id', 'tool', 'summary', 'args', 'status')}
            events.append(_sse({'token': '', 'done': False, 'action': action}))
        return events

    model = payload.model.value
    try:
        graph = get_graph(user_id, model, proposed.append, payload.timezone or 'UTC')
        state = {'messages': to_langchain_messages(trim_history(payload.messages))}
        async for event in graph.astream_events(state, version='v2'):
            for approval in approvals():
                yield approval
            if event['event'] == 'on_chat_model_stream' and event.get('metadata', {}).get('langgraph_node') == 'agent':
                chunk = event['data']['chunk'].content
                if isinstance(chunk, str) and chunk:
                    yield _sse({'token': chunk, 'done': False})
        for approval in approvals():
            yield approval
        yield _sse({'token': '', 'done': True, 'model': model})
    except Exception as exc:
        log_exception(logger, f'Agent streaming failed (request_id={request_id})', exc)
        for approval in approvals():
            yield approval
        yield _sse({'token': '', 'done': True, 'error': AGENT_ERROR, 'request_id': request_id})


@core_router.post('/chat')
async def chat(payload: ChatRequest, user_id: UserId, request: Request):
    logger.info(
        'Chat request: model=%s user=%s rag=%s msgs=%d',
        payload.model.value,
        user_id,
        payload.use_rag,
        len(payload.messages),
    )
    return _event_stream(_chat_events(payload, user_id, get_request_id(request)))


@core_router.post('/agent/run')
async def agent_run(payload: ChatRequest, user_id: UserId, request: Request):
    logger.info('Agent run request: model=%s user=%s', payload.model.value, user_id)
    return _event_stream(_agent_events(payload, user_id, get_request_id(request)))


@core_router.get('/models')
async def list_models():
    return {'models': get_supported_models()}


@core_router.get('/health')
async def health():
    return {
        'status': 'ok',
        'service': 'ai-life-os-core',
        'version': '0.2.0',
        'groq_configured': get_settings().has_groq_key,
        'modules': ['core-intelligence', 'long-term-memory'],
    }


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    public_routes = {'/health', '/models'}
    if settings.auth_dev_mode:
        public_routes |= {'/docs', '/openapi.json'}
    app = FastAPI(
        title='AI Life OS — Core Intelligence',
        description='Streaming conversational AI with smart LLM routing and RAG',
        version='0.2.0',
        lifespan=lifespan,
        docs_url='/docs' if settings.auth_dev_mode else None,
        openapi_url='/openapi.json' if settings.auth_dev_mode else None,
        redoc_url=None,
    )
    register_error_handlers(app)
    limiter = SlidingWindowLimiter(
        settings.rate_limit_window_seconds,
        {
            'default': settings.rate_limit_default,
            'llm': settings.rate_limit_llm,
            'upload': settings.rate_limit_upload,
        },
    )
    # Added innermost first: request context > CORS > error guard > auth and rate limit > body limit.
    app.add_middleware(
        BodyLimitMiddleware,
        max_json_bytes=settings.max_json_bytes,
        max_upload_bytes=settings.max_upload_bytes,
    )
    app.add_middleware(ClerkMiddleware, settings=settings, limiter=limiter, public_routes=public_routes)
    app.add_middleware(UnhandledErrorMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_origin_regex=settings.cors_origin_regex or None,
        allow_credentials=True,
        allow_methods=['GET', 'POST', 'PUT', 'DELETE', 'OPTIONS'],
        allow_headers=['Authorization', 'Content-Type'],
        expose_headers=['X-Request-ID', 'Retry-After'],
    )
    # Outside CORS only to stamp preflight responses too; it never produces a response itself.
    app.add_middleware(RequestContextMiddleware)
    for router in (core_router, memory_router, productivity_router, actions_router, integrations_router):
        app.include_router(router)
    logging.getLogger('uvicorn.access').addFilter(_access_log_filter)
    return app


app = create_app()
