import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from dotenv import load_dotenv


def _expand_path(path: str) -> str:
    if path.startswith("~"):
        return str(Path(path).expanduser())
    return path


@dataclass
class Config:
    vault_path: str = ""
    db_path: str = "~/.vault-agent/vault.db"
    embedding_provider: str = "bge-m3"  # "bge-m3" | "openai" | "auto"
    llm_local_model: str = "qwen2.5:3b"
    llm_cloud_model: str = "deepseek/deepseek-chat"
    openai_api_key: str = ""
    openai_base_url: str = ""
    deepseek_api_key: str = ""
    ollama_base_url: str = "http://localhost:11434"
    server_host: str = "127.0.0.1"
    server_port: int = 8765
    # Phase 2
    graph_depth: int = 3
    graph_weight: float = 0.25
    fts_weight: float = 0.35
    vector_weight: float = 0.40
    context_max_tokens: int = 4096
    context_dedup_threshold: float = 0.85
    context_answer_reserve: int = 1024
    drafts_dir: str = ".ai/drafts"
    log_dir: str = "~/.vault-agent/logs"
    log_level: str = "info"  # "info" | "debug"
    embedder_idle_timeout: int = 300  # seconds before unloading idle model


def load_config(
    env_file: str = ".env",
    cli_overrides: dict | None = None,
) -> Config:
    """Load config from .env file, with optional CLI overrides.

    cli_overrides is a dict of field_name -> value_or_None.
    If value is not None, it overrides the env value.
    Env values take precedence over existing environment variables.
    """
    if os.path.exists(env_file):
        load_dotenv(env_file, override=True)

    env_map: dict[str, Any] = {
        "vault_path": os.getenv("VAULT_PATH", ""),
        "db_path": os.getenv("DB_PATH", "~/.vault-agent/vault.db"),
        "embedding_provider": os.getenv("EMBEDDING_PROVIDER", "bge-m3"),
        "llm_local_model": os.getenv("LLM_LOCAL_MODEL", "qwen2.5:3b"),
        "llm_cloud_model": os.getenv("LLM_CLOUD_MODEL", "deepseek/deepseek-chat"),
        "openai_api_key": os.getenv("OPENAI_API_KEY", ""),
        "openai_base_url": os.getenv("OPENAI_BASE_URL", ""),
        "deepseek_api_key": os.getenv("DEEPSEEK_API_KEY", ""),
        "ollama_base_url": os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"),
        "server_host": os.getenv("SERVER_HOST", "127.0.0.1"),
        "server_port": int(os.getenv("SERVER_PORT", "8765")),
        "graph_depth": int(os.getenv("GRAPH_DEPTH", "3")),
        "graph_weight": float(os.getenv("GRAPH_WEIGHT", "0.25")),
        "fts_weight": float(os.getenv("FTS_WEIGHT", "0.35")),
        "vector_weight": float(os.getenv("VECTOR_WEIGHT", "0.40")),
        "context_max_tokens": int(os.getenv("CONTEXT_MAX_TOKENS", "4096")),
        "context_dedup_threshold": float(
            os.getenv("CONTEXT_DEDUP_THRESHOLD", "0.85")
        ),
        "context_answer_reserve": int(os.getenv("CONTEXT_ANSWER_RESERVE", "1024")),
        "drafts_dir": os.getenv("DRAFTS_DIR", ".ai/drafts"),
        "log_dir": os.getenv("LOG_DIR", "~/.vault-agent/logs"),
        "log_level": os.getenv("LOG_LEVEL", "info"),
        "embedder_idle_timeout": int(
            os.getenv("EMBEDDER_IDLE_TIMEOUT", "300")
        ),
    }

    if cli_overrides:
        for key, value in cli_overrides.items():
            if value is not None and key in env_map:
                env_map[key] = value

    env_map["db_path"] = _expand_path(env_map["db_path"])
    env_map["vault_path"] = _expand_path(env_map["vault_path"])
    return Config(**env_map)
