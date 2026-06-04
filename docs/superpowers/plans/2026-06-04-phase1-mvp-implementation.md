# Phase 1 MVP Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 构建 VaultAgent HTTP API 核心闭环——监听 Vault 文件变更、分块索引到 DuckDB、支持 FTS + Vector 混合检索、LLM 生成带来源回答。

**Architecture:** 模块化单体，Starlette lifespan 统一管理启动/关闭。Watcher 攒批策略（2 小时无事件或 /ask 触发时处理队列）。Embedding 和 LLM 均本地优先 + 云端回退。

**Tech Stack:** Python 3.11+, uv, Starlette, DuckDB, watchdog, sentence-transformers (BGE-M3), LiteLLM

---

### Task 1: 项目脚手架

**Files:**
- Create: `src/vaultagent/__init__.py`
- Create: `.python-version`
- Create: `.env.example`
- Modify: `pyproject.toml`
- Delete: `main.py`（旧的 PyCharm 模板）

- [ ] **Step 1: 初始化 uv 项目和 src 目录结构**

```bash
cd D:\Desktop\VaultAgent
rm main.py
mkdir -p src/vaultagent
echo "3.11" > .python-version
```

- [ ] **Step 2: 更新 pyproject.toml**

```toml
[project]
name = "vaultagent"
version = "0.1.0"
requires-python = ">=3.11"
dependencies = [
    "watchdog>=6.0",
    "duckdb>=1.2",
    "litellm>=1.60",
    "sentence-transformers>=4.0",
    "python-dotenv>=1.0",
    "starlette>=0.46",
    "uvicorn[standard]>=0.34",
]

[dependency-groups]
dev = [
    "mypy>=1.15",
    "ruff>=0.8",
    "pytest>=8.0",
    "pytest-asyncio>=0.25",
    "httpx>=0.28",
]
```

- [ ] **Step 3: 创建 .env.example**

```env
VAULT_PATH=/path/to/obsidian/vault
DB_PATH=~/.vault-agent/vault.db
EMBEDDING_PROVIDER=bge-m3
LLM_LOCAL_MODEL=qwen2.5:3b
LLM_CLOUD_MODEL=deepseek/deepseek-chat
OPENAI_API_KEY=
OPENAI_BASE_URL=
DEEPSEEK_API_KEY=
OLLAMA_BASE_URL=http://localhost:11434
SERVER_HOST=127.0.0.1
SERVER_PORT=8765
```

- [ ] **Step 4: 创建 src/vaultagent/__init__.py**

```python
"""VaultAgent - Personal knowledge base agent for Obsidian Vault."""
```

- [ ] **Step 5: 安装依赖**

```bash
cd D:\Desktop\VaultAgent
uv sync
```

Expected: 依赖安装成功，无报错。

- [ ] **Step 6: 创建目录结构**

```bash
mkdir -p src/vaultagent/{watcher,chunker,storage,embedder,retriever,agent,models}
touch src/vaultagent/watcher/__init__.py
touch src/vaultagent/chunker/__init__.py
touch src/vaultagent/storage/__init__.py
touch src/vaultagent/embedder/__init__.py
touch src/vaultagent/retriever/__init__.py
touch src/vaultagent/agent/__init__.py
touch src/vaultagent/models/__init__.py
```

- [ ] **Step 7: Commit**

```bash
git add -A
git commit -m "feat: scaffold uv project structure with dependencies"
```

---

### Task 2: 数据模型（models/types.py）

**Files:**
- Create: `src/vaultagent/models/types.py`
- Create: `tests/test_models.py`

- [ ] **Step 1: 编写测试**

```python
# tests/test_models.py
import uuid
from datetime import datetime
from vaultagent.models.types import Note, Chunk, SearchResult, QueryRequest, QueryResponse


class TestNote:
    def test_note_creation(self):
        note = Note(
            note_id="abc123",
            path="daily/2024-01-01.md",
            title="2024-01-01",
            tags=["daily", "journal"],
            created_at=datetime(2024, 1, 1),
            updated_at=datetime(2024, 1, 2),
        )
        assert note.note_id == "abc123"
        assert note.path == "daily/2024-01-01.md"
        assert note.tags == ["daily", "journal"]

    def test_note_default_tags(self):
        note = Note(
            note_id="x", path="x", title="x",
            created_at=datetime.now(), updated_at=datetime.now(),
        )
        assert note.tags == []


class TestChunk:
    def test_chunk_creation(self):
        chunk = Chunk(
            chunk_id="c1",
            note_id="n1",
            content="Hello world",
            heading="Chapter 1",
            start_line=10,
            end_line=15,
        )
        assert chunk.content == "Hello world"
        assert chunk.heading == "Chapter 1"
        assert chunk.start_line == 10
        assert chunk.end_line == 15


class TestSearchResult:
    def test_search_result(self):
        chunk = Chunk("c1", "n1", "text", "", 0, 1)
        sr = SearchResult(chunk=chunk, score=0.85, source="both")
        assert sr.score == 0.85
        assert sr.source == "both"


class TestQueryResponse:
    def test_query_response(self):
        chunk = Chunk("c1", "n1", "text", "", 0, 1)
        sr = SearchResult(chunk=chunk, score=0.9, source="vector")
        resp = QueryResponse(
            answer="回答",
            sources=[sr],
            elapsed_ms=123.4,
        )
        assert resp.answer == "回答"
        assert len(resp.sources) == 1
```

- [ ] **Step 2: 运行测试确认失败**

```bash
uv run pytest tests/test_models.py -v
```

Expected: FAIL, module not found.

- [ ] **Step 3: 实现数据模型**

```python
# src/vaultagent/models/types.py
from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class Note:
    note_id: str
    path: str
    title: str
    tags: list[str] = field(default_factory=list)
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)


@dataclass
class Chunk:
    chunk_id: str
    note_id: str
    content: str
    heading: str = ""
    start_line: int = 0
    end_line: int = 0


@dataclass
class SearchResult:
    chunk: Chunk
    score: float
    source: str  # "fts" | "vector" | "both"


@dataclass
class QueryRequest:
    query: str
    top_k: int = 5


@dataclass
class QueryResponse:
    answer: str
    sources: list[SearchResult]
    elapsed_ms: float
```

- [ ] **Step 4: 运行测试确认通过**

```bash
uv run pytest tests/test_models.py -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/vaultagent/models/types.py tests/test_models.py
git commit -m "feat: add data models (Note, Chunk, SearchResult, QueryRequest, QueryResponse)"
```

---

### Task 3: 配置模块（config.py）

**Files:**
- Create: `src/vaultagent/config.py`
- Create: `tests/test_config.py`

- [ ] **Step 1: 编写测试**

```python
# tests/test_config.py
import os
import tempfile
from pathlib import Path
from vaultagent.config import Config, load_config


def _write_env(content: str) -> str:
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".env", mode="w")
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
```

- [ ] **Step 2: 运行测试确认失败**

```bash
uv run pytest tests/test_config.py -v
```

Expected: FAIL.

