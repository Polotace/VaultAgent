## 1. 项目定位

**目标**：

- 支持 Obsidian Vault 问答、检索、整理
- 轻量常驻 Agent，开机启动，内存占用 ≤ 50MB
- 按需调用 Embedding/LLM，避免长期占用资源
- 使用 Python + DuckDB，便于快速开发和编译为可执行文件

**主要功能**：

1. Vault 监控：检测文件新增/修改/删除
2. Chunk & Index：分块、生成向量、存储到 DuckDB
3. Retriever：支持 FTS + Vector + Graph 查询
4. Agent：处理用户 query，生成带来源回答
5. Writer/Backfill（可选）：生成草稿笔记、补链或标签

---

## 2. 技术选型

| 模块   | 技术/库                                   | 说明                      |
| ---- | -------------------------------------- | ----------------------- |
| 语言   | Python 3.11+                           | 易用、跨平台                  |
| 打包   | PyInstaller / Nuitka                   | 编译为可执行文件                |
| 文件监控 | watchdog                               | 低内存监听 Vault 文件变化        |
| 数据库  | DuckDB (.db 文件)                        | FTS + Vector + Graph    |
| 向量化  | OpenAI Embedding / SentenceTransformer | 按需加载                    |
| 检索   | 自定义 Retriever                          | 支持 FTS + Vector + Graph |
| LLM  | LiteLLM                                | 按需调用，避免常驻               |
| 调度   | APScheduler / crontab                  | 定时任务（可选）                |

---

## 3. 系统架构
![[个人知识库 Agent 开发方案-1780494842332.webp]]

---
## 4. 模块设计

### 4.1 Vault Watcher

- **功能**：
    - 监听 Obsidian Vault 目录
    - 文件新增/修改/删除触发事件
- **实现**：

```python
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler
class VaultHandler(FileSystemEventHandler):
    def on_modified(self, event):
        if event.src_path.endswith(".md"):
        # 触发 chunk & index 更新
        pass
observer = Observer()
observer.schedule(VaultHandler(), path="path/to/vault", recursive=True)
observer.start()
```

- **内存**：约 5~10MB 常驻

---

### 4.2 Chunker & Parser

- **功能**：
    - 将 Markdown 文件拆成 chunk（段落、代码块、小节）
    - 生成 metadata：note_id、heading、tags、start_line、end_line
- **策略**：
    - 按标题层级拆分
    - 每段最大 token 限制 500~1000 token

---

### 4.3 DuckDB 数据库设计

**notes 表**

```sql
CREATE TABLE notes (
  note_id TEXT PRIMARY KEY,
  path TEXT,  
  title TEXT,  
  tags TEXT[],
  created_at TIMESTAMP,  
  updated_at TIMESTAMP
);
```

**chunks 表**

```sql
CREATE TABLE chunks (
  chunk_id TEXT PRIMARY KEY,  
  note_id TEXT REFERENCES notes(note_id),  
  content TEXT,  
  heading TEXT,  
  start_line INT,  
  end_line INT
);
```

**embeddings 表**

```sql
CREATE TABLE embeddings (  
  chunk_id TEXT REFERENCES chunks(chunk_id),  
  vector FLOAT[],  
  model TEXT
);
CREATE INDEX idx_embeddings_vector ON embeddings USING HNSW(vector);
```

**links 表**

```sql
CREATE TABLE links (  
  from_note TEXT REFERENCES notes(note_id),  
  to_note TEXT REFERENCES notes(note_id),  
  type TEXT
);
```

**retrieval_runs 表**

```sql
CREATE TABLE retrieval_runs (  
  run_id TEXT PRIMARY KEY,  
  query TEXT,  
  intent TEXT,  
  timestamp TIMESTAMP,  
  result_json JSON
);
```

---

### 4.4 Retriever

- **策略**：
    1. FTS：精确关键词匹配
    2. Vector：语义相似检索
    3. Graph：追溯引用链、Wiki Links
- **合并评分**：

$score = 0.35 * fts_score + 0.40 * vector_score + 0.25 * graph_score$

- **实现**：

```python
class Retriever:
    def retrieve(self, query, top_k=5):
        # 1. FTS
        # 2. Vector search
        # 3. Graph traversal
        # 4. 合并结果
        return results
```

---

### 4.5 Agent Core

- **流程**：

$query → intent classification → retrieve → rank → build context → LLM answer → optional backfill$

- **内存优化**：
    - 仅保留 context + query
    - Embedding 和 LLM 按需加载
- **伪代码**：

```python
class KnowledgeAgent:
    def ask(self, query):
        results = self.retriever.retrieve(query)
        context = self.build_context(results)
        answer = self.llm_answer(context)
        return answer
```

---

### 4.6 LLM 调用策略

- **按需加载**：

```python
# 仅在有 query 时初始化模型
with LLMModel() as model:
    answer = model.generate(context)
```

- **常驻内存**：0
- **内存峰值**：依模型大小（可使用小模型 ≤2GB）

---

### 4.7 Writer / Backfill

- 自动生成草稿，存 `.ai/drafts/`
- 补链/补标签/补 summary
- 用户确认后写入 Vault

---

## 5. 打包 & 开机启动

1. 使用 PyInstaller 打包：

```sh
pyinstaller --onefile agent.py
```

2. 设置开机启动：

- **Windows**：放入 `shell:startup` 文件夹
- **Mac/Linux**：systemd service 或 crontab

---

## 6. 内存占用优化总结

|优化策略|描述|
|---|---|
|按需加载 Embedding|只在重建索引时加载|
|按需调用 LLM|用户 query 时才启动模型|
|DuckDB 连接即时打开关闭|避免长期占用|
|Watcher 轻量化|watchdog 常驻 ≈ 5MB|
|Retriever 内存仅保存结果|清理中间临时对象|

常驻内存目标：30~50MB

---

## 7. 开发步骤建议

1. **MVP**
    - Vault 监听
    - Markdown chunk → DuckDB
    - FTS + Vector 检索
    - LLM 简单回答
2. **增强版**
    - Graph检索
    - Writer/Backfill 草稿生成
    - Context 拼接优化
3. **生产级**
    - 开机自启
    - IPC 接口（可被外部脚本调用）
    - 日志与复盘

---
