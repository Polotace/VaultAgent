from datetime import datetime
from vaultagent.models.types import Note, Chunk, SearchResult, QueryRequest, QueryResponse


class TestNote:
    def test_note_creation(self):
        note = Note(
            note_id="abc123",
            path="daily/2024-01-01.md",
            title="2024-01-01",
            tags=["daily", "journal"],
            created_at=datetime(2024, 1, 1),
            updated_at=datetime(2024, 1, 2),
        )
        assert note.note_id == "abc123"
        assert note.path == "daily/2024-01-01.md"
        assert note.tags == ["daily", "journal"]

    def test_note_default_tags(self):
        note = Note(
            note_id="x", path="x", title="x",
            created_at=datetime.now(), updated_at=datetime.now(),
        )
        assert note.tags == []


class TestChunk:
    def test_chunk_creation(self):
        chunk = Chunk(
            chunk_id="c1",
            note_id="n1",
            content="Hello world",
            heading="Chapter 1",
            start_line=10,
            end_line=15,
        )
        assert chunk.content == "Hello world"
        assert chunk.heading == "Chapter 1"
        assert chunk.start_line == 10
        assert chunk.end_line == 15


class TestSearchResult:
    def test_search_result(self):
        chunk = Chunk(
            chunk_id="c1", note_id="n1", content="text",
        )
        sr = SearchResult(chunk=chunk, score=0.85, source="both")
        assert sr.score == 0.85
        assert sr.source == "both"
        assert sr.chunk.content == "text"


class TestQueryRequest:
    def test_query_request_defaults(self):
        req = QueryRequest(query="hello")
        assert req.query == "hello"
        assert req.top_k == 5

    def test_query_request_custom_top_k(self):
        req = QueryRequest(query="test", top_k=10)
        assert req.top_k == 10


class TestQueryResponse:
    def test_query_response(self):
        chunk = Chunk(
            chunk_id="c1", note_id="n1", content="text",
        )
        sr = SearchResult(chunk=chunk, score=0.9, source="vector")
        resp = QueryResponse(
            answer="回答",
            sources=[sr],
            elapsed_ms=123.4,
        )
        assert resp.answer == "回答"
        assert resp.elapsed_ms == 123.4
        assert len(resp.sources) == 1
        assert resp.sources[0].score == 0.9
        assert resp.sources[0].source == "vector"