- [ ] **Step 3: 实现配置模块**

```python
# src/vaultagent/config.py
import os
from dataclasses import dataclass, field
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
        load_dotenv(env_file)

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
```

- [ ] **Step 4: 运行测试确认通过**

```bash
uv run pytest tests/test_config.py -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/vaultagent/config.py tests/test_config.py
git commit -m "feat: add config module with .env loading and CLI override"
```

---

### Task 4: 数据库 Schema（storage/schema.py）

**Files:**
- Create: `src/vaultagent/storage/schema.py`
- Create: `tests/test_schema.py`

- [ ] **Step 1: 编写测试**

```python
# tests/test_schema.py
import tempfile
import os
import duckdb
from vaultagent.storage.schema import init_db


def test_init_db_creates_tables():
    db_path = tempfile.mktemp(suffix=".db")
    try:
        init_db(db_path)
        conn = duckdb.connect(db_path)
        tables = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
        ).fetchall()
        table_names = [t[0] for t in tables]
        assert "notes" in table_names
        assert "chunks" in table_names
        assert "embeddings" in table_names
        conn.close()
    finally:
        if os.path.exists(db_path):
            os.unlink(db_path)
        if os.path.exists(db_path + ".wal"):
            os.unlink(db_path + ".wal")


def test_init_db_idempotent():
    db_path = tempfile.mktemp(suffix=".db")
    try:
        init_db(db_path)
        init_db(db_path)  # second call should not raise
    finally:
        if os.path.exists(db_path):
            os.unlink(db_path)
        if os.path.exists(db_path + ".wal"):
            os.unlink(db_path + ".wal")
```

- [ ] **Step 2: 运行测试确认失败**

```bash
uv run pytest tests/test_schema.py -v
```

Expected: FAIL.

- [ ] **Step 3: 实现 Schema**

```python
# src/vaultagent/storage/schema.py
import duckdb

DDL = """
CREATE TABLE IF NOT EXISTS notes (
    note_id   TEXT PRIMARY KEY,
    path      TEXT NOT NULL,
    title     TEXT NOT NULL,
    tags      TEXT[] DEFAULT [],
    created_at  TIMESTAMP DEFAULT now(),
    updated_at  TIMESTAMP DEFAULT now()
);

CREATE TABLE IF NOT EXISTS chunks (
    chunk_id   TEXT PRIMARY KEY,
    note_id    TEXT NOT NULL REFERENCES notes(note_id) ON DELETE CASCADE,
    content    TEXT NOT NULL,
    heading    TEXT DEFAULT '',
    start_line INTEGER NOT NULL DEFAULT 0,
    end_line   INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS embeddings (
    chunk_id TEXT PRIMARY KEY REFERENCES chunks(chunk_id) ON DELETE CASCADE,
    vector   FLOAT[1024] NOT NULL,
    model    TEXT NOT NULL DEFAULT 'bge-m3'
);
"""


def init_db(db_path: str) -> None:
    conn = duckdb.connect(db_path)
    try:
        conn.execute(DDL)
        conn.execute("INSTALL fts")
        conn.execute("LOAD fts")
        try:
            conn.execute("PRAGMA create_fts_index('chunks', 'chunk_id', 'content')")
        except Exception:
            pass  # FTS index may already exist
    finally:
        conn.close()
```

- [ ] **Step 4: 运行测试确认通过**

```bash
uv run pytest tests/test_schema.py -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/vaultagent/storage/schema.py tests/test_schema.py
git commit -m "feat: add DuckDB schema with notes, chunks, embeddings tables and FTS index"
```

---

### Task 5: ConnectionManager（storage/connection.py）

**Files:**
- Create: `src/vaultagent/storage/connection.py`
- Create: `tests/test_connection.py`

- [ ] **Step 1: 编写测试**

```python
# tests/test_connection.py
import tempfile
import os
import pytest
from vaultagent.storage.connection import ConnectionManager
from vaultagent.storage.schema import init_db


@pytest.fixture
async def conn_mgr():
    db_path = tempfile.mktemp(suffix=".db")
    init_db(db_path)
    mgr = ConnectionManager(db_path)
    yield mgr
    await mgr.close()
    if os.path.exists(db_path):
        os.unlink(db_path)
    if os.path.exists(db_path + ".wal"):
        os.unlink(db_path + ".wal")


@pytest.mark.asyncio
async def test_write_and_read(conn_mgr):
    await conn_mgr.write(lambda c: c.execute(
        "INSERT INTO notes (note_id, path, title) VALUES ('n1', '/test.md', 'Test')"
    ))
    result = await conn_mgr.read(lambda c: c.execute(
        "SELECT title FROM notes WHERE note_id = 'n1'"
    ).fetchone())
    assert result[0] == "Test"


@pytest.mark.asyncio
async def test_concurrent_reads(conn_mgr):
    await conn_mgr.write(lambda c: c.execute(
        "INSERT INTO notes (note_id, path, title) VALUES ('n2', '/test2.md', 'Test2')"
    ))
    import asyncio
    results = await asyncio.gather(
        conn_mgr.read(lambda c: c.execute("SELECT count(*) FROM notes").fetchone()),
        conn_mgr.read(lambda c: c.execute("SELECT count(*) FROM notes").fetchone()),
        conn_mgr.read(lambda c: c.execute("SELECT count(*) FROM notes").fetchone()),
    )
    for r in results:
        assert r[0] == 1
```

- [ ] **Step 2: 运行测试确认失败**

```bash
uv run pytest tests/test_connection.py -v
```

Expected: FAIL.

- [ ] **Step 3: 实现 ConnectionManager**

```python
# src/vaultagent/storage/connection.py
import asyncio
from typing import Callable, TypeVar
import duckdb

T = TypeVar("T")


class ConnectionManager:
    """DuckDB connection manager with serialized writes and concurrent reads."""

    def __init__(self, db_path: str):
        self._db_path = db_path
        self._write_lock = asyncio.Lock()

    async def write(self, fn: Callable[[duckdb.DuckDBPyConnection], T]) -> T:
        async with self._write_lock:
            conn = duckdb.connect(self._db_path)
            try:
                return fn(conn)
            finally:
                conn.close()

    async def read(self, fn: Callable[[duckdb.DuckDBPyConnection], T]) -> T:
        conn = duckdb.connect(self._db_path, read_only=True)
        try:
            return fn(conn)
        finally:
            conn.close()

    async def close(self) -> None:
        pass  # No persistent connection to close
```

- [ ] **Step 4: 运行测试确认通过**

```bash
uv run pytest tests/test_connection.py -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/vaultagent/storage/connection.py tests/test_connection.py
git commit -m "feat: add DuckDB ConnectionManager with async write serialization"
```

---

### Task 6: Chunker（chunker/parser.py）

**Files:**
- Create: `src/vaultagent/chunker/parser.py`
- Create: `tests/test_parser.py`

- [ ] **Step 1: 编写测试**

