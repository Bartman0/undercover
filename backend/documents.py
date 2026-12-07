"""The policy wording and the claims manual, split into their numbered sections."""

import re
from typing import Any

from backend.store import DATA

DOCUMENTS = {
    "wording": ("Policy wording", DATA / "policy_wording.md"),
    "manual": ("Claims manual", DATA / "claims_manual.md"),
}


def sections(document: str) -> list[dict[str, Any]]:
    """Split one document into its `##` sections, with the bold-led notes as topics."""
    name, path = DOCUMENTS[document]
    found = []
    for part in re.split(r"^## ", path.read_text(), flags=re.MULTILINE)[1:]:
        title, _, body = part.partition("\n")
        found.append(
            {
                "document": document,
                "name": name,
                "section": title.split(".")[0],
                "title": title,
                "topics": re.findall(r"^\*\*(.+?)\.\*\*", body, flags=re.MULTILINE),
                "text": f"## {title}\n{body}".strip(),
            }
        )
    return found


def all_sections() -> list[dict[str, Any]]:
    """Every section of both documents."""
    return [s for document in DOCUMENTS for s in sections(document)]


def search(query: str) -> list[dict[str, Any]]:
    """The sections that hold every word of the query, with the lines that match."""
    words = query.lower().split()
    return [
        {key: s[key] for key in ("document", "name", "section", "title")}
        | {
            "lines": [
                line[:300]
                for line in s["text"].splitlines()
                if any(w in line.lower() for w in words)
            ][:3]
        }
        for s in all_sections()
        if words and all(w in s["text"].lower() for w in words)
    ]
