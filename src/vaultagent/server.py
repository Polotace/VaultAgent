# src/vaultagent/server.py
import asyncio
import json
import os as _os
import time as _time
import uuid
from pathlib import Path
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route
from vaultagent.config import Config
from vaultagent.storage.schema import init_db
from vaultagent.storage.connection import ConnectionManager
from vaultagent.embedder import create_embedder, LazyEmbedder
from vaultagent.retriever.fts import FTSRetriever
from vaultagent.retriever.vector import VectorRetriever
from vaultagent.retriever.graph import GraphRetriever
from vaultagent.retriever.hybrid import HybridRetriever
from vaultagent.agent.llm import LLMProvider
from vaultagent.agent.core import KnowledgeAgent
from vaultagent.agent.writer import DraftWriter
from vaultagent.watcher.observer import start_watcher, stop_watcher
from vaultagent.chunker.parser import _extract_frontmatter
from vaultagent.models.types import QueryRequest

_VAULT_UUID_NS = uuid.UUID("6ba7b810-9dad-11d1-80b4-00c04fd430c8")


_app_state: dict = {}


async def health(request: Request) -> JSONResponse:
    return JSONResponse({"status": "ok"})


async def ask(request: Request) -> JSONResponse:
    body = await request.json()
    qr = QueryRequest(query=body["query"], top_k=body.get("top_k", 5))
    agent: KnowledgeAgent = _app_state["agent"]
    resp = await agent.ask(qr)
    resp_data = {
        "answer": resp.answer,
        "sources": [
            {"content": s.chunk.content, "heading": s.chunk.heading,
             "score": s.score, "source": s.source,
             "note_id": s.chunk.note_id}
            for s in resp.sources
        ],
        "elapsed_ms": resp.elapsed_ms,
    }

    # Generate draft if writer is available and we have sources
    if _app_state.get("writer") and resp.sources:
        try:
            main_note_id = resp.sources[0].chunk.note_id
            conn_mgr = _app_state["conn_mgr"]
            def _get_path(conn):
                row = conn.execute(
                    "SELECT path FROM notes WHERE note_id = ?", [main_note_id]
                ).fetchone()
                return row[0] if row else ""
            note_path = await conn_mgr.read(_get_path)
            if note_path:
                suggestions = await agent.generate_suggestions(resp)
                if suggestions and "无建议" not in suggestions:
                    writer = _app_state["writer"]
                    draft_id = writer.generate_draft(main_note_id, note_path, suggestions)
                    resp_data["draft_id"] = draft_id
        except Exception:
            pass  # Draft generation is best-effort, don't fail the request

    return JSONResponse(resp_data)