```python
# tests/test_parser.py
from vaultagent.chunker.parser import parse_markdown


def test_split_by_headings():
    text = """# Title

Content under title.

## Section 1

Section 1 content here.

### Sub 1.1

Sub section content.

## Section 2

Section 2 content.
"""
    tags, chunks = parse_markdown(text, "note-1")
    assert len(chunks) >= 3  # title block + section1 + sub + section2
    # Check heading paths
    headings = [c.heading for c in chunks]
    assert any("Title" in h for h in headings)
    assert any("Section 1" in h for h in headings)


def test_extracts_frontmatter_tags():
    text = """---
tags: [python, duckdb]
---

# My Note

Some content here.
"""
    tags, chunks = parse_markdown(text, "note-1")
    assert "python" in tags
    assert "duckdb" in tags


def test_chunk_ids_are_deterministic():
    text = "# Note\nContent here."
    _, chunks1 = parse_markdown(text, "note-1")
    _, chunks2 = parse_markdown(text, "note-1")
    assert chunks1[0].chunk_id == chunks2[0].chunk_id


def test_long_paragraph_is_split():
    text = "# Note\n" + ("word " * 3000) + "\n"
    _, chunks = parse_markdown(text, "note-1")
    # The long paragraph should be split into multiple chunks
    assert len(chunks) >= 2
```

- [ ] **Step 2: 运行测试确认失败**

```bash
uv run pytest tests/test_parser.py -v
```

Expected: FAIL.

- [ ] **Step 3: 实现 Chunker**

```python
# src/vaultagent/chunker/parser.py
import re
import uuid
import yaml
from vaultagent.models.types import Chunk

UUID_NAMESPACE = uuid.UUID("6ba7b810-9dad-11d1-80b4-00c04fd430c8")
MAX_CHUNK_CHARS = 2400  # ~800 tokens at 3 chars/token
OVERLAP_CHARS = 200


def _make_id(*parts: str) -> str:
    return str(uuid.uuid5(UUID_NAMESPACE, "|".join(parts)))


def _estimate_tokens(text: str) -> int:
    return len(text) // 3


def _split_long_text(text: str, heading: str, note_id: str,
                     chunk_idx: int) -> list[Chunk]:
    """Split long text by sentence boundaries."""
    sentences = re.split(r'(?<=[。！？.!?])\s+', text)
    chunks = []
    current = ""
    for sent in sentences:
        if len(current) + len(sent) > MAX_CHUNK_CHARS and current:
            chunk_id = _make_id(note_id, str(chunk_idx))
            chunks.append(Chunk(
                chunk_id=chunk_id, note_id=note_id,
                content=current.strip(), heading=heading,
                start_line=0, end_line=0,
            ))
            chunk_idx += 1
            current = current[-OVERLAP_CHARS:] + sent if current[-OVERLAP_CHARS:] else sent
        else:
            current += sent
    if current.strip():
        chunk_id = _make_id(note_id, str(chunk_idx))
        chunks.append(Chunk(
            chunk_id=chunk_id, note_id=note_id,
            content=current.strip(), heading=heading,
            start_line=0, end_line=0,
        ))
    return chunks


def _extract_frontmatter(text: str) -> tuple[dict, str]:
    """Extract YAML frontmatter. Returns (frontmatter_dict, remaining_text)."""
    if not text.startswith("---"):
        return {}, text
    end = text.find("---", 3)
    if end == -1:
        return {}, text
    try:
        fm = yaml.safe_load(text[3:end])
    except yaml.YAMLError:
        fm = {}
    return fm or {}, text[end + 3:]


def parse_markdown(text: str, note_id: str) -> tuple[list[str], list[Chunk]]:
    fm, body = _extract_frontmatter(text)
    tags = fm.get("tags", [])
    if isinstance(tags, str):
        tags = [t.strip() for t in tags.strip("[]").split(",")]

    # Split by headings
    sections = re.split(r'^(#{1,6}\s+.+)$', body, flags=re.MULTILINE)
    chunks = []
    chunk_idx = 0
    heading_stack: list[str] = []

    for i, part in enumerate(sections):
        part = part.strip()
        if not part:
            continue
        if re.match(r'^#{1,6}\s+', part):
            level = len(re.match(r'^(#+)', part).group(1))
            title = part.lstrip("#").strip()
            heading_stack = heading_stack[:level - 1] + [title]
        else:
            heading_path = " > ".join(heading_stack) if heading_stack else ""
            sub_chunks = _split_long_text(part, heading_path, note_id, chunk_idx)
            chunks.extend(sub_chunks)
            chunk_idx += len(sub_chunks)

    if not chunks:
        heading_path = " > ".join(heading_stack) if heading_stack else ""
        chunk_id = _make_id(note_id, "0")
        chunks = [Chunk(
            chunk_id=chunk_id, note_id=note_id,
            content=body.strip() or text.strip(), heading=heading_path,
            start_line=0, end_line=0,
        )]

    return tags, chunks
```

- [ ] **Step 4: 运行测试确认通过**

```bash
uv run pytest tests/test_parser.py -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/vaultagent/chunker/parser.py tests/test_parser.py
git commit -m "feat: add Markdown chunker with heading-based splitting and frontmatter parsing"
```

---

### Task 7: Embedder 接口 + BGE-M3 实现（embedder/）

**Files:**
- Create: `src/vaultagent/embedder/base.py`
- Create: `src/vaultagent/embedder/bge_m3.py`

- [ ] **Step 1: 编写 Embedder 抽象接口**

```python
# src/vaultagent/embedder/base.py
from abc import ABC, abstractmethod
import numpy as np


class Embedder(ABC):
    @abstractmethod
    def encode(self, texts: list[str]) -> np.ndarray:
        """Encode texts to embeddings. Returns (n, dim) array."""
        ...

    @property
    @abstractmethod
    def dim(self) -> int:
        ...

    @property
    @abstractmethod
    def model_name(self) -> str:
        ...

    def encode_single(self, text: str) -> np.ndarray:
        return self.encode([text])[0]
```

- [ ] **Step 2: 实现 BgeM3Embedder**

```python
# src/vaultagent/embedder/bge_m3.py
import numpy as np
from sentence_transformers import SentenceTransformer
from vaultagent.embedder.base import Embedder


class BgeM3Embedder(Embedder):
    _instance: "BgeM3Embedder | None" = None

    def __init__(self, model_name: str = "BAAI/bge-m3"):
        self._model = SentenceTransformer(model_name)

    @classmethod
    def get_instance(cls) -> "BgeM3Embedder":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def encode(self, texts: list[str]) -> np.ndarray:
        return self._model.encode(
            texts, normalize_embeddings=True, show_progress_bar=False
        )

    @property
    def dim(self) -> int:
        return 1024

    @property
    def model_name(self) -> str:
        return "bge-m3"
```

- [ ] **Step 3: 创建 embedder/__init__.py**

```python
# src/vaultagent/embedder/__init__.py
```

- [ ] **Step 4: Commit**

```bash
git add src/vaultagent/embedder/
git commit -m "feat: add Embedder interface and BGE-M3 implementation"
```

