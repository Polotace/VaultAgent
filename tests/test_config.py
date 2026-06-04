import os
import tempfile
import pytest
from vaultagent.config import Config, load_config


def _write_env(content: str) -> str:
    tmp = tempfile.NamedTemporaryFile(
        delete=False, suffix=".env", mode="w", encoding="utf-8"
    )
    tmp.write(content)
    tmp.close()
    return tmp.name


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    """Remove VAULT_* / DB_* / etc. from env between tests."""
    for key in list(os.environ):
        if any(
            key.startswith(prefix)
            for prefix in (
                "VAULT_", "DB_", "EMBEDDING_", "SERVER_",
                "LLM_", "OPENAI_", "DEEPSEEK_", "OLLAMA_",
                "GRAPH_", "FTS_", "VECTOR_", "CONTEXT_", "DRAFTS_",
            )
        ):
            monkeypatch.delenv(key, raising=False)


class TestConfig:
    def test_default_values(self):
        cfg = Config()
        assert cfg.vault_path == ""
        assert cfg.db_path == "~/.vault-agent/vault.db"
        assert cfg.embedding_provider == "bge-m3"
        assert cfg.llm_local_model == "qwen2.5:3b"
        assert cfg.server_host == "127.0.0.1"
        assert cfg.server_port == 8765

    def test_from_env_file(self):
        env_path = _write_env(
            "VAULT_PATH=/my/vault\n"
            "SERVER_PORT=9999\n"
            "EMBEDDING_PROVIDER=openai\n"
        )
        try:
            cfg = load_config(env_file=env_path)
            assert cfg.vault_path == "/my/vault"
            assert cfg.server_port == 9999
            assert cfg.embedding_provider == "openai"
        finally:
            os.unlink(env_path)

    def test_cli_overrides_env(self):
        env_path = _write_env(
            "VAULT_PATH=/env/vault\n"
            "SERVER_PORT=8000\n"
        )
        try:
            cli_args = {"vault_path": "/cli/vault", "server_port": None}
            cfg = load_config(env_file=env_path, cli_overrides=cli_args)
            assert cfg.vault_path == "/cli/vault"
            assert cfg.server_port == 8000  # not overridden
        finally:
            os.unlink(env_path)

    def test_db_path_expands_home(self):
        env_path = _write_env("DB_PATH=~/my-vault/vault.db\n")
        try:
            cfg = load_config(env_file=env_path)
            expected = os.path.normpath(os.path.expanduser("~/my-vault/vault.db"))
            assert os.path.normpath(cfg.db_path) == expected
        finally:
            os.unlink(env_path)
