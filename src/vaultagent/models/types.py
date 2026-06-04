from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

SourceKind = Literal["fts", "vector", "both"]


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