---

### Task 8: OpenAI Embedder 回退（embedder/openai.py）

**Files:**
- Create: `src/vaultagent/embedder/openai.py`

- [ ] **Step 1: 实现 OpenAIEmbedder**

```python
# src/vaultagent/embedder/openai.py
import numpy as np
from openai import OpenAI
from vaultagent.embedder.base import Embedder


class OpenAIEmbedder(Embedder):
    def __init__(self, api_key: str, base_url: str = "",
                 model: str = "text-embedding-3-small"):
        self._client = OpenAI(api_key=api_key, base_url=base_url or None)
        self._model = model

    def encode(self, texts: list[str]) -> np.ndarray:
        # Process in batches of 100
        batch_size = 100
        all_embeddings = []
        for i in range(0, len(texts), batch_size):
            batch = texts[i:i + batch_size]
            resp = self._client.embeddings.create(model=self._model, input=batch)
            all_embeddings.extend([np.array(d.embedding) for d in resp.data])
        return np.array(all_embeddings)

    @property
    def dim(self) -> int:
        # text-embedding-3-small = 1536, text-embedding-3-large = 3072
        return 1536

    @property
    def model_name(self) -> str:
        return self._model
```

- [ ] **Step 2: Commit**

```bash
git add src/vaultagent/embedder/openai.py
git commit -m "feat: add OpenAI Embedder fallback implementation"
```

---

### Task 9: Embedder 工厂（create_embedder）

**Files:**
- Modify: `src/vaultagent/embedder/__init__.py`
- Modify: `src/vaultagent/config.py`（如需加 OPENAI_EMBEDDING_MODEL 项）

- [ ] **Step 1: 实现工厂函数**

```python
# src/vaultagent/embedder/__init__.py
from vaultagent.config import Config
from vaultagent.embedder.base import Embedder
from vaultagent.embedder.bge_m3 import BgeM3Embedder
from vaultagent.embedder.openai import OpenAIEmbedder


def create_embedder(config: Config) -> Embedder:
    provider = config.embedding_provider

    if provider == "bge-m3":
        return BgeM3Embedder.get_instance()

    if provider == "openai":
        if not config.openai_api_key:
            raise ValueError("OPENAI_API_KEY is required for OpenAI embedder")
        return OpenAIEmbedder(
            api_key=config.openai_api_key,
            base_url=config.openai_base_url,
        )

    if provider == "auto":
        try:
            return BgeM3Embedder.get_instance()
        except Exception:
            if config.openai_api_key:
                return OpenAIEmbedder(
                    api_key=config.openai_api_key,
                    base_url=config.openai_base_url,
                )
            raise RuntimeError(
                "Failed to load BGE-M3 and no OpenAI API key configured"
            )

    raise ValueError(f"Unknown embedding provider: {provider}")
```

- [ ] **Step 2: Commit**

```bash
git add src/vaultagent/embedder/__init__.py
git commit -m "feat: add create_embedder factory with bge-m3/openai/auto logic"
```

---

### Task 10: Watcher（watcher/observer.py）

**Files:**
- Create: `src/vaultagent/watcher/observer.py`
- Create: `tests/test_observer.py`

- [ ] **Step 1: 编写测试**

```python
# tests/test_observer.py
import asyncio
import tempfile
import os
import time
from vaultagent.watcher.observer import start_watcher, stop_watcher


@pytest.mark.asyncio
async def test_watcher_detects_new_md_file():
    vault_dir = tempfile.mkdtemp()
    queue = asyncio.Queue()
    observer = start_watcher(vault_dir, queue)
    try:
        # Give watchdog time to start
        await asyncio.sleep(0.5)
        # Create a new .md file
        filepath = os.path.join(vault_dir, "test.md")
        with open(filepath, "w") as f:
            f.write("# Hello")
        # Poll the queue with timeout
        try:
            event = await asyncio.wait_for(queue.get(), timeout=5)
            assert event["action"] == "created"
            assert event["path"].endswith("test.md")
        except asyncio.TimeoutError:
            pytest.fail("No event received within 5s")
    finally:
        stop_watcher(observer)


@pytest.mark.asyncio
async def test_ignores_non_md_files():
    vault_dir = tempfile.mkdtemp()
    queue = asyncio.Queue()
    observer = start_watcher(vault_dir, queue)
    try:
        await asyncio.sleep(0.5)
        # Create a non-.md file
        with open(os.path.join(vault_dir, "test.txt"), "w") as f:
            f.write("hello")
        # Should not receive event (timeout)
        with pytest.raises(asyncio.TimeoutError):
            await asyncio.wait_for(queue.get(), timeout=2)
    finally:
        stop_watcher(observer)
```

- [ ] **Step 2: 运行测试确认失败**

```bash
uv run pytest tests/test_observer.py -v
```

Expected: FAIL.

- [ ] **Step 3: 实现 Watcher**

```python
# src/vaultagent/watcher/observer.py
import asyncio
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler


class _VaultHandler(FileSystemEventHandler):
    def __init__(self, queue: asyncio.Queue):
        self._queue = queue

    def on_created(self, event):
        if not event.is_directory:
            self._enqueue(event.src_path, "created")

    def on_modified(self, event):
        if not event.is_directory:
            self._enqueue(event.src_path, "modified")

    def on_deleted(self, event):
        if not event.is_directory:
            self._enqueue(event.src_path, "deleted")

    def _enqueue(self, path: str, action: str):
        if path.endswith(".md"):
            import time as _time
            try:
                self._queue.put_nowait({
                    "path": path,
                    "action": action,
                    "ts": _time.time(),
                })
            except asyncio.QueueFull:
                pass


def start_watcher(vault_path: str, queue: asyncio.Queue) -> Observer:
    observer = Observer()
    handler = _VaultHandler(queue)
    observer.schedule(handler, vault_path, recursive=True)
    observer.start()
    return observer


def stop_watcher(observer: Observer):
    observer.stop()
    observer.join()
```

- [ ] **Step 4: 运行测试确认通过**

```bash
uv run pytest tests/test_observer.py -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/vaultagent/watcher/observer.py tests/test_observer.py
git commit -m "feat: add Vault watcher with watchdog and asyncio.Queue events"
```

---

### Task 11: FTS Retriever（retriever/fts.py）

**Files:**
- Create: `src/vaultagent/retriever/fts.py`
- Create: `tests/test_fts.py`

- [ ] **Step 1: 编写测试**

