# VaultAgent Phase 3: Production Design

> **Status:** confirmed  
> **Date:** 2026-06-05  
> **Spec for:** 开机自启、IPC 接口、日志与复盘、PyInstaller 打包

## Architecture Overview

```
vault-agent-server (daemon)
├── logging_config ──┬── stderr (info/debug)
│                    └── RotatingFileHandler ~/.vault-agent/logs/
├── HTTP API (Starlette, port 8765)
│   ├── /ask, /health, /stats, /reindex  (existing)
│   ├── /draft, /drafts                   (existing)
│   └── /runs, /runs/{run_id}             (new)
└── retrieval_runs table (DuckDB)

vault-agent-cli (thin client)
├── vault-agent-cli ask "query"     → HTTP POST /ask
├── vault-agent-cli draft list      → HTTP GET /drafts
├── vault-agent-cli draft apply <id> → HTTP POST /draft/{id}
└── vault-agent-cli runs            → HTTP GET /runs
```

---

## Module 1: Global Structured Logging + Retrieval Audit

### 1.1 Global Logger Configuration

Centralized in `vaultagent/logging_config.py`. All modules import `get_logger()` from here. No ad-hoc `logging.getLogger(...)` calls.

```python
# vaultagent/logging_config.py
import logging
from logging.handlers import RotatingFileHandler

ROOT_LOGGER = "vaultagent"

def setup_logging(log_dir: str, level: str = "info") -> logging.Logger:
    logger = logging.getLogger(ROOT_LOGGER)
    logger.setLevel(logging.DEBUG if level == "debug" else logging.INFO)

    # File handler — rotate at 10MB, keep 7 days
    os.makedirs(log_dir, exist_ok=True)
    fh = RotatingFileHandler(
        os.path.join(log_dir, "vaultagent.log"),
        maxBytes=10 * 1024 * 1024, backupCount=7, encoding="utf-8"
    )
    fh.setFormatter(logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s: %(message)s", datefmt="%Y-%m-%d %H:%M:%S"
    ))
    logger.addHandler(fh)

    # Stderr handler for dev visibility
    sh = logging.StreamHandler()
    sh.setFormatter(logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s: %(message)s", datefmt="%H:%M:%S"
    ))
    logger.addHandler(sh)

    return logger

def get_logger() -> logging.Logger:
    return logging.getLogger(ROOT_LOGGER)
```

**Two modes**:

| Mode | Level | Default | Config |
|------|-------|---------|--------|
| `info` | INFO+ | Yes | `LOG_LEVEL=info` or omitted |
| `debug` | DEBUG+ | No | `LOG_LEVEL=debug` or `--debug` flag |

**New .env fields**:

```
LOG_DIR=~/.vault-agent/logs
LOG_LEVEL=info
```

**New Config dataclass fields**:

```python
log_dir: str = "~/.vault-agent/logs"
log_level: str = "info"
```

### 1.2 Existing Module Migration

Replace all current `logging.getLogger("vaultagent")` calls with `get_logger()`:

| File | Current | Replace with |
|------|---------|--------------|
| `server.py` lifespan | `import logging; logger = logging.getLogger("vaultagent")` | `from vaultagent.logging_config import get_logger; logger = get_logger()` |
| `embedder/__init__.py` (LazyEmbedder) | same pattern | same replacement |

### 1.3 Retrieval Audit (retrieval_runs)

**Schema** (refined from existing DDL):

```sql
CREATE TABLE IF NOT EXISTS retrieval_runs (
    run_id     TEXT PRIMARY KEY,
    query      TEXT NOT NULL,
    top_k      INT  DEFAULT 5,
    candidates INT  DEFAULT 0,
    kept       INT  DEFAULT 0,
    sources    TEXT DEFAULT '[]',    -- JSON array of {chunk_id, note_id, source, score}
    answer     TEXT DEFAULT '',
    draft_id   TEXT DEFAULT '',
    elapsed_ms REAL DEFAULT 0,
    created_at TIMESTAMP DEFAULT now()
);
```

**Write point**: `KnowledgeAgent.ask()` writes one row at the end of each successful `/ask`. Best-effort — write failure should not break the response.

**New API endpoints**:

| Method | Path | Description |
|--------|------|-------------|
| GET | `/runs?limit=20` | Recent N runs, returning `{run_id, query, kept, elapsed_ms, created_at}` |
| GET | `/runs/{run_id}` | Full run detail including `sources` and `answer` |

---

## Module 2: CLI Thin Client

### 2.1 Console Scripts

Registered via `pyproject.toml`:

```toml
[project.scripts]
vault-agent-server = "vaultagent.cli.server:main"
vault-agent-cli = "vaultagent.cli.client:main"
```

### 2.2 vault-agent-server

Replaces current `python main.py`. Same behavior: loads config, starts uvicorn.

```bash
vault-agent-server                          # defaults
vault-agent-server --port 9876 --debug      # custom port + debug logging
vault-agent-server --install                # register Windows service
vault-agent-server --uninstall              # remove Windows service
```

`src/vaultagent/cli/server.py` — extraction of current `main.py` logic.

### 2.3 vault-agent-cli

