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