```python
# tests/test_fts.py
import tempfile
import os
import pytest
from vaultagent.storage.schema import init_db
from vaultagent.storage.connection import ConnectionManager
from vaultagent.retriever.fts import FTSRetriever


@pytest.fixture
async def conn_mgr():
    db_path = tempfile.mktemp(suffix=".db")
    init_db(db_path)
    mgr = ConnectionManager(db_path)
    # Insert test data
    await mgr.write(lambda c: c.execute(
        "INSERT INTO notes (note_id, path, title) VALUES ('n1', '/a.md', 'A')"
    ))
    await mgr.write(lambda c: c.execute(
        "INSERT INTO chunks (chunk_id, note_id, content) VALUES "
        "('c1', 'n1', 'Python is a great programming language'), "
        "('c2', 'n1', 'DuckDB is a fast database')"
    ))
    yield mgr
    await mgr.close()
    if os.path.exists(db_path):
        os.unlink(db_path)
    if os.path.exists(db_path + ".wal"):
        os.unlink(db_path + ".wal")


@pytest.mark.asyncio
async def test_fts_search(conn_mgr):
    retriever = FTSRetriever()
    results = await retriever.search(conn_mgr, "Python programming", top_k=5)
    assert len(results) > 0
    # "Python is a great programming language" should match
    chunk_ids = [r[0] for r in results]
    assert "c1" in chunk_ids
```

- [ ] **Step 2: 运行测试确认失败**

```bash
uv run pytest tests/test_fts.py -v
```

Expected: FAIL.

- [ ] **Step 3: 实现 FTS Retriever**

```python
# src/vaultagent/retriever/fts.py
from vaultagent.storage.connection import ConnectionManager


class FTSRetriever:
    async def search(self, conn_mgr: ConnectionManager,
                     query: str, top_k: int = 10) -> list[tuple[str, float]]:
        def _search(conn):
            try:
                result = conn.execute("""
                    SELECT chunk_id, score
                    FROM (
                        SELECT chunk_id, fts_main_chunks.match_bm25(chunk_id, ?) AS score
                        FROM chunks
                    )
                    WHERE score IS NOT NULL
                    ORDER BY score DESC
                    LIMIT ?
                """, [query, top_k]).fetchall()
                return result
            except Exception:
                return []
        rows = await conn_mgr.read(_search)
        if not rows:
            return []
        scores = [r[1] for r in rows]
        min_s, max_s = min(scores), max(scores)
        if max_s == min_s:
            return [(r[0], 1.0) for r in rows]
        return [(r[0], (r[1] - min_s) / (max_s - min_s)) for r in rows]
```

- [ ] **Step 4: 运行测试确认通过**

```bash
uv run pytest tests/test_fts.py -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/vaultagent/retriever/fts.py tests/test_fts.py src/vaultagent/retriever/__init__.py
git commit -m "feat: add FTS retriever using DuckDB BM25 scoring"
```

---

### Task 12: Vector Retriever（retriever/vector.py）

**Files:**
- Create: `src/vaultagent/retriever/vector.py`
- Create: `tests/test_vector.py`

- [ ] **Step 1: 编写测试**

```python
# tests/test_vector.py
import tempfile
import os
import numpy as np
import pytest
from vaultagent.storage.schema import init_db
from vaultagent.storage.connection import ConnectionManager
from vaultagent.retriever.vector import VectorRetriever


@pytest.fixture
async def conn_mgr():
    db_path = tempfile.mktemp(suffix=".db")
    init_db(db_path)
    mgr = ConnectionManager(db_path)
    await mgr.write(lambda c: c.execute(
        "INSERT INTO notes (note_id, path, title) VALUES ('n1', '/a.md', 'A')"
    ))
    await mgr.write(lambda c: c.execute(
        "INSERT INTO chunks (chunk_id, note_id, content) VALUES "
        "('c1', 'n1', 'Python programming'), "
        "('c2', 'n1', 'Cooking recipes')"
    ))
    # Manually insert embeddings (1024-dim)
    vec1 = [0.0] * 1024
    vec1[0] = 1.0  # Make it similar to query vec
    vec2 = [0.0] * 1024
    vec2[512] = 1.0
    await mgr.write(lambda c: c.execute(
        "INSERT INTO embeddings (chunk_id, vector) VALUES ('c1', ?), ('c2', ?)",
        [vec1, vec2]
    ))
    yield mgr
    await mgr.close()
    if os.path.exists(db_path):
        os.unlink(db_path)
    if os.path.exists(db_path + ".wal"):
        os.unlink(db_path + ".wal")


@pytest.mark.asyncio
async def test_vector_search(conn_mgr):
    retriever = VectorRetriever()
    # Query vector similar to c1
    query_vec = np.array([0.0] * 1024, dtype=np.float32)
    query_vec[0] = 1.0
    results = await retriever.search(conn_mgr, query_vec, top_k=5)
    assert len(results) > 0
    best_chunk_id = results[0][0]
    assert best_chunk_id == "c1"  # c1 should be most similar
```

- [ ] **Step 2: 运行测试确认失败**

```bash
uv run pytest tests/test_vector.py -v
```

Expected: FAIL.

- [ ] **Step 3: 实现 Vector Retriever**

```python
# src/vaultagent/retriever/vector.py
import numpy as np
from vaultagent.storage.connection import ConnectionManager


class VectorRetriever:
    async def search(self, conn_mgr: ConnectionManager,
                     query_vec: np.ndarray, top_k: int = 10
                     ) -> list[tuple[str, float]]:
        vec_list = query_vec.astype(np.float32).tolist()

        def _search(conn):
            rows = conn.execute("""
                SELECT chunk_id,
                       (1 - array_cosine_distance(vector, ?::FLOAT[1024])) AS score
                FROM embeddings
                ORDER BY score DESC
                LIMIT ?
            """, [vec_list, top_k]).fetchall()
            return rows

        rows = await conn_mgr.read(_search)
        return [(r[0], max(0.0, min(1.0, r[1]))) for r in rows]
```

- [ ] **Step 4: 运行测试确认通过**

```bash
uv run pytest tests/test_vector.py -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/vaultagent/retriever/vector.py tests/test_vector.py
git commit -m "feat: add Vector retriever with cosine similarity via DuckDB"
```

---

### Task 13: Hybrid Retriever（retriever/hybrid.py）

**Files:**
- Create: `src/vaultagent/retriever/hybrid.py`
- Create: `tests/test_hybrid.py`

- [ ] **Step 1: 编写测试**

