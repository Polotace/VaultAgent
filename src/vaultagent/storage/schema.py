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
