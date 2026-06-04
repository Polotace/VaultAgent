from vaultagent.chunker.parser import parse_markdown


def test_split_by_headings():
    text = """# Title

Content under title.

## Section 1

Section 1 content here.

### Sub 1.1

Sub section content.

## Section 2

Section 2 content.
"""
    tags, chunks = parse_markdown(text, "note-1")
    assert len(chunks) >= 3
    headings = [c.heading for c in chunks]
    assert any("Title" in h for h in headings)
    assert any("Section 1" in h for h in headings)


def test_extracts_frontmatter_tags():
    text = """---
tags: [python, duckdb]
---

# My Note

Some content here.
"""
    tags, chunks = parse_markdown(text, "note-1")
    assert "python" in tags
    assert "duckdb" in tags


def test_chunk_ids_are_deterministic():
    text = "# Note\nContent here."
    _, chunks1 = parse_markdown(text, "note-1")
    _, chunks2 = parse_markdown(text, "note-1")
    assert chunks1[0].chunk_id == chunks2[0].chunk_id


def test_long_paragraph_is_split():
    text = "# Note\n" + ("word " * 3000) + "\n"
    _, chunks = parse_markdown(text, "note-1")
    assert len(chunks) >= 2
