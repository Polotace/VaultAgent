import os
import tempfile
import logging
from vaultagent.config import Config
from vaultagent.logging_config import setup_logging, get_logger, ROOT_LOGGER


def _cleanup_logger(logger):
    """Close and remove all handlers so Windows can clean up temp files."""
    for handler in list(logger.handlers):
        handler.close()
        logger.removeHandler(handler)


def test_config_has_log_fields():
    cfg = Config()
    assert cfg.log_dir == "~/.vault-agent/logs"
    assert cfg.log_level == "info"


def test_load_config_reads_log_env():
    env_path = tempfile.mktemp(suffix=".env")
    with open(env_path, "w") as f:
        f.write("LOG_DIR=/tmp/test-logs\nLOG_LEVEL=debug\n")
    try:
        from vaultagent.config import load_config
        cfg = load_config(env_file=env_path)
        assert cfg.log_dir == "/tmp/test-logs"
        assert cfg.log_level == "debug"
    finally:
        os.unlink(env_path)


def test_setup_logging_creates_file_handler():
    with tempfile.TemporaryDirectory() as tmpdir:
        logger = setup_logging(tmpdir, "info")
        try:
            assert logger.level == logging.INFO
            assert any(isinstance(h, logging.handlers.RotatingFileHandler) for h in logger.handlers)
            assert any(isinstance(h, logging.StreamHandler) for h in logger.handlers)
        finally:
            _cleanup_logger(logger)


def test_setup_logging_debug_mode():
    with tempfile.TemporaryDirectory() as tmpdir:
        logger = setup_logging(tmpdir, "debug")
        try:
            assert logger.level == logging.DEBUG
        finally:
            _cleanup_logger(logger)


def test_get_logger_returns_same_logger():
    a = get_logger()
    b = get_logger()
    assert a is b
    assert a.name == ROOT_LOGGER