```python
# tests/test_hybrid.py
import tempfile
import os
import numpy as np
import pytest
from vaultagent.storage.schema import init_db
from vaultagent.storage.connection import ConnectionManager
from vaultagent.retriever.fts import FTSRetriever
from vaultagent.retriever.vector import VectorRetriever
from vaultagent.retriever.hybrid import HybridRetriever


class FakeEmbedder:
    """Fake embedder that returns a fixed vector for testing."""
    def encode(self, texts: list[str]) -> np.ndarray:
        return np.array([[0.0] * 1024], dtype=np.float32)
    @property
    def dim(self) -> int:
        return 1024
    @property
    def model_name(self) -> str:
        return "fake"


@pytest.fixture
async def conn_mgr():
    db_path = tempfile.mktemp(suffix=".db")
    init_db(db_path)
    mgr = ConnectionManager(db_path)
    await mgr.write(lambda c: c.execute(
        "INSERT INTO notes (note_id, path, title) VALUES ('n1', '/a.md', 'A')"
    ))
    await mgr.write(lambda c: c.execute(
        "INSERT INTO chunks (chunk_id, note_id, content) VALUES "
        "('c1', 'n1', 'Python is great'), "
        "('c2', 'n1', 'Cooking recipes')"
    ))
    await mgr.write(lambda c: c.execute(
        "INSERT INTO embeddings (chunk_id, vector) VALUES "
        "('c1', ?), ('c2', ?)",
        [[0.0] * 1024, [0.0] * 1024]
    ))
    yield mgr
    await mgr.close()
    if os.path.exists(db_path):
        os.unlink(db_path)
    if os.path.exists(db_path + ".wal"):
        os.unlink(db_path + ".wal")


@pytest.mark.asyncio
async def test_hybrid_returns_results(conn_mgr):
    fts = FTSRetriever()
    vec = VectorRetriever()
    hybrid = HybridRetriever(fts, vec)
    embedder = FakeEmbedder()
    results = await hybrid.retrieve(conn_mgr, embedder, "Python", top_k=3)
    assert len(results) > 0
    # Result should have the expected fields
    assert results[0].score >= 0.0
    assert results[0].source in ("fts", "vector", "both")
```

- [ ] **Step 2: 运行测试确认失败**

```bash
uv run pytest tests/test_hybrid.py -v
```

Expected: FAIL.

- [ ] **Step 3: 实现 Hybrid Retriever**

```python
# src/vaultagent/retriever/hybrid.py
import asyncio
from vaultagent.storage.connection import ConnectionManager
from vaultagent.embedder.base import Embedder
from vaultagent.retriever.fts import FTSRetriever
from vaultagent.retriever.vector import VectorRetriever
from vaultagent.models.types import SearchResult


class HybridRetriever:
    def __init__(self, fts: FTSRetriever, vector: VectorRetriever,
                 fts_weight: float = 0.45, vec_weight: float = 0.55):
        self._fts = fts
        self._vector = vector
        self._fts_w = fts_weight
        self._vec_w = vec_weight

    async def retrieve(self, conn_mgr: ConnectionManager,
                       embedder: Embedder, query: str,
                       top_k: int = 5) -> list[SearchResult]:
        query_vec = embedder.encode_single(query)

        fts_results, vec_results = await asyncio.gather(
            self._fts.search(conn_mgr, query, top_k=top_k * 2),
            self._vector.search(conn_mgr, query_vec, top_k=top_k * 2),
        )

        # Merge scores
        scores: dict[str, tuple[float, str]] = {}
        for chunk_id, score in fts_results:
            scores[chunk_id] = (score * self._fts_w, "fts")
        for chunk_id, score in vec_results:
            w_score = score * self._vec_w
            if chunk_id in scores:
                existing_score, _ = scores[chunk_id]
                scores[chunk_id] = (max(existing_score, w_score), "both")
            else:
                scores[chunk_id] = (w_score, "vector")

        sorted_scores = sorted(scores.items(), key=lambda x: x[1][0], reverse=True)
        top = sorted_scores[:top_k]

        # Fetch chunk content
        chunk_ids = [t[0] for t in top]
        chunks = await self._fetch_chunks(conn_mgr, chunk_ids)

        results = []
        for chunk_id, (score, source) in top:
            if chunk_id in chunks:
                results.append(SearchResult(
                    chunk=chunks[chunk_id], score=round(score, 4), source=source,
                ))
        return results

    async def _fetch_chunks(self, conn_mgr, chunk_ids: list[str]):
        if not chunk_ids:
            return {}

        def _fetch(conn):
            placeholders = ",".join(["?"] * len(chunk_ids))
            rows = conn.execute(
                f"SELECT chunk_id, note_id, content, heading, start_line, end_line "
                f"FROM chunks WHERE chunk_id IN ({placeholders})",
                chunk_ids
            ).fetchall()
            return rows

        rows = await conn_mgr.read(_fetch)
        from vaultagent.models.types import Chunk
        return {
            r[0]: Chunk(
                chunk_id=r[0], note_id=r[1], content=r[2],
                heading=r[3], start_line=r[4], end_line=r[5],
            )
            for r in rows
        }
```

- [ ] **Step 4: 运行测试确认通过**

```bash
uv run pytest tests/test_hybrid.py -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/vaultagent/retriever/hybrid.py tests/test_hybrid.py
git commit -m "feat: add HybridRetriever merging FTS + Vector with weighted scoring"
```

---

### Task 14: LLM Provider（agent/llm.py）

**Files:**
- Create: `src/vaultagent/agent/llm.py`

- [ ] **Step 1: 实现 LLM Provider**

```python
# src/vaultagent/agent/llm.py
import litellm
from litellm import Router
from vaultagent.config import Config

SYSTEM_PROMPT = """你是一个知识库助手。请仅根据以下参考内容回答问题。

参考内容：
{context}

要求：
- 仅依据参考内容回答，不要编造
- 如果参考内容不足以回答，明确说明
- 回答末尾列出引用的来源文件"""


class LLMProvider:
    def __init__(self, config: Config):
        model_list = []

        if config.llm_local_model:
            model_list.append({
                "model_name": "local",
                "litellm_params": {
                    "model": f"ollama/{config.llm_local_model}",
                    "api_base": config.ollama_base_url,
                },
            })

        if config.deepseek_api_key:
            model_list.append({
                "model_name": "cloud",
                "litellm_params": {
                    "model": config.llm_cloud_model,
                    "api_key": config.deepseek_api_key,
                },
            })

        if not model_list:
            raise ValueError("No LLM configured")

        fallbacks = []
        if len(model_list) > 1:
            fallbacks = [{"local": ["cloud"]}]

        self._router = Router(
            model_list=model_list,
            fallbacks=fallbacks,
            num_retries=1,
        )
        self._default_model = model_list[0]["model_name"]

    async def generate(self, messages: list[dict]) -> str:
        response = await litellm.acompletion(
            model=self._default_model,
            messages=messages,
            router=self._router,
        )
        return response.choices[0].message.content

    def build_context(self, results) -> str:
        parts = []
        for i, sr in enumerate(results, 1):
            parts.append(f"[{i}] (来源: {sr.chunk.note_id})\n{sr.chunk.content}")
        return "\n\n".join(parts)

    def build_messages(self, query: str, results) -> list[dict]:
        context = self.build_context(results)
        prompt = SYSTEM_PROMPT.format(context=context)
        return [
            {"role": "system", "content": prompt},
            {"role": "user", "content": query},
        ]
```

- [ ] **Step 2: Commit**

```bash
git add src/vaultagent/agent/llm.py src/vaultagent/agent/__init__.py
git commit -m "feat: add LLM provider with LiteLLM router and local→cloud fallback"
```

---

### Task 15: Agent Core（agent/core.py）

**Files:**
- Create: `src/vaultagent/agent/core.py`
- Create: `tests/test_agent.py`

- [ ] **Step 1: 编写测试**

