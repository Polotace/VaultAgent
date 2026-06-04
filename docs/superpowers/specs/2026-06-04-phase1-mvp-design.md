# VaultAgent Phase 1 MVP — 详细设计

日期：2026-06-04

## 技术选型总结

| 模块 | 选型 | 说明 |
|------|------|------|
| 语言 | Python 3.11+ | uv 管理项目和依赖 |
| HTTP 框架 | Starlette | 轻量 async，无自动文档开销 |
| 服务器 | Uvicorn | ASGI |
| 文件监控 | watchdog | 低内存常驻 |
| 数据库 | DuckDB | FTS + Vector + 轻量嵌入式 |
| Embedding | BGE-M3（本地优先），OpenAI API 回退 | 1024 维 dense 向量 |
| LLM | Ollama 本地优先，LiteLLM 云端回退 | qwen2.5:3b / llama3.2:3b → DeepSeek/OpenAI |
| 配置 | .env 文件 + CLI 参数覆盖 | python-dotenv |
| 打包 | PyInstaller | 生产阶段 |

## 项目结构（uv src-layout）

```
VaultAgent/
├── .python-version
├── .env.example
├── pyproject.toml
├── main.py                       # 入口：解析 CLI → 加载配置 → 启动 server
├── src/
│   └── vaultagent/
│       ├── __init__.py
│       ├── server.py             # Starlette lifespan + 路由
│       ├── config.py             # .env + CLI → dataclass Config
│       ├── watcher/
│       │   ├── __init__.py
│       │   └── observer.py       # watchdog 封装 → asyncio.Queue
│       ├── chunker/
│       │   ├── __init__.py
│       │   └── parser.py         # Markdown 按标题分块
│       ├── storage/
│       │   ├── __init__.py
│       │   ├── connection.py     # ConnectionManager（写串行读并发）
│       │   └── schema.py         # DDL + 迁移
│       ├── embedder/
│       │   ├── __init__.py
│       │   ├── base.py           # Embedder 抽象接口
│       │   ├── bge_m3.py         # BGE-M3 本地
│       │   └── openai.py         # OpenAI API 回退
│       ├── retriever/
│       │   ├── __init__.py
│       │   ├── fts.py            # DuckDB BM25 全文检索
│       │   ├── vector.py         # 余弦相似度检索
│       │   └── hybrid.py         # FTS + Vector 合并排序
│       ├── agent/
│       │   ├── __init__.py
│       │   ├── core.py           # 编排：query → retrieve → context → answer
│       │   └── llm.py            # LiteLLM + fallback 链
│       └── models/
│           ├── __init__.py
│           └── types.py          # dataclass 类型定义
└── docs/
    └── superpowers/
        └── specs/
            └── 2026-06-04-phase1-mvp-design.md
```

## 数据模型

```python
@dataclass
class Note:
    note_id: str              # uuid5(file_path) 可复现
    path: str
    title: str
    tags: list[str]
    created_at: datetime
    updated_at: datetime

@dataclass
class Chunk:
    chunk_id: str             # uuid5(note_id + chunk_index)
    note_id: str
    content: str
    heading: str              # 标题路径，如 "第一章 > 1.1 概述"
    start_line: int
    end_line: int

@dataclass
class SearchResult:
    chunk: Chunk
    score: float              # 0.0 ~ 1.0
    source: str               # "fts" | "vector" | "both"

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

## 数据库 Schema

```sql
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
    start_line INTEGER NOT NULL,
    end_line   INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS embeddings (
    chunk_id TEXT PRIMARY KEY REFERENCES chunks(chunk_id) ON DELETE CASCADE,
    vector   FLOAT[1024] NOT NULL,
    model    TEXT NOT NULL DEFAULT 'bge-m3'
);

-- FTS 索引（DuckDB 扩展）
INSTALL fts; LOAD fts;
PRAGMA create_fts_index('chunks', 'chunk_id', 'content');
```

## 模块设计

### Config（`config.py`）

- `.env` 文件加载 + `argparse` CLI 参数覆盖
- 产出 `Config` dataclass，包含：`vault_path`、`db_path`、`embedding_provider`、`llm_provider`、API keys 等

### Watcher（`watcher/observer.py`）

- watchdog `Observer` 监听 Vault 目录 `.md` 文件增/删/改
- 事件推入 `asyncio.Queue`
- 在 Starlette `lifespan` 中启动/停止

### 索引入队策略

```
Watcher → asyncio.Queue ──┬── 2 小时无新事件 → 自动处理队列
                          │
                          └── /ask 请求到达 → 先清空队列 → 再检索
