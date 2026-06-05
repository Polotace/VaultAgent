# VaultAgent

个人知识库智能助手，为 Obsidian Vault 提供 Q&A、检索和知识整理能力。常驻后台，内存占用 ≤50MB（空闲），按需加载 LLM / Embedding 模型。

## 快速开始

### 1. 安装

```bash
# 克隆项目
cd VaultAgent

# 安装依赖
pip install -e .

# (可选) Windows 服务支持
pip install -e ".[win-service]"
```

### 2. 配置

复制 `.env.example` 为 `.env`，按需修改：

```bash
cp .env.example .env
```

**必填项**：

```env
# Obsidian Vault 路径（必填）
VAULT_PATH=/path/to/your/obsidian/vault

# Embedding 模型: "bge-m3" | "openai" | "auto"
EMBEDDING_PROVIDER=bge-m3
```

**LLM 配置**（至少配置一种）：

```env
# 本地模型（Ollama）
LLM_LOCAL_MODEL=qwen2.5:3b
OLLAMA_BASE_URL=http://localhost:11434

# 云端模型（DeepSeek / OpenAI 兼容）
LLM_CLOUD_MODEL=deepseek/deepseek-chat
DEEPSEEK_API_KEY=sk-your-key
```

### 3. 启动服务

```bash
# 默认启动
vault-agent-server

# 自定义端口 + debug 日志
vault-agent-server --port 9876 --debug

# 指定 Vault 路径
vault-agent-server --vault ~/Documents/MyVault
```

启动成功日志：
```
18:30:01 [INFO] vaultagent: Initializing database...
18:30:01 [INFO] vaultagent: Starting file watcher on ~/Documents/MyVault
18:30:01 [INFO] vaultagent: VaultAgent started — vault=~/Documents/MyVault, port=8765, embedder=bge-m3, llm=deepseek/deepseek-chat
```

---

## 配置详解

完整 `.env` 配置项：

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `VAULT_PATH` | (空) | **必填**，Obsidian Vault 根目录 |
| `DB_PATH` | `~/.vault-agent/vault.db` | DuckDB 数据库路径 |
| `EMBEDDING_PROVIDER` | `bge-m3` | Embedding 提供方：`bge-m3` / `openai` / `auto` |
| `LLM_LOCAL_MODEL` | `qwen2.5:3b` | 本地 Ollama 模型名 |
| `LLM_CLOUD_MODEL` | `deepseek/deepseek-chat` | 云端 LiteLLM 模型名 |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Ollama 服务地址 |
| `DEEPSEEK_API_KEY` | (空) | DeepSeek API Key |
| `OPENAI_API_KEY` | (空) | OpenAI API Key |
| `OPENAI_BASE_URL` | (空) | OpenAI 兼容 API 地址 |
| `SERVER_HOST` | `127.0.0.1` | HTTP 服务监听地址 |
| `SERVER_PORT` | `8765` | HTTP 服务端口 |
| `GRAPH_DEPTH` | `3` | 知识图谱检索深度 |
| `GRAPH_WEIGHT` | `0.25` | 图谱检索权重 |
| `FTS_WEIGHT` | `0.35` | 全文检索权重 |
| `VECTOR_WEIGHT` | `0.40` | 向量检索权重 |
| `CONTEXT_MAX_TOKENS` | `4096` | 上下文最大 token 数 |
| `LOG_DIR` | `~/.vault-agent/logs` | 日志存储目录 |
| `LOG_LEVEL` | `info` | 日志级别：`info` / `debug` |

---

## CLI 客户端

`vault-agent-cli` 通过 HTTP 与后台服务通信，无需加载模型，秒级响应。

### ask — 知识问答

```bash
vault-agent-cli ask -q "什么是知识图谱"

# 指定返回数量
vault-agent-cli ask -q "如何配置 Nginx" -k 10

# 连接远程服务
vault-agent-cli ask -q "xxx" --host 192.168.1.100 --port 8765
```

### draft — AI 草稿管理

每次问答后，VaultAgent 会自动生成维护建议草稿（如更新索引、补充交叉引用）。

```bash
# 列出所有待处理草稿
vault-agent-cli draft list

# 应用指定草稿到笔记
vault-agent-cli draft apply <draft-id>
```

### runs — 检索审计

```bash
# 查看最近 20 条检索记录
vault-agent-cli runs

# 指定数量
vault-agent-cli runs -n 50

# 查看单条记录的完整详情
vault-agent-cli runs <run-id>
```

---

## Windows 服务（开机自启）

```bash
# 安装为 Windows 服务（自动启动）
vault-agent-server --install

# 卸载服务
vault-agent-server --uninstall
```

安装后，VaultAgent 会在系统启动时自动运行。可通过 `services.msc` 找到 "VaultAgent Knowledge Base Agent" 管理。

> 需要安装 pywin32：`pip install -e ".[win-service]"`

---

## 日志管理

日志同时输出到**终端**和**文件**：

- 位置：`~/.vault-agent/logs/vaultagent.log`
- 轮转策略：单文件 10MB，保留最近 7 天
- 格式：`2026-06-05 18:30:01 [INFO] vaultagent: message`

两种模式：

| 模式 | 命令 | 输出 |
|------|------|------|
| info（默认） | `vault-agent-server` | INFO 及以上 |
| debug | `vault-agent-server --debug` | DEBUG 及以上（含详细调用链） |

---

## 检索审计

每次 `/ask` 请求自动记录到 `retrieval_runs` 表，包含：

- 查询文本和参数
- 候选数和最终保留数
- 来源详细列表（chunk_id、note_id、来源类型、相关性分数）
- 最终回答文本
- 耗时（毫秒）

查询方式：

```bash
# CLI 查看
vault-agent-cli runs
vault-agent-cli runs <run-id>

# API 直接调用
curl http://127.0.0.1:8765/runs?limit=20
curl http://127.0.0.1:8765/runs/<run-id>
```

所有写入均为 best-effort，写入失败不影响问答响应。

---

## API 端点

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/health` | 健康检查 |
| `POST` | `/ask` | 知识问答 `{"query": "...", "top_k": 5}` |
| `POST` | `/reindex` | 手动重建索引，加 `?full=true` 全量重建 |
| `GET` | `/vault/stats` | 索引进度统计 |
| `GET` | `/drafts` | 列出待处理草稿 |
| `POST` | `/draft/{id}` | 应用指定草稿 |
| `GET` | `/runs?limit=20` | 最近检索记录列表 |
| `GET` | `/runs/{run_id}` | 单条检索记录详情 |

---

## 打包部署

```bash
pip install pyinstaller
pyinstaller vaultagent.spec
```

输出：
```
dist/vault-agent-server/     # 服务端（含所有模型依赖）
dist/vault-agent-cli/        # 客户端（轻量，仅 HTTP 通信）
```

---

## 架构概览

```
笔记文件变更 → watchdog 监听 → 分块解析 → DuckDB 索引
                                        ↓
用户提问 → HTTP API → 混合检索(FTS+向量+图谱) → 上下文优化 → LLM 回答
                                        ↓
                                  写入 retrieval_runs 审计日志
```

**混合检索权重**：`0.35 × 全文 + 0.40 × 向量 + 0.25 × 图谱`

**闲置内存**：~50MB（BGE-M3 模型延迟加载，仅在首次查询/索引时激活）

---

## 开发

```bash
# 安装开发依赖
pip install -e ".[dev]"

# 运行测试（63 个）
uv run pytest tests/ -v

# 类型检查
uv run mypy .

# 代码检查
uv run ruff check .
```