```python
# tests/test_agent.py
import tempfile
import os
import numpy as np
import pytest
from vaultagent.storage.schema import init_db
from vaultagent.storage.connection import ConnectionManager
from vaultagent.retriever.fts import FTSRetriever
from vaultagent.retriever.vector import VectorRetriever
from vaultagent.retriever.hybrid import HybridRetriever
from vaultagent.agent.core import KnowledgeAgent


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


class FakeLLM:
    async def generate(self, messages: list[dict]) -> str:
        return "这是一个测试回答。"

    def build_messages(self, query: str, results) -> list[dict]:
        return [{"role": "user", "content": query}]


@pytest.fixture
async def agent():
    db_path = tempfile.mktemp(suffix=".db")
    init_db(db_path)
    conn_mgr = ConnectionManager(db_path)
    await conn_mgr.write(lambda c: c.execute(
        "INSERT INTO notes (note_id, path, title) VALUES ('n1', '/a.md', 'A')"
    ))
    await conn_mgr.write(lambda c: c.execute(
        "INSERT INTO chunks (chunk_id, note_id, content) VALUES "
        "('c1', 'n1', 'Python is a programming language')"
    ))
    await conn_mgr.write(lambda c: c.execute(
        "INSERT INTO embeddings (chunk_id, vector) VALUES ('c1', ?)",
        [[0.0] * 1024]
    ))
    retriever = HybridRetriever(FTSRetriever(), VectorRetriever())
    embedder = FakeEmbedder()
    llm = FakeLLM()
    queue = None  # No watcher queue in tests
    agent = KnowledgeAgent(retriever, embedder, llm, conn_mgr, queue)
    yield agent
    await conn_mgr.close()
    if os.path.exists(db_path):
        os.unlink(db_path)
    if os.path.exists(db_path + ".wal"):
        os.unlink(db_path + ".wal")


@pytest.mark.asyncio
async def test_ask_returns_response(agent):
    from vaultagent.models.types import QueryRequest
    resp = await agent.ask(QueryRequest(query="什么是Python？", top_k=3))
    assert resp.answer == "这是一个测试回答。"
    assert len(resp.sources) > 0
    assert resp.elapsed_ms > 0
```

- [ ] **Step 2: 运行测试确认失败**

```bash
uv run pytest tests/test_agent.py -v
```

Expected: FAIL.

- [ ] **Step 3: 实现 Agent Core**

```python
# src/vaultagent/agent/core.py
import asyncio
import time
from vaultagent.storage.connection import ConnectionManager
from vaultagent.embedder.base import Embedder
from vaultagent.retriever.hybrid import HybridRetriever
from vaultagent.agent.llm import LLMProvider
from vaultagent.models.types import QueryRequest, QueryResponse


class KnowledgeAgent:
    def __init__(self, retriever: HybridRetriever, embedder: Embedder,
                 llm: LLMProvider, conn_mgr: ConnectionManager,
                 index_queue: asyncio.Queue | None = None):
        self._retriever = retriever
        self._embedder = embedder
        self._llm = llm
        self._conn_mgr = conn_mgr
        self._index_queue = index_queue

    async def ask(self, request: QueryRequest) -> QueryResponse:
        t0 = time.perf_counter()

        # Drain pending index events before retrieval
        if self._index_queue is not None:
            await self._drain_queue()

        # Retrieve
        results = await self._retriever.retrieve(
            self._conn_mgr, self._embedder, request.query, top_k=request.top_k
        )

        # Generate answer
        messages = self._llm.build_messages(request.query, results)
        answer = await self._llm.generate(messages)

        elapsed = (time.perf_counter() - t0) * 1000
        return QueryResponse(answer=answer, sources=results, elapsed_ms=round(elapsed, 2))

    async def _drain_queue(self):
        events = []
        while not self._index_queue.empty():
            try:
                events.append(self._index_queue.get_nowait())
            except asyncio.QueueEmpty:
                break
        if events:
            # Deduplicate: keep last event per file
            seen = {}
            for e in events:
                seen[e["path"]] = e
            for e in seen.values():
                await self._handle_index_event(e)

    async def _handle_index_event(self, event: dict):
        from vaultagent.chunker.parser import parse_markdown
        import os

        import uuid
        note_id = uuid.uuid5(
            uuid.UUID("6ba7b810-9dad-11d1-80b4-00c04fd430c8"),
            event["path"]
        )
        note_id = str(note_id)

        if event["action"] in ("created", "modified"):
            if not os.path.exists(event["path"]):
                return
            with open(event["path"], "r", encoding="utf-8") as f:
                text = f.read()
            title = os.path.splitext(os.path.basename(event["path"]))[0]
            tags, chunks = parse_markdown(text, note_id)

            await self._conn_mgr.write(lambda c: c.execute("""
                INSERT OR REPLACE INTO notes (note_id, path, title, tags, updated_at)
                VALUES (?, ?, ?, ?, now())
            """, [note_id, event["path"], title, tags]))

            await self._conn_mgr.write(lambda c: c.execute(
                "DELETE FROM chunks WHERE note_id = ?", [note_id]
            ))

            if chunks:
                for ch in chunks:
                    await self._conn_mgr.write(lambda c: c.execute(
                        "INSERT INTO chunks VALUES (?, ?, ?, ?, ?, ?)",
                        [ch.chunk_id, ch.note_id, ch.content,
                         ch.heading, ch.start_line, ch.end_line]
                    ))
                vectors = self._embedder.encode([c.content for c in chunks])
                for i, ch in enumerate(chunks):
                    vec_list = vectors[i].astype(float).tolist()
                    await self._conn_mgr.write(lambda c: c.execute(
                        "INSERT OR REPLACE INTO embeddings VALUES (?, ?, ?)",
                        [ch.chunk_id, vec_list, self._embedder.model_name]
                    ))

        elif event["action"] == "deleted":
            await self._conn_mgr.write(lambda c: c.execute(
                "DELETE FROM notes WHERE note_id = ?", [note_id]
            ))
```

- [ ] **Step 4: 运行测试确认通过**

```bash
uv run pytest tests/test_agent.py -v
```

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/vaultagent/agent/core.py tests/test_agent.py
git commit -m "feat: add KnowledgeAgent core with query→retrieve→context→answer pipeline"
```

---

### Task 16: HTTP Server（server.py）

**Files:**
- Create: `src/vaultagent/server.py`

- [ ] **Step 1: 实现 Starlette 应用**

```python
# src/vaultagent/server.py
import asyncio
import json
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route
from vaultagent.config import Config
from vaultagent.storage.schema import init_db
from vaultagent.storage.connection import ConnectionManager
from vaultagent.embedder import create_embedder
from vaultagent.retriever.fts import FTSRetriever
from vaultagent.retriever.vector import VectorRetriever
from vaultagent.retriever.hybrid import HybridRetriever
from vaultagent.agent.llm import LLMProvider
from vaultagent.agent.core import KnowledgeAgent
from vaultagent.watcher.observer import start_watcher, stop_watcher
from vaultagent.models.types import QueryRequest


_app_state: dict = {}


async def health(request: Request) -> JSONResponse:
    return JSONResponse({"status": "ok"})


