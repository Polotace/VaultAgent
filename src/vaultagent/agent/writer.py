import os
import uuid
import re
import yaml
from datetime import datetime, timezone


DRAFT_TEMPLATE = """---
draft_id: "{draft_id}"
note_id: "{note_id}"
note_path: "{note_path}"
created_at: "{created_at}"
status: "pending"
---

{suggestions}
"""


class DraftWriter:
    def __init__(self, drafts_dir: str = ".ai/drafts"):
        self._drafts_dir = drafts_dir

    def _ensure_dir(self):
        os.makedirs(self._drafts_dir, exist_ok=True)

    def generate_draft(self, note_id: str, note_path: str,
                       suggestions: str) -> str:
        self._ensure_dir()
        draft_id = str(uuid.uuid4())
        created_at = datetime.now(timezone.utc).isoformat()
        safe_path = note_path.replace("\\", "/")
        content = DRAFT_TEMPLATE.format(
            draft_id=draft_id,
            note_id=note_id,
            note_path=safe_path,
            created_at=created_at,
            suggestions=suggestions,
        )
        draft_path = os.path.join(self._drafts_dir, f"{draft_id}.md")
        with open(draft_path, "w", encoding="utf-8") as f:
            f.write(content)
        return draft_id

    def _read_draft(self, draft_id: str) -> tuple[dict, str, str]:
        path = os.path.join(self._drafts_dir, f"{draft_id}.md")
        if not os.path.exists(path):
            raise FileNotFoundError(f"Draft not found: {draft_id}")
        with open(path, "r", encoding="utf-8") as f:
            text = f.read()
        if not text.startswith("---"):
            raise ValueError("Draft missing frontmatter")
        end = text.find("---", 3)
        fm = yaml.safe_load(text[3:end]) or {}
        body = text[end + 3:]
        return fm, body, path

    def apply_draft(self, draft_id: str):
        fm, body, draft_path = self._read_draft(draft_id)
        if fm.get("status") == "applied":
            return
        note_path = fm["note_path"]
        if not os.path.exists(note_path):
            raise FileNotFoundError(f"Target note not found: {note_path}")

        with open(note_path, "r", encoding="utf-8") as f:
            note_content = f.read()

        modified = note_content
        for line in body.strip().split("\n"):
            link_match = re.match(
                r"- \*\*Add `\[\[([^\]]+)\]\]` in Section `([^`]+)`\*\*", line
            )
            if link_match:
                target = link_match.group(1)
                section = link_match.group(2)
                modified = self._insert_link_under_section(modified, target, section)

            tag_match = re.match(r"- `(#[-\w]+)`", line)
            if tag_match:
                tag = tag_match.group(1)
                modified = self._append_tag(modified, tag)

        if modified != note_content:
            with open(note_path, "w", encoding="utf-8") as f:
                f.write(modified)

        self._update_status(draft_path, fm, "applied")

    def list_pending(self) -> list[str]:
        self._ensure_dir()
        pending: list[str] = []
        if not os.path.isdir(self._drafts_dir):
            return pending
        for f in os.listdir(self._drafts_dir):
            if not f.endswith(".md"):
                continue
            path = os.path.join(self._drafts_dir, f)
            with open(path, "r", encoding="utf-8") as fh:
                text = fh.read()
            if 'status: "pending"' in text or "status: pending" in text:
                pending.append(f[:-3])
        return pending

    def _insert_link_under_section(self, content: str, target: str,
                                   section: str) -> str:
        if section.startswith("#"):
            pattern = rf"^{re.escape(section)}\s*$"
        else:
            pattern = rf"^(#+\s+{re.escape(section)}\s*)$"
        section_re = re.compile(pattern, re.MULTILINE)
        m = section_re.search(content)
        if not m:
            return content
        insert_at = m.end()
        link_line = f"\n[[{target}]]\n"
        return content[:insert_at] + link_line + content[insert_at:]

    def _append_tag(self, content: str, tag: str) -> str:
        fm_match = re.match(r"^---\n(.*?)\n---", content, re.DOTALL)
        if not fm_match:
            return content
        fm_text = fm_match.group(1)
        if "tags:" in fm_text:
            tag_line = re.search(r"^tags:\s*\[(.*?)\]", fm_text, re.MULTILINE)
            if tag_line:
                existing = tag_line.group(1)
                new_tags = existing + f", {tag.lstrip('#')}"
                content = content.replace(tag_line.group(0),
                                          f"tags: [{new_tags}]")
        return content

    def _update_status(self, path: str, fm: dict, new_status: str):
        fm["status"] = new_status
        with open(path, "r", encoding="utf-8") as f:
            text = f.read()
        end = text.find("---", 3)
        new_fm = yaml.dump(fm, default_flow_style=False, allow_unicode=True)
        new_text = f"---\n{new_fm}---{text[end + 3:]}"
        with open(path, "w", encoding="utf-8") as f:
            f.write(new_text)
