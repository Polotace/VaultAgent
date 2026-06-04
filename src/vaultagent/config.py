import os
from dataclasses import dataclass
from dotenv import load_dotenv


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


def load_config(
    env_file: str = ".env",
    cli_overrides: dict | None = None,
) -> Config:
    """Load config from .env file, with optional CLI overrides.

    cli_overrides is a dict of field_name -> value_or_None.
    If value is not None, it overrides the env value.
    """
    if os.path.exists(env_file):
        load_dotenv(env_file, override=True)

    env_map = {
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
    }

    if cli_overrides:
        for key, value in cli_overrides.items():
            if value is not None and key in env_map:
                env_map[key] = value

    return Config(**env_map)