async def ask(request: Request) -> JSONResponse:
    body = await request.json()
    qr = QueryRequest(query=body["query"], top_k=body.get("top_k", 5))
    agent: KnowledgeAgent = _app_state["agent"]
    resp = await agent.ask(qr)
    return JSONResponse({
        "answer": resp.answer,
        "sources": [
            {"content": s.chunk.content, "heading": s.chunk.heading,
             "score": s.score, "source": s.source,
             "note_id": s.chunk.note_id}
            for s in resp.sources
        ],
        "elapsed_ms": resp.elapsed_ms,
    })


async def reindex(request: Request) -> JSONResponse:
    full = request.query_params.get("full", "false") == "true"
    # Trigger queue drain
    agent: KnowledgeAgent = _app_state["agent"]
    if _app_state.get("index_queue"):
        # Full reindex: walk vault and enqueue all .md files
        if full:
            import os
            vault_path = _app_state["config"].vault_path
            queue: asyncio.Queue = _app_state["index_queue"]
            for root, dirs, files in os.walk(vault_path):
                dirs[:] = [d for d in dirs if not d.startswith(".")]
                for f in files:
                    if f.endswith(".md"):
                        import time
                        filepath = os.path.join(root, f)
                        queue.put_nowait({
                            "path": filepath, "action": "modified",
                            "ts": time.time(),
                        })
        await agent._drain_queue()
    return JSONResponse({"status": "ok", "full": full})


async def vault_stats(request: Request) -> JSONResponse:
    conn_mgr: ConnectionManager = _app_state["conn_mgr"]

    def _stats(conn):
        notes = conn.execute("SELECT count(*) FROM notes").fetchone()[0]
        chunks = conn.execute("SELECT count(*) FROM chunks").fetchone()[0]
        embeddings = conn.execute("SELECT count(*) FROM embeddings").fetchone()[0]
        return {"notes": notes, "chunks": chunks, "embeddings": embeddings}

    stats = await conn_mgr.read(_stats)
    return JSONResponse(stats)


routes = [
    Route("/health", health, methods=["GET"]),
    Route("/ask", ask, methods=["POST"]),
    Route("/reindex", reindex, methods=["POST"]),
    Route("/vault/stats", vault_stats, methods=["GET"]),
]


async def lifespan(app: Starlette):
    config: Config = _app_state["config"]
    db_path = config.db_path

    if db_path.startswith("~"):
        from pathlib import Path
        db_path = db_path.replace("~", str(Path.home()))
    import os as _os
    db_dir = _os.path.dirname(db_path)
    if db_dir:
        _os.makedirs(db_dir, exist_ok=True)

    init_db(db_path)
    conn_mgr = ConnectionManager(db_path)
    embedder = create_embedder(config)
    retriever = HybridRetriever(FTSRetriever(), VectorRetriever())
    llm = LLMProvider(config)

    index_queue = asyncio.Queue(maxsize=1000)
    observer = start_watcher(config.vault_path, index_queue)

    agent = KnowledgeAgent(retriever, embedder, llm, conn_mgr, index_queue)

    _app_state["conn_mgr"] = conn_mgr
    _app_state["agent"] = agent
    _app_state["index_queue"] = index_queue
    _app_state["observer"] = observer
    _app_state["config"] = config

    # Background: auto-index after 2 hours of inactivity
    async def _auto_index():
        while True:
            await asyncio.sleep(7200)  # 2 hours
            if index_queue.empty():
                await agent._drain_queue()

    bg_task = asyncio.create_task(_auto_index())

    yield

    bg_task.cancel()
    stop_watcher(observer)
    await conn_mgr.close()


def create_app(config: Config) -> Starlette:
    _app_state["config"] = config
    app = Starlette(routes=routes, lifespan=lifespan)
    return app
```

- [ ] **Step 2: Commit**

```bash
git add src/vaultagent/server.py
git commit -m "feat: add Starlette HTTP server with /health /ask /reindex /vault/stats endpoints"
```

---

### Task 17: 入口文件（main.py）

**Files:**
- Create: `main.py`

- [ ] **Step 1: 实现入口**

```python
# main.py
"""VaultAgent - Personal knowledge base agent for Obsidian Vault."""
import argparse
import uvicorn
from vaultagent.config import load_config


def main():
    parser = argparse.ArgumentParser(description="VaultAgent Knowledge Base Agent")
    parser.add_argument("--vault", help="Path to Obsidian Vault")
    parser.add_argument("--port", type=int, help="Server port")
    parser.add_argument("--host", help="Server host")
    args = parser.parse_args()

    cli_overrides = {
        "vault_path": args.vault,
        "server_port": args.port,
        "server_host": args.host,
    }

    config = load_config(cli_overrides=cli_overrides)

    if not config.vault_path:
        print("Error: VAULT_PATH is required. Set it in .env or via --vault")
        return 1

    from vaultagent.server import create_app
    app = create_app(config)

    uvicorn.run(
        app,
        host=config.server_host,
        port=config.server_port,
        log_level="info",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 2: Commit**

```bash
git add main.py
git commit -m "feat: add CLI entry point with arg parsing and uvicorn startup"
```

---

### Task 18: 端到端验证

- [ ] **Step 1: 创建测试 Vault**

```bash
mkdir -p /tmp/test-vault
cat > /tmp/test-vault/hello.md << 'EOF'
---
tags: [python, test]
---

# 关于Python

Python是一种高级编程语言，由Guido van Rossum于1991年创建。

## 特点

Python以简洁易读的语法而闻名。

## 用途

Python广泛应用于Web开发、数据科学和人工智能领域。
EOF
```

- [ ] **Step 2: 创建 .env 指向测试 Vault**

```bash
cp .env.example .env
# 修改 VAULT_PATH=/tmp/test-vault
```

- [ ] **Step 3: 启动服务**

```bash
uv run main.py
```

Expected: 服务启动，BGE-M3 模型加载（首次需下载），服务监听在 8765 端口。

- [ ] **Step 4: 测试 /health**

```bash
curl http://127.0.0.1:8765/health
```

Expected: `{"status":"ok"}`

- [ ] **Step 5: 测试 /reindex（触发首次索引）**

```bash
curl -X POST http://127.0.0.1:8765/reindex?full=true
```

Expected: `{"status":"ok","full":true}`

- [ ] **Step 6: 测试 /vault/stats**

```bash
curl http://127.0.0.1:8765/vault/stats
```

Expected: `{"notes":1,"chunks":3,"embeddings":3}`（按标题分 3 段）

- [ ] **Step 7: 测试 /ask**

```bash
curl -X POST http://127.0.0.1:8765/ask \
  -H "Content-Type: application/json" \
  -d '{"query": "Python有什么特点？", "top_k": 3}'
```

Expected: 返回 JSON 包含 `answer` 和 `sources` 数组。

- [ ] **Step 8: Commit**

```bash
git add .env.example
git commit -m "test: end-to-end validation of HTTP API with test vault"
```
