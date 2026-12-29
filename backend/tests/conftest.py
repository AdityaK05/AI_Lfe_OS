import hashlib
import json
import os
import time
from collections.abc import Callable, Iterator
from typing import Any

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AIMessageChunk, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatGenerationChunk, ChatResult

from app import memory_manager, rag_chain
from app.config import Settings, get_settings
from app.llm_router import LLMRouter
from app.main import create_app

# A developer's backend/.env must never influence the tests.
Settings.model_config['env_file'] = None

PRIVATE_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
PUBLIC_PEM = (
    PRIVATE_KEY.public_key()
    .public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    .decode()
)
OWNER = 'user_owner'


def make_token(sub: str | None = 'user_a', key: Any = PRIVATE_KEY, algorithm: str = 'RS256', **claims: Any) -> str:
    payload: dict[str, Any] = {'exp': time.time() + 300, **claims}
    if sub is not None:
        payload['sub'] = sub
    return jwt.encode({k: v for k, v in payload.items() if v is not None}, key, algorithm=algorithm)


def auth(sub: str = 'user_a') -> dict[str, str]:
    return {'Authorization': f'Bearer {make_token(sub)}'}


A = auth('user_a')
B = auth('user_b')
OWNER_AUTH = auth(OWNER)


def sse_events(text: str) -> list[dict[str, Any]]:
    return [json.loads(line[6:]) for line in text.split('\n\n') if line.startswith('data: ')]


class FakeEmbeddings:
    def embed_query(self, text: str) -> list[float]:
        return [b / 255 + 0.01 for b in hashlib.sha256(text.encode()).digest()[:8]]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self.embed_query(t) for t in texts]


class FakeChatModel(BaseChatModel):
    """Replays scripted replies and records every prompt it receives."""

    replies: list[AIMessage] = []
    calls: list[list[BaseMessage]] = []
    tool_names: list[str] = []

    @property
    def _llm_type(self) -> str:
        return 'fake'

    def bind_tools(self, tools: Any, **kwargs: Any) -> Any:
        self.tool_names[:] = [t.name for t in tools]
        return self

    def _next(self, messages: list[BaseMessage]) -> AIMessage:
        self.calls.append(list(messages))
        return self.replies.pop(0) if self.replies else AIMessage(content='ok')

    def _generate(self, messages: list[BaseMessage], stop: Any = None, run_manager: Any = None, **kw: Any):
        return ChatResult(generations=[ChatGeneration(message=self._next(messages))])

    def _stream(self, messages: list[BaseMessage], stop: Any = None, run_manager: Any = None, **kw: Any):
        reply = self._next(messages)
        chunks = [
            {'name': c['name'], 'args': json.dumps(c['args']), 'id': c['id'], 'index': i}
            for i, c in enumerate(reply.tool_calls)
        ]
        chunk = ChatGenerationChunk(message=AIMessageChunk(content=reply.content, tool_call_chunks=chunks))
        if run_manager:
            run_manager.on_llm_new_token(str(reply.content), chunk=chunk)
        yield chunk


@pytest.fixture(autouse=True)
def isolated_env(tmp_path, monkeypatch) -> Iterator[None]:
    for name in list(os.environ):
        if name.startswith(('GOOGLE_', 'NOTION_', 'GROQ_', 'CLERK_')) or name.lower() in Settings.model_fields:
            monkeypatch.delenv(name)
    monkeypatch.setenv('CLERK_PEM_PUBLIC_KEY', PUBLIC_PEM)
    monkeypatch.setenv('INTEGRATIONS_OWNER_ID', OWNER)
    monkeypatch.setenv('DATABASE_URL', f'sqlite:///{(tmp_path / "test.db").as_posix()}')
    monkeypatch.setenv('CHROMA_PERSIST_DIR', str(tmp_path / 'chroma'))
    for name in ('RATE_LIMIT_DEFAULT', 'RATE_LIMIT_LLM', 'RATE_LIMIT_UPLOAD'):
        monkeypatch.setenv(name, '10000')
    fake = FakeEmbeddings()
    monkeypatch.setattr(memory_manager, 'get_embeddings', lambda: fake)
    monkeypatch.setattr(rag_chain, 'get_embeddings', lambda: fake)
    get_settings.cache_clear()
    chroma_client = memory_manager.get_chroma_client
    chroma_client.cache_clear()
    yield
    get_settings.cache_clear()
    chroma_client.cache_clear()


ClientFactory = Callable[..., TestClient]


@pytest.fixture
def make_client(monkeypatch) -> Iterator[ClientFactory]:
    clients: list[TestClient] = []

    def factory(**env: str) -> TestClient:
        for name, value in env.items():
            monkeypatch.setenv(name, value)
        get_settings.cache_clear()
        client = TestClient(create_app(), raise_server_exceptions=False)
        client.__enter__()
        clients.append(client)
        return client

    yield factory
    for client in clients:
        client.__exit__(None, None, None)


@pytest.fixture
def client(make_client: ClientFactory) -> TestClient:
    return make_client()


@pytest.fixture
def llm(monkeypatch) -> FakeChatModel:
    model = FakeChatModel(replies=[], calls=[], tool_names=[])
    requested: list[str] = []

    def get_llm(self: LLMRouter, model_name: str) -> BaseChatModel:
        requested.append(model_name)
        return model

    monkeypatch.setattr(LLMRouter, 'get_llm', get_llm)
    object.__setattr__(model, 'requested', requested)
    return model
