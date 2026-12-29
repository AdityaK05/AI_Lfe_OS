import re
from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    groq_api_key: str = ''
    ollama_base_url: str = 'http://localhost:11434'
    default_model: str = 'groq/llama-3.3-70b-versatile'
    cors_origins: str = 'http://localhost:3000'
    memory_window: int = 10
    chroma_persist_dir: str = './data/chromadb'
    embedding_model: str = 'all-MiniLM-L6-v2'
    cors_origin_regex: str = ''
    clerk_pem_public_key: str = ''
    auth_dev_mode: bool = False
    clerk_authorized_parties: str = ''
    integrations_owner_id: str = ''
    rag_enabled: bool = True
    database_url: str = 'sqlite:///./data/life_os.db'
    rate_limit_window_seconds: int = Field(default=60, ge=1)
    rate_limit_default: int = Field(default=120, ge=1)
    rate_limit_llm: int = Field(default=20, ge=1)
    rate_limit_upload: int = Field(default=10, ge=1)
    max_json_bytes: int = Field(default=1024 * 1024, ge=1024)
    max_upload_bytes: int = Field(default=10 * 1024 * 1024, ge=1024)
    max_document_chunks: int = Field(default=5000, ge=1)
    model_config = {'env_file': '.env', 'env_file_encoding': 'utf-8', 'extra': 'ignore'}

    @field_validator('cors_origins')
    @classmethod
    def _no_wildcard_origin(cls, value: str) -> str:
        if '*' in value:
            raise ValueError("CORS_ORIGINS must list explicit origins; '*' is not allowed")
        return value

    @field_validator('cors_origin_regex')
    @classmethod
    def _anchored_origin_regex(cls, value: str) -> str:
        if not value:
            return value
        if not (value.startswith('^') and value.endswith('$')):
            raise ValueError('CORS_ORIGIN_REGEX must be anchored with ^ and $')
        if re.fullmatch(value, 'https://untrusted.invalid'):
            raise ValueError('CORS_ORIGIN_REGEX matches arbitrary origins')
        return value

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip().rstrip('/') for o in self.cors_origins.split(',') if o.strip()]

    @property
    def authorized_parties(self) -> list[str]:
        return [p.strip() for p in self.clerk_authorized_parties.split(',') if p.strip()]

    def integrations_allowed(self, user_id: str) -> bool:
        # The dev bypass only applies to the keyless dev user, never to real token holders.
        if self.auth_dev_mode and not self.clerk_pem_public_key.strip():
            return True
        return bool(self.integrations_owner_id) and user_id == self.integrations_owner_id

    @property
    def has_groq_key(self) -> bool:
        return bool(self.groq_api_key and self.groq_api_key != 'gsk_your_key_here')

@lru_cache
def get_settings() -> Settings:
    return Settings()
