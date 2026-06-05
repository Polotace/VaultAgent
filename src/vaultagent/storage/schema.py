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
    note_id    TEXT NOT NULL,
    content    TEXT NOT NULL,
    heading    TEXT DEFAULT '',
    start_line INTEGER NOT NULL DEFAULT 0,
    end_line   INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS embeddings (
    chunk_id TEXT PRIMARY KEY,
    vector   FLOAT[1024] NOT NULL,
    model    TEXT NOT NULL DEFAULT 'bge-m3'
);

CREATE TABLE IF NOT EXISTS links (
    from_note TEXT NOT NULL,
    to_note   TEXT NOT NULL,
    link_type TEXT DEFAULT 'wiki',
    context   TEXT DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_links_from ON links(from_note);
CREATE INDEX IF NOT EXISTS idx_links_to ON links(to_note);

CREATE TABLE IF NOT EXISTS retrieval_runs (
    run_id     TEXT PRIMARY KEY,
    query      TEXT NOT NULL,
    top_k      INT DEFAULT 5,
    candidates INT DEFAULT 0,
    kept       INT DEFAULT 0,
    sources    TEXT DEFAULT '[]',
    answer     TEXT DEFAULT '',
    draft_id   TEXT DEFAULT '',
    elapsed_ms REAL DEFAULT 0,
    created_at TIMESTAMP DEFAULT now()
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
