"""
Path utilities for AgSpace.
"""

from __future__ import annotations

import fnmatch
import re
from urllib.parse import urlparse


# Standard directories
MEMORY = "/memory"
SKILLS = "/skills"
LOG = "/log"
RESOURCES = "/resources"


def normalize(path: str) -> str:
    """Normalize a path."""
    if not path:
        return "/"
    if not path.startswith("/"):
        path = "/" + path
    if path != "/" and path.endswith("/"):
        path = path.rstrip("/")
    path = re.sub(r"/+", "/", path)
    
    # Resolve . and ..
    parts = []
    for part in path.split("/"):
        if part == "..":
            if parts:
                parts.pop()
        elif part and part != ".":
            parts.append(part)
    return "/" + "/".join(parts) if parts else "/"


def parent(path: str) -> str:
    """Get parent directory path."""
    path = normalize(path)
    if path == "/":
        return "/"
    parts = path.rsplit("/", 1)
    return parts[0] if parts[0] else "/"


def name(path: str) -> str:
    """Get file name from path."""
    path = normalize(path)
    return path.rstrip("/").split("/")[-1] or "/"


def extension(path: str) -> str | None:
    """Get file extension."""
    n = name(path)
    if "." in n:
        return n.rsplit(".", 1)[-1]
    return None


def matches(path: str, pattern: str) -> bool:
    """Check if path matches a glob pattern."""
    path = normalize(path)
    if "**" in pattern:
        regex = pattern.replace("**", ".*").replace("*", "[^/]*")
        return bool(re.match(f"^{regex}$", path))
    return fnmatch.fnmatch(path, pattern)


def join(*parts: str) -> str:
    """Join path parts."""
    if not parts:
        return "/"
    result = parts[0]
    for part in parts[1:]:
        if part.startswith("/"):
            result = part
        else:
            result = result.rstrip("/") + "/" + part
    return normalize(result)


def parse_uri(uri: str) -> tuple[str, str]:
    """
    Parse a URI into (agent_id, path).
    
    Examples:
        agent://my-agent/memory/note.txt -> ("my-agent", "/memory/note.txt")
        /memory/note.txt -> ("default", "/memory/note.txt")
    """
    if "://" in uri:
        parsed = urlparse(uri)
        agent_id = parsed.netloc or "default"
        path = normalize(parsed.path or "/")
        return agent_id, path
    return "default", normalize(uri)
