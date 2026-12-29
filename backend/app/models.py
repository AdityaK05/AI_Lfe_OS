from enum import StrEnum
from typing import Annotated, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictFloat,
    StrictInt,
    StrictStr,
    StringConstraints,
)


class SupportedModel(StrEnum):
    GROQ_DEEPSEEK_R1 = 'groq/deepseek-r1-distill-llama-70b'
    GROQ_LLAMA3_70B = 'groq/llama-3.3-70b-versatile'
    OLLAMA_LLAMA3 = 'ollama/llama3'
    OLLAMA_MISTRAL = 'ollama/mistral'


class RequestModel(BaseModel):
    model_config = ConfigDict(extra='forbid')


class Message(RequestModel):
    role: Literal['user', 'assistant']
    content: str = Field(..., min_length=1, max_length=32_000)


def _iana_zone(value: str) -> str:
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError, OSError):
        raise ValueError('timezone must be a valid IANA time zone name') from None
    return value


TimezoneName = Annotated[str, StringConstraints(max_length=64), AfterValidator(_iana_zone)]


class ChatRequest(RequestModel):
    messages: list[Message] = Field(..., min_length=1, max_length=100)
    model: SupportedModel = SupportedModel.GROQ_LLAMA3_70B
    use_rag: bool = False
    timezone: TimezoneName | None = None


MetadataKey = Annotated[str, StringConstraints(pattern=r'^[A-Za-z0-9_.\- ]{1,64}$')]
MetadataValue = (
    Annotated[StrictStr, StringConstraints(max_length=1000)]
    | StrictBool
    | Annotated[StrictInt, Field(ge=-(2**53), le=2**53)]
    | Annotated[StrictFloat, Field(allow_inf_nan=False)]
)


class MemoryStoreRequest(RequestModel):
    text: str = Field(..., min_length=1, max_length=10_000)
    metadata: dict[MetadataKey, MetadataValue] = Field(default_factory=dict, max_length=20)


class MemoryQueryRequest(RequestModel):
    query: str = Field(..., min_length=1, max_length=2000)
    k: int = Field(default=5, ge=1, le=20)
