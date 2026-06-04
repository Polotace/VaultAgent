import re
import uuid

import yaml

from vaultagent.models.types import Chunk

UUID_NAMESPACE = uuid.UUID("6ba7b810-9dad-11d1-80b4-00c04fd430c8")
MAX_CHUNK_CHARS = 2400  # ~800 tokens at 3 chars/token
OVERLAP_CHARS = 200

_WIKI_LINK_RE = re.compile(r"\[\[([^\]|#]+)(?:[|#][^\]]+)?\]\]")
_MD_LINK_RE = re.compile(r"\[([^\]]*)\]\(([^)]+\.md)\)")

def _make_id(*parts: str) -> str:
    return str(uuid.uuid5(UUID_NAMESPACE, "|".join(parts)))


def _split_long_text(
    text: str, heading: str, vault_id: str, chunk_idx: int
) -> list[Chunk]:
    # Try to split on sentence boundaries first.
    sentences = re.split(r"(?<=[。！？.!?])\s+", text)
    # If no sentence boundaries were found, fall back to splitting by
    # MAX_CHUNK_CHARS directly.
    if len(sentences) == 1:
        chunks: list[Chunk] = []
        start = 0
        while start < len(text):
            end = min(start + MAX_CHUNK_CHARS, len(text))
            chunk_text = text[start:end].strip()
            if chunk_text:
                chunk_id = _make_id(vault_id, str(chunk_idx))
                chunks.append(
                    Chunk(
                        chunk_id=chunk_id,
                        note_id=vault_id,
                        content=chunk_text,
                        heading=heading,
                        start_line=0,
                        end_line=0,
                    )
                )
                chunk_idx += 1
            start = end - OVERLAP_CHARS if end < len(text) else end
        return chunks

    chunks = []
    current = ""
    for sent in sentences:
        if len(current) + len(sent) > MAX_CHUNK_CHARS and current:
            chunk_id = _make_id(vault_id, str(chunk_idx))
            chunks.append(
                Chunk(
                    chunk_id=chunk_id,
                    note_id=vault_id,
                    content=current.strip(),
                    heading=heading,
                    start_line=0,
                    end_line=0,
                )
            )
            chunk_idx += 1
            current = (
                current[-OVERLAP_CHARS:] + sent
                if len(current) >= OVERLAP_CHARS
                else sent
            )
        else:
            current += sent
    if current.strip():
        chunk_id = _make_id(vault_id, str(chunk_idx))
        chunks.append(
            Chunk(
                chunk_id=chunk_id,
                note_id=vault_id,
                content=current.strip(),
                heading=heading,
                start_line=0,
                end_line=0,
            )
        )
    return chunks


def extract_links(text: str) -> list[tuple[str, str]]:
    """Extract internal links from markdown text.
    Returns list of (target, type) where type is "wiki" or "md".
    """
    links: list[tuple[str, str]] = []
    for m in _WIKI_LINK_RE.finditer(text):
        links.append((m.group(1).strip(), "wiki"))
    for m in _MD_LINK_RE.finditer(text):
        links.append((m.group(2), "md"))
    return links


def _extract_frontmatter(text: str) -> tuple[dict, str]:
    if not text.startswith("---"):
        return {}, text
    end = text.find("---", 3)
    if end == -1:
        return {}, text
    try:
        fm = yaml.safe_load(text[3:end])
    except yaml.YAMLError:
        fm = {}
    return (fm or {}), text[end + 3 :]


def parse_markdown(
    text: str, filepath: str
) -> tuple[str, list[str], list[Chunk]]:
    fm, body = _extract_frontmatter(text)
    vault_id = fm.get("vault_id", "")
    if not vault_id:
        vault_id = str(uuid.uuid4())

    tags = fm.get("tags", [])
    if isinstance(tags, str):
        tags = [t.strip() for t in tags.strip("[]").split(",")]

    sections = re.split(r"^(#{1,6}\s+.+)$", body, flags=re.MULTILINE)
    chunks: list[Chunk] = []
    chunk_idx = 0
    heading_stack: list[str] = []

    for i, part in enumerate(sections):
        part = part.strip()
        if not part:
            continue
        if re.match(r"^#{1,6}\s+", part):
            level = len(re.match(r"^(#+)", part).group(1))
            title = part.lstrip("#").strip()
            heading_stack = heading_stack[: level - 1] + [title]
        else:
            heading_path = " > ".join(heading_stack) if heading_stack else ""
            sub_chunks = _split_long_text(part, heading_path, vault_id, chunk_idx)
            chunks.extend(sub_chunks)
            chunk_idx += len(sub_chunks)

    if not chunks:
        heading_path = " > ".join(heading_stack) if heading_stack else ""
        chunk_id = _make_id(vault_id, "0")
        chunks = [
            Chunk(
                chunk_id=chunk_id,
                note_id=vault_id,
                content=body.strip() or text.strip(),
                heading=heading_path,
                start_line=0,
                end_line=0,
            )
        ]

    return vault_id, tags, chunks
