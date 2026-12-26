from functools import lru_cache

from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "RepoMind"
    data_dir: str = "./data"
    # "production" requires a password, sends cookies over HTTPS only and hides the API documentation.
    environment: Literal["local", "production"] = "local"
    app_password: str = ""              # empty: no login, for use on your own computer
    session_days: int = Field(default=7, ge=1, le=90)
    allowed_hosts: str = "localhost,127.0.0.1,[::1],backend"      # names under which RepoMind may be opened
    render_external_hostname: str = ""  # set by Render itself, and allowed automatically

    max_upload_size_mb: int = 100
    max_extracted_size_mb: int = 500
    max_file_size_mb: int = 20
    max_archive_files: int = 10_000

    ollama_base_url: str = "http://127.0.0.1:11434"     # not "localhost": Windows may try IPv6 first
    ollama_api_key: str = ""            # only for an Ollama behind tools/ollama_gateway.py
    llm_model: str = "qwen2.5-coder:3b"
    ollama_num_ctx: int = Field(default=8192, ge=4096)
    llm_max_output_tokens: int = 2048
    llm_timeout_seconds: float = 300.0

    max_review_chunks: int = Field(default=24, ge=0)
    max_chunks_per_file: int = Field(default=4, ge=1)
    auto_suggestions: int = Field(default=3, ge=0, le=20)

    max_code_lines: int = Field(default=400, ge=50)       # most code shown in one chat answer

    @model_validator(mode="after")
    def _safe_to_deploy(self):
        if self.environment == "production" and (len(self.app_password) < 12 or "change" in self.app_password.lower()):
            raise ValueError("ENVIRONMENT=production needs an APP_PASSWORD of at least 12 characters that is not the example value")
        return self

    @property
    def host_list(self) -> list[str]:
        return [h.strip() for h in [*self.allowed_hosts.split(","), self.render_external_hostname] if h.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
