import os
import tempfile
from vaultagent.config import Config, load_config


def _write_env(content: str) -> str:
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".env", mode="w", encoding="utf-8")
    tmp.write(content)
    tmp.close()
    return tmp.name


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
            assert cfg.server_port == 8000  # not overridden, fallback to env
        finally:
            os.unlink(env_path)
