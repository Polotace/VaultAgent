from vaultagent.chunker.parser import extract_links, parse_markdown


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
    vault_id, tags, chunks = parse_markdown(text, "note-1")
    assert vault_id is not None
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
    vault_id, tags, chunks = parse_markdown(text, "note-1")
    assert vault_id is not None
    assert "python" in tags
    assert "duckdb" in tags


def test_chunk_ids_are_deterministic():
    text = """---
vault_id: abc-123
---
# Note
Content here."""
    _, _, chunks1 = parse_markdown(text, "/path/to/note.md")
    _, _, chunks2 = parse_markdown(text, "/path/to/note.md")
    assert chunks1[0].chunk_id == chunks2[0].chunk_id


def test_long_paragraph_is_split():
    text = "# Note\n" + ("word " * 3000) + "\n"
    _, _, chunks = parse_markdown(text, "note-1")
    assert len(chunks) >= 2


def test_parse_returns_vault_id_when_present():
    text = """---
vault_id: abc-123-def
tags: [python]
---
# My Note
Content here.
"""
    vault_id, tags, chunks = parse_markdown(text, "/path/to/note.md")
    assert vault_id == "abc-123-def"
    assert "python" in tags
    assert len(chunks) == 1


def test_parse_generates_vault_id_when_missing():
    text = """---
tags: [python]
---
# My Note
Content here.
"""
    vault_id, tags, chunks = parse_markdown(text, "/path/to/note.md")
    assert vault_id is not None
    assert len(vault_id) == 36
    assert "python" in tags


def test_extract_wiki_links():
    text = "See [[Target Note]] and [[Other|Alias]] and [[Third#Heading]]."
    links = extract_links(text)
    assert len(links) == 3
    assert links[0] == ("Target Note", "wiki")


def test_extract_md_links():
    text = "See [the docs](subdir/doc.md) and [guide](../guide.md)."
    links = extract_links(text)
    assert len(links) == 2
    assert links[0] == ("subdir/doc.md", "md")


def test_extract_md_links_ignores_external():
    text = "[external](https://example.com) [image](img.png) [markdown](note.md)"
    links = extract_links(text)
    assert len(links) == 1
    assert links[0] == ("note.md", "md")