```

- 400ms 防抖：同一文件多次修改合并为一次处理
- 每次处理完成后，2 小时计时器重置

### Chunker（`chunker/parser.py`）

```python
def parse_markdown(text: str, note_id: str) -> tuple[list[str], list[Chunk]]:
    # 1. 按 # 标题层级切分
    # 2. 超 800 token 的段落按句子边界二次切分（2 句重叠）
    # 3. 从 frontmatter 提取 tags
```

- Token 估算：`len(text) / 3`，不加载 tokenizer

### Storage（`storage/`）

`ConnectionManager`：
- 写操作通过 `asyncio.Lock` 串行化
- 读操作新建只读连接，不阻塞其他读
- 支持 context manager，方法签名：`async write(fn)` / `async read(fn)`

`schema.py`：
- 首次启动时执行 DDL，使用 `CREATE IF NOT EXISTS` 幂等
- 后续可扩展迁移逻辑

### Embedder（`embedder/`）

接口：
```python
class Embedder(ABC):
    @abstractmethod
    def encode(self, texts: list[str]) -> np.ndarray: ...
    @property
    def dim(self) -> int: ...
    @property
    def model_name(self) -> str: ...
```

`BgeM3Embedder`（默认）：
- `BAAI/bge-m3`，1024 维 dense 向量
- 类级别单例，全局共享，避免重复加载

`OpenAIEmbedder`（回退）：
- 通过 `OPENAI_API_KEY` + `OPENAI_BASE_URL` 调用
- 不常驻内存

选择逻辑：`config.embedding_provider` 指定 → `"bge-m3"` / `"openai"` / `"auto"`（尝试本地失败则 API）

### Retriever（`retriever/`）

- `FTSRetriever`：DuckDB `match_bm25`，BM25 分数 min-max 归一化到 `[0, 1]`
- `VectorRetriever`：`array_cosine_distance` 转 cosine similarity，归一化到 `[0, 1]`
- `HybridRetriever`：`score = 0.45 * fts + 0.55 * vector`，同一 chunk 出现于两路则取 max

### Agent（`agent/`）

KnowledgeAgent.ask() 流程：
1. 清空 Watcher 队列（触发增量索引）
2. retriever.retrieve(query) → SearchResult list
3. 构建 context：score 降序，拼接 chunk.content，总 token ≤ 2000
4. LLM.generate(context + query) → answer
5. 返回 QueryResponse

### LLM（`agent/llm.py`）

LiteLLM Router 配置 fallback 链：
```
ollama/qwen2.5:3b (本地) → deepseek/deepseek-chat (云端)
```

Prompt 模板：仅依据参考内容回答，不编造，引用来源。

### HTTP API（`server.py`）

| 端点 | 方法 | 说明 |
|------|------|------|
| `/health` | GET | `{"status": "ok"}` |
| `/ask` | POST | `{"query": "...", "top_k": 5}` → `QueryResponse` |
| `/reindex` | POST | 手动触发队列处理，`?full=true` 重建全部 |
| `/vault/stats` | GET | `{"notes": N, "chunks": N, "embeddings": N}` |

## 配置项（`.env.example`）

```env
VAULT_PATH=/path/to/obsidian/vault
DB_PATH=~/.vault-agent/vault.db
EMBEDDING_PROVIDER=bge-m3       # bge-m3 | openai | auto
LLM_LOCAL_MODEL=qwen2.5:3b
LLM_CLOUD_MODEL=deepseek/deepseek-chat
OPENAI_API_KEY=
OPENAI_BASE_URL=
DEEPSEEK_API_KEY=
OLLAMA_BASE_URL=http://localhost:11434
SERVER_HOST=127.0.0.1
SERVER_PORT=8765
```

## 依赖

```sh
uv add watchdog duckdb litellm sentence-transformers python-dotenv starlette uvicorn
uv add --group dev mypy ruff
```
