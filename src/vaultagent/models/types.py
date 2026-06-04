from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

SourceKind = Literal["fts", "vector", "graph", "both", "all"]


@dataclass
class Note:
    note_id: str
    path: str
    title: str
    tags: list[str] = field(default_factory=list)
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)


@dataclass
class Chunk:
    chunk_id: str
    note_id: str
    content: str
    heading: str = ""
    start_line: int = 0
    end_line: int = 0


@dataclass(frozen=True)
class SearchResult:
    chunk: Chunk
    score: float
    source: SourceKind


@dataclass(frozen=True)
class QueryRequest:
    query: str
    top_k: int = 5


@dataclass(frozen=True)
class QueryResponse:
    answer: str
    sources: list[SearchResult]
    elapsed_ms: float
    draft_id: str = ""


@dataclass(frozen=True)
class Link:
    from_note: str
    to_note: str
    link_type: Literal["wiki", "md"]
    context: str = ""


@dataclass
class Draft:
    draft_id: str
    note_id: str
    note_path: str
    created_at: datetime = field(default_factory=datetime.now)
    status: Literal["pending", "applied"] = "pending"
    suggestions: str = ""
