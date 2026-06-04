# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

VaultAgent — a lightweight, always-on personal knowledge base agent for Obsidian Vault. Supports Q&A, retrieval, and organization over local markdown notes. Memory target: ≤50MB idle, DuckDB for storage, LLM/Embedding loaded on-demand only.

## Commands

```sh
# Run main script
python main.py

# Add dependencies (edit pyproject.toml, then sync)
pip install -e .

# Package to executable
pyinstaller --onefile agent.py

# Type checking
mypy .

# Lint
ruff check .
```

## Architecture (per spec in `docs/个人知识库 Agent 开发方案.md`)

**Pipeline**: Vault file change → Chunk & Parse → Index to DuckDB → Retriever (FTS + Vector + Graph) → Agent (intent classify → retrieve → rank → LLM answer)

| Module | Role | Key Tech |
|--------|------|----------|
| Vault Watcher | Detect .md file add/modify/delete | watchdog |
| Chunker & Parser | Split markdown by headings, ≤500-1000 tokens per chunk | custom |
| Database | Store notes, chunks, embeddings, links, retrieval runs | DuckDB |
| Retriever | Hybrid search: `0.35*FTS + 0.40*Vector + 0.25*Graph` | custom |
| Agent Core | Orchestrate query → retrieve → context build → LLM answer → optional backfill | custom |
| LLM | On-demand inference | LiteLLM |
| Embedding | Vector generation for chunks | OpenAI / SentenceTransformer |

**DB schema** (5 tables): `notes`, `chunks`, `embeddings`, `links`, `retrieval_runs`

**Dev phases**: MVP (watch + chunk + FTS/Vector + simple LLM) → Enhanced (graph retrieval, writer/backfill) → Production (autostart, IPC, logging)

## Prompt Conventions

All LLM prompts must use XML-style tags to structure content. Tags separate system instructions, context, user input, and output constraints cleanly.

```xml
<system>role definition</system>
<context>retrieved chunks</context>
<instructions>specific rules</instructions>
<query>user question</query>
```

**Why XML tags**: LLMs parse structured markup more reliably than plain-text section headers. Tags create unambiguous boundaries between instruction types, preventing context contamination and improving instruction following. This is especially important for RAG where retrieved chunks may contain arbitrary text that could be confused with instructions.
