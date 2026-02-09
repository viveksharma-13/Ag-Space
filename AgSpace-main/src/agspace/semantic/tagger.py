"""
Auto-tagging based on file extension and path.
"""

from __future__ import annotations


# Extension to tag mapping
EXTENSION_TAGS: dict[str, list[str]] = {
    ".md": ["markdown", "document"],
    ".txt": ["text", "document"],
    ".json": ["json", "data"],
    ".yaml": ["yaml", "config"],
    ".yml": ["yaml", "config"],
    ".py": ["python", "code"],
    ".js": ["javascript", "code"],
    ".ts": ["typescript", "code"],
    ".log": ["log"],
    ".png": ["image"],
    ".jpg": ["image"],
    ".pdf": ["document"],
}


class AutoTagger:
    """Automatically generates tags for files."""

    def __init__(self, enable_llm_tagging: bool = False) -> None:
        self.enable_llm_tagging = enable_llm_tagging

    def generate_tags(
        self,
        path: str,
        content: bytes | None = None,
        existing_tags: list[str] | None = None,
    ) -> list[str]:
        """Generate tags based on path and content."""
        tags = set(existing_tags or [])

        # Extension-based tags
        if "." in path.split("/")[-1]:
            ext = "." + path.rsplit(".", 1)[-1].lower()
            if ext in EXTENSION_TAGS:
                tags.update(EXTENSION_TAGS[ext])

        # Path-based tags
        if "/memory" in path:
            tags.add("memory")
        if "/skills" in path:
            tags.add("skill")
        if "/resources" in path:
            tags.add("resource")
        if "/log" in path:
            tags.add("log")

        return sorted(tags)


_tagger: AutoTagger | None = None


def get_tagger() -> AutoTagger:
    """Get the global tagger instance."""
    global _tagger
    if _tagger is None:
        _tagger = AutoTagger()
    return _tagger