async def reindex(request: Request) -> JSONResponse:
    full = request.query_params.get("full", "false") == "true"
    agent: KnowledgeAgent = _app_state["agent"]
    if _app_state.get("index_queue"):
        if full:
            vault_path = _app_state["config"].vault_path
            queue: asyncio.Queue = _app_state["index_queue"]
            for root, dirs, files in _os.walk(vault_path):
                dirs[:] = [d for d in dirs if not d.startswith(".")]
                for f in files:
                    if f.endswith(".md"):
                        queue.put_nowait({
                            "path": _os.path.join(root, f),
                            "action": "modified",
                            "ts": _time.time(),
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


async def apply_draft(request: Request) -> JSONResponse:
    draft_id = request.path_params["draft_id"]
    writer = _app_state["writer"]
    try:
        writer.apply_draft(draft_id)
        return JSONResponse({"status": "applied", "draft_id": draft_id})
    except FileNotFoundError:
        return JSONResponse({"error": "draft not found"}, status_code=404)


async def list_drafts(request: Request) -> JSONResponse:
    writer = _app_state["writer"]
    pending = writer.list_pending()
    return JSONResponse({"drafts": pending})


async def list_runs(request: Request) -> JSONResponse:
    limit = int(request.query_params.get("limit", "20"))
    conn_mgr: ConnectionManager = _app_state["conn_mgr"]

    def _query(conn):
        rows = conn.execute(
            "SELECT run_id, query, kept, elapsed_ms, created_at "
            "FROM retrieval_runs ORDER BY created_at DESC LIMIT ?",
            [limit],
        ).fetchall()
        return [
            {"run_id": r[0], "query": r[1], "kept": r[2],
             "elapsed_ms": r[3], "created_at": str(r[4])}
            for r in rows
        ]

    runs = await conn_mgr.read(_query)
    return JSONResponse({"runs": runs})


async def get_run(request: Request) -> JSONResponse:
    run_id = request.path_params["run_id"]
    conn_mgr: ConnectionManager = _app_state["conn_mgr"]

    def _query(conn):
        row = conn.execute(
            "SELECT run_id, query, top_k, candidates, kept, sources, answer, elapsed_ms, created_at "
            "FROM retrieval_runs WHERE run_id = ?",
            [run_id],
        ).fetchone()
        if row is None:
            return None
        return {
            "run_id": row[0], "query": row[1], "top_k": row[2],
            "candidates": row[3], "kept": row[4],
            "sources": json.loads(row[5]), "answer": row[6],
            "elapsed_ms": row[7], "created_at": str(row[8]),
        }

    run = await conn_mgr.read(_query)
    if run is None:
        return JSONResponse({"error": "run not found"}, status_code=404)
    return JSONResponse(run)


routes = [
    Route("/health", health, methods=["GET"]),
    Route("/ask", ask, methods=["POST"]),
    Route("/reindex", reindex, methods=["POST"]),
    Route("/vault/stats", vault_stats, methods=["GET"]),
    Route("/draft/{draft_id}", apply_draft, methods=["POST"]),
    Route("/drafts", list_drafts, methods=["GET"]),
    Route("/runs", list_runs, methods=["GET"]),
    Route("/runs/{run_id}", get_run, methods=["GET"]),
]


async def lifespan(app: Starlette):
    from vaultagent.logging_config import get_logger
    logger = get_logger()
    logger.info("Initializing database...")
    config: Config = _app_state["config"]
    db_path = config.db_path

    db_dir = _os.path.dirname(db_path)
    if db_dir:
        _os.makedirs(db_dir, exist_ok=True)

    init_db(db_path)
    conn_mgr = ConnectionManager(db_path)

    embedder = LazyEmbedder(
        lambda: create_embedder(config),
        idle_timeout=config.embedder_idle_timeout,
    )

    graph = GraphRetriever(depth=config.graph_depth)
    retriever = HybridRetriever(
        FTSRetriever(), VectorRetriever(), graph,
        fts_weight=config.fts_weight,
        vec_weight=config.vector_weight,
        graph_weight=config.graph_weight,
    )
    llm = LLMProvider(config)

    logger.info("Starting file watcher on %s", config.vault_path)
    index_queue: asyncio.Queue[dict] = asyncio.Queue(maxsize=1000)
    observer = start_watcher(config.vault_path, index_queue)

    agent = KnowledgeAgent(retriever, embedder, llm, conn_mgr, index_queue)

    drafts_dir = _os.path.join(_os.path.dirname(config.vault_path), config.drafts_dir) if config.vault_path else config.drafts_dir
    writer = DraftWriter(drafts_dir=drafts_dir)
    _app_state["writer"] = writer

    _app_state["conn_mgr"] = conn_mgr
    _app_state["agent"] = agent
    _app_state["index_queue"] = index_queue
    _app_state["observer"] = observer
    _app_state["config"] = config

    async def _startup_scan():
        """Scan vault for unindexed or stale .md files on startup.
        Also injects vault_id into files missing it."""
        vault_path = config.vault_path

        # Get already-indexed notes
        def _get_indexed(conn):
            return conn.execute(
                "SELECT note_id, updated_at FROM notes"
            ).fetchall()
        indexed = {r[0]: r[1] for r in await conn_mgr.read(_get_indexed)}

        new_count = 0
        for root, dirs, files in _os.walk(vault_path):
            dirs[:] = [d for d in dirs if not d.startswith(".")]
            for f in files:
                if not f.endswith(".md"):
                    continue
                filepath = _os.path.join(root, f)
                try:
                    with open(filepath, "r", encoding="utf-8") as fh:
                        text = fh.read()
                except Exception:
                    continue

                fm, _ = _extract_frontmatter(text)
                vault_id = fm.get("vault_id", "")

                if not vault_id:
                    vault_id = str(uuid.uuid4())
                    # Inject into file
                    if text.startswith("---"):
                        new_text = text[:4] + f"vault_id: {vault_id}\n" + text[4:]
                    else:
                        new_text = f"---\nvault_id: {vault_id}\n---\n\n{text}"
                    try:
                        with open(filepath, "w", encoding="utf-8") as fh:
                            fh.write(new_text)
                    except Exception:
                        pass
                    index_queue.put_nowait({
                        "path": filepath, "action": "modified",
                        "ts": _time.time(),
                    })
                    new_count += 1
                else:
                    note_id = vault_id
                    file_mtime = _os.path.getmtime(filepath)
                    if note_id not in indexed:
                        index_queue.put_nowait({
                            "path": filepath, "action": "modified",
                            "ts": _time.time(),
                        })
                        new_count += 1
                    elif file_mtime > indexed[note_id].timestamp():
                        index_queue.put_nowait({
                            "path": filepath, "action": "modified",
                            "ts": _time.time(),
                        })
                        new_count += 1

        if new_count > 0:
            await agent._drain_queue()

    async def _auto_index():
        while True:
            await asyncio.sleep(7200)  # 2 hours
            if not index_queue.empty():
                await agent._drain_queue()

    async def _idle_unload_loop():
        """Periodically unload embedder model if idle beyond timeout."""
        while True:
            await asyncio.sleep(60)  # check every 60 seconds
            embedder.try_unload()

    # Run startup scan first, then begin periodic tasks
    asyncio.create_task(_startup_scan())
    bg_task = asyncio.create_task(_auto_index())
    unload_task = asyncio.create_task(_idle_unload_loop())

    logger.info(
        "VaultAgent started — vault=%s, port=%s, embedder=%s, llm=%s, idle_timeout=%ds",
        config.vault_path, config.server_port,
        config.embedding_provider, config.llm_local_model or config.llm_cloud_model,
        config.embedder_idle_timeout,
    )

    yield

    unload_task.cancel()
    try:
        await unload_task
    except asyncio.CancelledError:
        pass
    bg_task.cancel()
    try:
        await bg_task
    except asyncio.CancelledError:
        pass
    stop_watcher(observer)
    await conn_mgr.close()


def create_app(config: Config) -> Starlette:
    _app_state["config"] = config
    app = Starlette(routes=routes, lifespan=lifespan)
    return app