Thin HTTP client targeting `http://127.0.0.1:{port}`. Uses `urllib.request` (stdlib, zero dependency).

```bash
vault-agent-cli ask "什么是知识图谱"             # POST /ask → print answer
vault-agent-cli ask "xxx" --top-k 10            # with custom top_k
vault-agent-cli draft list                       # GET /drafts
vault-agent-cli draft apply <id>                 # POST /draft/{id}
vault-agent-cli runs                             # GET /runs
vault-agent-cli runs <run_id>                    # GET /runs/{run_id}
```

**Config**:

```
VAULT_AGENT_HOST=127.0.0.1
VAULT_AGENT_PORT=8765
```

**Error handling**: If server not reachable, print `Error: VaultAgent server not running on {host}:{port}` and exit 1. HTTP error responses print the server error message and exit 1.

### 2.4 File Layout

```
src/vaultagent/cli/
├── __init__.py
├── server.py    # vault-agent-server entry point (from current main.py)
└── client.py    # vault-agent-cli entry point

main.py          # kept for backward compat: proxies to vaultagent.cli.server
```

---

## Module 3: Windows Service

### 3.1 Implementation

`src/vaultagent/service.py` — wraps server start/stop via `win32serviceutil`.

```python
import win32serviceutil
import win32service
import win32event
from vaultagent.cli.server import run_server

class VaultAgentService(win32serviceutil.ServiceFramework):
    _svc_name_ = "VaultAgent"
    _svc_display_name_ = "VaultAgent Knowledge Base Agent"
    _svc_description_ = "Personal knowledge base agent for Obsidian Vault"

    def SvcDoRun(self):
        run_server()  # blocking call

    def SvcStop(self):
        self.ReportServiceStatus(win32service.SERVICE_STOP_PENDING)
        # graceful shutdown via event
```

### 3.2 Install / Uninstall

```bash
vault-agent-server --install       # registers + sets auto-start
vault-agent-server --uninstall     # removes service
```

`--install` calls `win32serviceutil.InstallService(...)` with `startType="auto"`.

### 3.3 Dependency

`pywin32` added as an optional extra:

```toml
[project.optional-dependencies]
win-service = ["pywin32>=310"]
```

Windows-specific, won't install on Linux/Mac.

---

## Module 4: PyInstaller Packaging

### 4.1 Spec File

`vaultagent.spec` — PyInstaller spec for two executables:

```python
a = Analysis(['src/vaultagent/cli/server.py'], ...)
b = Analysis(['src/vaultagent/cli/client.py'], ...)

EXE(a, name='vault-agent-server', console=True)
EXE(b, name='vault-agent-cli', console=True)
```

### 4.2 Build

```bash
pip install pyinstaller
pyinstaller vaultagent.spec
# output: dist/vault-agent-server.exe, dist/vault-agent-cli.exe
```

### 4.3 Hidden Imports

LiteLLM, sentence-transformers, and DuckDB need explicit hidden imports in the spec file. Trial-run and adjust.

---

## Data Flow Summary

```
vault-agent-server (Windows Service, auto-start)
  │
  ├─ setup_logging(log_dir, log_level)
  │   ├─ stderr handler (info/debug)
  │   └─ RotatingFileHandler (10MB × 7)
  │
  ├─ lifespan startup
  │   ├─ init_db → ConnectionManager
  │   ├─ LazyEmbedder (no model loaded yet)
  │   ├─ GraphRetriever → HybridRetriever
  │   ├─ LLMProvider → KnowledgeAgent
  │   ├─ start_watcher → _startup_scan
  │   └─ yield (server ready)
  │
  ├─ /ask handler
  │   ├─ KnowledgeAgent.ask()
  │   │   ├─ hybrid.retrieve() → ContextOptimizer → llm.generate()
  │   │   └─ INSERT INTO retrieval_runs (...)
  │   └─ return QueryResponse (with draft_id)
  │
  └─ /runs handler → SELECT from retrieval_runs

vault-agent-cli
  ├─ ask "q" → urllib → POST /ask → print answer
  ├─ draft *  → urllib → GET/POST → print result
  └─ runs     → urllib → GET /runs → print table
```

---

## Testing

| Module | Tests |
|--------|-------|
| Logging config | `test_logging_config.py`: setup creates file handler, debug vs info level, rotation settings |
| retrieval_runs | `test_retrieval_runs.py`: agent.ask writes run row, /runs returns correct fields |
| CLI client | `test_cli.py`: subprocess runs + mock server, args parsing, error output on connection refused |
| Windows service | Manual integration test (CI can't run Windows service in test container) |
| PyInstaller | Manual smoke test: build .exe, start server, run cli |

**Updated existing tests**: `test_server.py` adds `test_runs_endpoint`, `test_run_detail`. Mock `KnowledgeAgent.ask` to simulate retrieval_runs rows.

---

## Config Changes Summary

```diff
+ LOG_DIR=~/.vault-agent/logs
+ LOG_LEVEL=info
```

New `Config` fields: `log_dir: str`, `log_level: str`.

CLI client reads `SERVER_HOST` / `SERVER_PORT` from the same `.env` file — no new env vars needed.
