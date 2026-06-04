import tempfile
import os
import pytest
from vaultagent.storage.schema import init_db
from vaultagent.storage.connection import ConnectionManager
from vaultagent.retriever.graph import GraphRetriever


@pytest.fixture
async def conn_mgr():
    db_path = tempfile.mktemp(suffix=".db")
    init_db(db_path)
    mgr = ConnectionManager(db_path)
    await mgr.write(lambda c: c.execute(
        "INSERT INTO notes VALUES "
        "('n1', '/a.md', 'A', [], now(), now()), "
        "('n2', '/b.md', 'B', [], now(), now()), "
        "('n3', '/c.md', 'C', [], now(), now())"
    ))
    await mgr.write(lambda c: c.execute(
        "INSERT INTO chunks VALUES "
        "('c1', 'n1', 'content A', '', 0, 0), "
        "('c2', 'n2', 'content B', '', 0, 0), "
        "('c3', 'n3', 'content C', '', 0, 0)"
    ))
    await mgr.write(lambda c: c.execute(
        "INSERT INTO links VALUES "
        "('n1', 'n2', 'wiki', ''), "
        "('n2', 'n3', 'wiki', ''), "
        "('n1', 'n3', 'wiki', '')"
    ))
    yield mgr
    await mgr.close()
    if os.path.exists(db_path):
        os.unlink(db_path)


@pytest.mark.asyncio
async def test_graph_retrieves_direct_neighbors(conn_mgr):
    gr = GraphRetriever(depth=1)
    scores = await gr.search(conn_mgr, ["n1"])
    score_map = dict(scores)
    assert "c2" in score_map
    assert "c3" in score_map
    assert score_map["c2"] == 1.0  # depth=1 neighbor, weight = 1.0 / (2**0)


@pytest.mark.asyncio
async def test_graph_empty_seeds(conn_mgr):
    gr = GraphRetriever()
    scores = await gr.search(conn_mgr, [])
    assert scores == []


@pytest.mark.asyncio
async def test_graph_excludes_seed_notes(conn_mgr):
    gr = GraphRetriever(depth=1)
    scores = await gr.search(conn_mgr, ["n1"])
    score_map = dict(scores)
    assert "c1" not in score_map  # n1 is seed, excluded
