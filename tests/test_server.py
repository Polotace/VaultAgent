"""Integration tests for the HTTP API using Starlette TestClient."""
import json
import tempfile
import os
from unittest.mock import patch, MagicMock, AsyncMock
import numpy as np
import pytest
from starlette.testclient import TestClient
from vaultagent.server import create_app
from vaultagent.storage.schema import init_db


class FakeEmbedder:
    def encode(self, texts: list[str]) -> np.ndarray:
        return np.array([[0.0] * 1024] * len(texts), dtype=np.float32)

    def encode_single(self, text: str) -> np.ndarray:
        return np.array([0.0] * 1024, dtype=np.float32)

    @property
    def dim(self) -> int:
        return 1024

    @property
    def model_name(self) -> str:
        return "fake"


@pytest.fixture
def vault_dir():
    d = tempfile.mkdtemp()
    with open(os.path.join(d, "hello.md"), "w", encoding="utf-8") as f:
        f.write("""---
tags: [test]
---

# Hello World

This is a test note.

## Section

More content here.
""")
    yield d
    import shutil
    shutil.rmtree(d, ignore_errors=True)


def _make_config(vault_path: str):
    from vaultagent.config import Config
    db_path = os.path.join(tempfile.mkdtemp(), "test.db")
    return Config(
        vault_path=vault_path,
        db_path=db_path,
        embedding_provider="openai",
        openai_api_key="sk-placeholder",
    )


@pytest.fixture
def app(vault_dir):
    """Create app with mocked embedder for all tests."""
    config = _make_config(vault_dir)
    with patch("vaultagent.server.create_embedder", return_value=FakeEmbedder()):
        with patch("vaultagent.embedder.create_embedder", return_value=FakeEmbedder()):
            app = create_app(config)
            yield app


def test_health_endpoint(app):
    with TestClient(app) as client:
        resp = client.get("/health")
        assert resp.status_code == 200
        assert resp.json() == {"status": "ok"}


def test_vault_stats(app):
    with TestClient(app) as client:
        resp = client.get("/vault/stats")
        assert resp.status_code == 200
        data = resp.json()
        assert "notes" in data
        assert "chunks" in data


def test_reindex(app):
    with TestClient(app) as client:
        resp = client.post("/reindex")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"


def test_reindex_full(app):
    with TestClient(app) as client:
        resp = client.post("/reindex?full=true")
        assert resp.status_code == 200
        assert resp.json()["full"] is True


def test_draft_not_found(app):
    with TestClient(app) as client:
        resp = client.post("/draft/nonexistent")
        assert resp.status_code == 404


def test_list_drafts(app):
    with TestClient(app) as client:
        resp = client.get("/drafts")
        assert resp.status_code == 200
        assert "drafts" in resp.json()


def test_runs_endpoint_empty(app):
    """GET /runs returns empty list when no runs recorded."""
    with TestClient(app) as client:
        resp = client.get("/runs?limit=5")
        assert resp.status_code == 200
        data = resp.json()
        assert "runs" in data
        assert data["runs"] == []


def test_run_detail_not_found(app):
    """GET /runs/nonexistent returns 404."""
    with TestClient(app) as client:
        resp = client.get("/runs/nonexistent")
        assert resp.status_code == 404

