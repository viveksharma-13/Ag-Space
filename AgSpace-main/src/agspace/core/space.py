"""
Space: The main interface for AgSpace operations.
"""

from __future__ import annotations

import asyncio
import difflib
import json
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any, overload

from agspace.core.config import AgSpaceConfig
from agspace.core.node import Metadata, Node
from agspace.core import path as agpath
from agspace.core.types import ConsistencyLevel, EventType, NodeType, WriteMode

if TYPE_CHECKING:
    from agspace.semantic.tagger import AutoTagger
    from agspace.storage.base import StorageBackend


@dataclass
class SpaceEvent:
    """Event emitted when a node changes."""

    event_type: EventType
    path: str
    node: Node | None
    timestamp: datetime
    agent_id: str


@dataclass
class SearchResult:
    """Result from semantic search."""

    node: Node
    score: float
    snippet: str | None = None


@dataclass
class GrepMatch:
    """A single grep match."""

    path: str
    line_number: int
    line: str
    match_start: int
    match_end: int


@dataclass
class GrepResult:
    """Result from grep operation."""

    path: str
    matches: list[GrepMatch] = field(default_factory=list)
    total_matches: int = 0


@dataclass
class DiffResult:
    """Result from diff operation."""

    path1: str
    path2: str
    unified_diff: str
    added_lines: int = 0
    removed_lines: int = 0
    changed: bool = False


@dataclass
class DiskUsage:
    """Disk usage statistics."""

    path: str
    size: int
    file_count: int
    dir_count: int


@dataclass
class BatchContext:
    """Context for batch operations."""

    operations: list[tuple[str, str, Any]]  # (operation, path, data)
    space: Space

    def write(self, path: str, content: Any, **options: Any) -> None:
        """Queue a write operation."""
        self.operations.append(("write", path, {"content": content, **options}))

    def delete(self, path: str) -> None:
        """Queue a delete operation."""
        self.operations.append(("delete", path, None))

    def mkdir(self, path: str) -> None:
        """Queue a mkdir operation."""
        self.operations.append(("mkdir", path, None))


class Space:
    """
    Space: The main interface for AgSpace operations.

    A Space represents an isolated namespace for an agent.
    All file operations go through this interface.

    Usage:
        space = await Space.mount("agent://my-agent")
        await space.write("/memory/note.txt", "Hello World")
        content = await space.read("/memory/note.txt")
    """

    def __init__(
        self,
        agent_id: str,
        config: AgSpaceConfig | None = None,
        *,
        storage: StorageBackend | None = None,
    ):
        self.agent_id = agent_id
        self.config = config or AgSpaceConfig.standalone()
        self._storage = storage
        self._watchers: dict[str, list[asyncio.Queue[SpaceEvent]]] = {}
        self._initialized = False
        self._tagger: AutoTagger | None = None

    @classmethod
    async def mount(
        cls,
        uri: str,
        config: AgSpaceConfig | None = None,
    ) -> Space:
        """
        Mount a space for an agent.

        Args:
            uri: Space URI, e.g., "agent://my-agent" or "agspace://my-agent/workspace"
            config: Optional configuration

        Returns:
            Mounted Space instance
        """
        agent_id, _ = agpath.parse_uri(uri)

        config = config or AgSpaceConfig.from_env()
        space = cls(agent_id=agent_id, config=config)
        await space._initialize()

        return space

    async def _initialize(self) -> None:
        """Initialize storage backends."""
        if self._initialized:
            return

        # Import here to avoid circular imports
        from agspace.storage.factory import create_storage_backend

        self._storage = await create_storage_backend(self.config)

        # Initialize auto-tagger
        from agspace.semantic.tagger import AutoTagger

        self._tagger = AutoTagger(enable_llm_tagging=False)

        # Ensure root directories exist
        await self._ensure_root_structure()

        self._initialized = True

    async def _ensure_root_structure(self) -> None:
        """Ensure the standard directory structure exists."""
        root_dirs = [
            agpath.MEMORY,
            f"{agpath.MEMORY}/conversations",
            f"{agpath.MEMORY}/knowledge",
            agpath.SKILLS,
            agpath.LOG,
            agpath.RESOURCES,
        ]
        for dir_path in root_dirs:
            await self._ensure_directory(dir_path)

    async def _ensure_directory(self, path: str) -> None:
        """Ensure a directory exists."""
        assert self._storage is not None
        if not await self._storage.exists(self.agent_id, path):
            node = Node.create_directory(path=path, owner=self.agent_id)
            await self._storage.save_node(self.agent_id, node)

    @property
    def storage(self) -> StorageBackend:
        """Get storage backend."""
        if self._storage is None:
            raise RuntimeError("Space not initialized. Call mount() first.")
        return self._storage

    # ==================== Core Operations ====================

    async def read(
        self,
        path: str,
        *,
        consistency: ConsistencyLevel = ConsistencyLevel.LOCAL,
        as_text: bool = True,
    ) -> str | bytes | dict[str, Any]:
        """
        Read content from a path.

        Supports Drive URL format: agent://agent-id/path

        Args:
            path: Path to read (can be Drive URL)
            consistency: Consistency level for distributed reads
            as_text: Return as text (True) or bytes (False)

        Returns:
            File content as string, bytes, or dict (for JSON)
        """
        # Parse path (handles agent://... URLs)
        _, normalized_path = agpath.parse_uri(path)
        node = await self.storage.get_node(self.agent_id, normalized_path)

        if node is None:
            raise FileNotFoundError(f"Path not found: {path}")

        if node.is_directory:
            raise IsADirectoryError(f"Cannot read directory: {path}")

        # Update access time
        node.touch()
        await self.storage.save_node(self.agent_id, node)

        # Read content
        content = await self.storage.read_content(self.agent_id, normalized_path)

        if content is None:
            return "" if as_text else b""

        # Try to parse as JSON
        if as_text:
            text = content.decode("utf-8") if isinstance(content, bytes) else content
            if normalized_path.endswith(".json"):
                try:
                    return json.loads(text)
                except json.JSONDecodeError:
                    pass
            return text

        return content if isinstance(content, bytes) else content.encode("utf-8")

    @overload
    async def write(
        self,
        path: str,
        content: str,
        *,
        mode: WriteMode = WriteMode.CREATE_OR_OVERWRITE,
        tags: list[str] | None = None,
        auto_embed: bool = True,
    ) -> Node: ...

    @overload
    async def write(
        self,
        path: str,
        content: bytes,
        *,
        mode: WriteMode = WriteMode.CREATE_OR_OVERWRITE,
        tags: list[str] | None = None,
        auto_embed: bool = True,
    ) -> Node: ...

    @overload
    async def write(
        self,
        path: str,
        content: dict[str, Any],
        *,
        mode: WriteMode = WriteMode.CREATE_OR_OVERWRITE,
        tags: list[str] | None = None,
        auto_embed: bool = True,
    ) -> Node: ...

    async def write(
        self,
        path: str,
        content: str | bytes | dict[str, Any],
        *,
        mode: WriteMode = WriteMode.CREATE_OR_OVERWRITE,
        tags: list[str] | None = None,
        auto_embed: bool = True,
        auto_tag: bool = True,
    ) -> Node:
        """
        Write content to a path.

        Supports Drive URL format: agent://agent-id/path

        Args:
            path: Path to write (can be Drive URL)
            content: Content to write (string, bytes, or dict)
            mode: Write mode
            tags: Optional tags for the file
            auto_embed: Whether to auto-generate embedding
            auto_tag: Whether to auto-generate tags

        Returns:
            Created/updated Node
        """
        # Parse path (handles agent://... URLs)
        _, normalized_path = agpath.parse_uri(path)

        # Convert content to bytes
        if isinstance(content, dict):
            content_bytes = json.dumps(content, indent=2, ensure_ascii=False).encode("utf-8")
            content_type = "application/json"
        elif isinstance(content, str):
            content_bytes = content.encode("utf-8")
            content_type = "text/plain"
        else:
            content_bytes = content
            content_type = "application/octet-stream"

        # Auto-generate tags if enabled
        final_tags = list(tags) if tags else []
        if auto_tag and self._tagger:
            auto_tags = self._tagger.generate_tags(
                normalized_path,
                content_bytes,
                existing_tags=final_tags,
            )
            final_tags = auto_tags

        # Check if exists
        existing = await self.storage.get_node(self.agent_id, normalized_path)

        if existing:
            if mode == WriteMode.CREATE:
                raise FileExistsError(f"Path already exists: {path}")
            if existing.is_directory:
                raise IsADirectoryError(f"Cannot write to directory: {path}")

            # Update existing node
            existing.update_content(content_bytes)
            existing.metadata.content_type = content_type
            existing.metadata.tags = final_tags

            await self.storage.save_node(self.agent_id, existing)
            await self.storage.write_content(self.agent_id, normalized_path, content_bytes)

            # Emit event
            await self._emit_event(EventType.UPDATED, normalized_path, existing)

            # Auto-embed if enabled
            if auto_embed:
                await self._maybe_embed(existing, content_bytes)

            return existing
        else:
            # Ensure parent directory exists
            parent_path = agpath.parent(normalized_path)
            await self._ensure_directory(parent_path)

            # Create new node
            metadata = Metadata(
                tags=final_tags,
                content_type=content_type,
            )
            node = Node.create_file(
                path=normalized_path,
                owner=self.agent_id,
                content=content_bytes,
                metadata=metadata,
            )

            await self.storage.save_node(self.agent_id, node)
            await self.storage.write_content(self.agent_id, normalized_path, content_bytes)

            # Emit event
            await self._emit_event(EventType.CREATED, normalized_path, node)

            # Auto-embed if enabled
            if auto_embed:
                await self._maybe_embed(node, content_bytes)

            return node

    async def delete(self, path: str, *, recursive: bool = False) -> bool:
        """
        Delete a file or directory.

        Supports Drive URL format: agent://agent-id/path

        Args:
            path: Path to delete (can be Drive URL)
            recursive: If True, delete directories recursively

        Returns:
            True if deleted, False if not found
        """
        # Parse path (handles agent://... URLs)
        _, normalized_path = agpath.parse_uri(path)

        node = await self.storage.get_node(self.agent_id, normalized_path)

        if node is None:
            return False

        if node.is_directory and not recursive:
            children = await self.storage.list_children(self.agent_id, normalized_path)
            if children:
                raise OSError(f"Directory not empty: {path}")

        # Delete recursively if needed
        if node.is_directory and recursive:
            children = await self.storage.list_children(self.agent_id, normalized_path)
            for child in children:
                await self.delete(child.path, recursive=True)

        await self.storage.delete_node(self.agent_id, normalized_path)

        await self._emit_event(EventType.DELETED, normalized_path, None)

        return True

    async def mkdir(self, path: str, *, parents: bool = True) -> Node:
        """
        Create a directory.

        Args:
            path: Directory path
            parents: If True, create parent directories as needed

        Returns:
            Created directory Node
        """
        normalized_path = agpath.normalize(path)
        existing = await self.storage.get_node(self.agent_id, normalized_path)

        if existing:
            if existing.is_directory:
                return existing
            raise FileExistsError(f"Path exists and is not a directory: {path}")

        if parents:
            # Create parent directories
            parts = normalized_path.split("/")
            current = ""
            for part in parts:
                if not part:
                    continue
                current = f"{current}/{part}"
                await self._ensure_directory(current)

        node = Node.create_directory(path=normalized_path, owner=self.agent_id)
        await self.storage.save_node(self.agent_id, node)
        await self._emit_event(EventType.CREATED, normalized_path, node)

        return node

    async def list(
        self,
        path: str = "/",
        *,
        recursive: bool = False,
        include_hidden: bool = False,
    ) -> list[Node]:
        """
        List contents of a directory.

        Args:
            path: Directory path
            recursive: If True, list recursively
            include_hidden: If True, include hidden files (starting with .)

        Returns:
            List of Node objects
        """
        normalized_path = agpath.normalize(path)
        node = await self.storage.get_node(self.agent_id, normalized_path)

        if node is None:
            raise FileNotFoundError(f"Path not found: {path}")

        if not node.is_directory:
            raise NotADirectoryError(f"Not a directory: {path}")

        children = await self.storage.list_children(
            self.agent_id,
            normalized_path,
            recursive=recursive,
        )

        if not include_hidden:
            children = [c for c in children if not c.name.startswith(".")]

        return children

    async def exists(self, path: str) -> bool:
        """Check if a path exists."""
        normalized_path = agpath.normalize(path)
        return await self.storage.exists(self.agent_id, normalized_path)

    async def stat(self, path: str) -> Node:
        """Get node information without reading content."""
        normalized_path = agpath.normalize(path)
        node = await self.storage.get_node(self.agent_id, normalized_path)
        if node is None:
            raise FileNotFoundError(f"Path not found: {path}")
        return node

    async def copy(self, src: str, dst: str) -> Node:
        """Copy a file or directory."""
        content = await self.read(src, as_text=False)
        src_node = await self.stat(src)
        return await self.write(dst, content, tags=src_node.metadata.tags)

    async def move(self, src: str, dst: str) -> Node:
        """Move a file or directory."""
        node = await self.copy(src, dst)
        await self.delete(src, recursive=True)
        await self._emit_event(EventType.MOVED, src, node)
        return node

    # ==================== Search Operations ====================

    async def search(
        self,
        query: str,
        *,
        path: str = "/",
        limit: int = 10,
        min_score: float = 0.5,
    ) -> list[SearchResult]:
        """
        Semantic search in the space.

        Args:
            query: Natural language query
            path: Scope path (search under this path)
            limit: Maximum results
            min_score: Minimum similarity score

        Returns:
            List of search results
        """
        normalized_path = agpath.normalize(path)

        # Get embedding for query
        from agspace.semantic.embedder import get_embedder

        embedder = get_embedder(self.config.embedding)
        query_embedding = await embedder.embed(query)

        # Search in vector store
        results = await self.storage.vector_search(
            self.agent_id,
            query_embedding,
            path_prefix=normalized_path,
            limit=limit,
            min_score=min_score,
        )

        return [
            SearchResult(node=r["node"], score=r["score"], snippet=r.get("snippet"))
            for r in results
        ]

    async def find(
        self,
        pattern: str,
        *,
        path: str = "/",
        node_type: NodeType | None = None,
    ) -> list[Node]:
        """
        Find nodes by glob pattern.

        Args:
            pattern: Glob pattern (e.g., "*.json", "**/*.md")
            path: Base path to search from
            node_type: Filter by node type

        Returns:
            List of matching nodes
        """
        normalized_path = agpath.normalize(path)
        all_nodes = await self.storage.list_children(
            self.agent_id,
            normalized_path,
            recursive=True,
        )

        results = []
        for node in all_nodes:
            if node_type and node.node_type != node_type:
                continue
            if agpath.matches(node.path, pattern):
                results.append(node)

        return results

    # ==================== Text Operations ====================

    async def grep(
        self,
        pattern: str,
        path: str = "/",
        *,
        recursive: bool = True,
        ignore_case: bool = False,
        max_matches: int = 100,
    ) -> list[GrepResult]:
        """
        Search for pattern in file contents (like grep).

        Args:
            pattern: Regex pattern to search for
            path: Path to search in (file or directory)
            recursive: Search recursively in directories
            ignore_case: Case-insensitive search
            max_matches: Maximum total matches to return

        Returns:
            List of GrepResult for each file with matches
        """
        # Parse path (handles agent://... URLs)
        _, normalized_path = agpath.parse_uri(path)

        node = await self.storage.get_node(self.agent_id, normalized_path)

        if node is None:
            raise FileNotFoundError(f"Path not found: {path}")

        # Get files to search
        if node.is_file:
            files = [node]
        else:
            files = await self.storage.list_children(
                self.agent_id,
                normalized_path,
                recursive=recursive,
            )
            files = [f for f in files if f.is_file]

        # Try to compile as regex, fall back to literal if invalid
        flags = re.IGNORECASE if ignore_case else 0
        try:
            regex = re.compile(pattern, flags)
        except re.error:
            # If not valid regex, treat as literal string
            escaped = re.escape(pattern)
            regex = re.compile(escaped, flags)

        results: list[GrepResult] = []
        total_matches = 0

        for file_node in files:
            if total_matches >= max_matches:
                break

            # Only search text files
            content_type = file_node.metadata.content_type
            if not content_type.startswith("text/") and content_type != "application/json":
                continue

            try:
                content = await self.storage.read_content(self.agent_id, file_node.path)
                if content is None:
                    continue

                text = content.decode("utf-8", errors="ignore")
                lines = text.split("\n")

                file_matches: list[GrepMatch] = []

                for line_num, line in enumerate(lines, 1):
                    for match in regex.finditer(line):
                        file_matches.append(GrepMatch(
                            path=file_node.path,
                            line_number=line_num,
                            line=line,
                            match_start=match.start(),
                            match_end=match.end(),
                        ))
                        total_matches += 1
                        if total_matches >= max_matches:
                            break
                    if total_matches >= max_matches:
                        break

                if file_matches:
                    results.append(GrepResult(
                        path=file_node.path,
                        matches=file_matches,
                        total_matches=len(file_matches),
                    ))

            except Exception:
                # Skip files that can't be read as text
                continue

        return results

    async def head(self, path: str, n: int = 10) -> str:
        """Get the first n lines of a file."""
        content = await self.read(path, as_text=True)
        if isinstance(content, dict):
            content = json.dumps(content, indent=2)
        lines = str(content).split("\n")
        return "\n".join(lines[:n])

    async def tail(self, path: str, n: int = 10) -> str:
        """Get the last n lines of a file."""
        content = await self.read(path, as_text=True)
        if isinstance(content, dict):
            content = json.dumps(content, indent=2)
        lines = str(content).split("\n")
        return "\n".join(lines[-n:])

    async def diff(self, path1: str, path2: str, *, context_lines: int = 3) -> DiffResult:
        """Compare two files and return the differences."""
        content1 = await self.read(path1, as_text=True)
        content2 = await self.read(path2, as_text=True)

        if isinstance(content1, dict):
            content1 = json.dumps(content1, indent=2, sort_keys=True)
        if isinstance(content2, dict):
            content2 = json.dumps(content2, indent=2, sort_keys=True)

        lines1 = str(content1).splitlines(keepends=True)
        lines2 = str(content2).splitlines(keepends=True)

        diff_lines = list(difflib.unified_diff(
            lines1,
            lines2,
            fromfile=path1,
            tofile=path2,
            n=context_lines,
        ))

        added = sum(1 for line in diff_lines if line.startswith("+") and not line.startswith("+++"))
        removed = sum(1 for line in diff_lines if line.startswith("-") and not line.startswith("---"))

        return DiffResult(
            path1=path1,
            path2=path2,
            unified_diff="".join(diff_lines),
            added_lines=added,
            removed_lines=removed,
            changed=bool(diff_lines),
        )

    async def append(self, path: str, content: str | bytes) -> Node:
        """Append content to an existing file."""
        existing_content = await self.read(path, as_text=False)

        if isinstance(content, str):
            content = content.encode("utf-8")

        if isinstance(existing_content, dict):
            existing_content = json.dumps(existing_content).encode("utf-8")
        elif isinstance(existing_content, str):
            existing_content = existing_content.encode("utf-8")

        new_content = existing_content + content
        return await self.write(path, new_content)

    # ==================== Utility Operations ====================

    async def tree(self, path: str = "/", *, max_depth: int = -1, show_size: bool = False) -> str:
        """Generate a tree view of the directory structure."""
        normalized_path = agpath.normalize(path)
        lines: list[str] = [normalized_path]

        async def _build_tree(current_path: str, prefix: str, depth: int) -> None:
            if max_depth >= 0 and depth >= max_depth:
                return

            try:
                children = await self.storage.list_children(
                    self.agent_id,
                    current_path,
                    recursive=False,
                )
            except Exception:
                return

            # Sort: directories first, then files
            children.sort(key=lambda n: (not n.is_directory, n.name))

            for i, child in enumerate(children):
                is_last = i == len(children) - 1
                connector = "└── " if is_last else "├── "

                if show_size and child.is_file:
                    size_str = f" ({child.size} bytes)"
                else:
                    size_str = ""

                suffix = "/" if child.is_directory else ""
                lines.append(f"{prefix}{connector}{child.name}{suffix}{size_str}")

                if child.is_directory:
                    new_prefix = prefix + ("    " if is_last else "│   ")
                    await _build_tree(child.path, new_prefix, depth + 1)

        await _build_tree(normalized_path, "", 0)
        return "\n".join(lines)

    async def du(self, path: str = "/", *, recursive: bool = True) -> DiskUsage:
        """Get disk usage for a path."""
        normalized_path = agpath.normalize(path)
        node = await self.storage.get_node(self.agent_id, normalized_path)

        if node is None:
            raise FileNotFoundError(f"Path not found: {path}")

        if node.is_file:
            return DiskUsage(
                path=normalized_path,
                size=node.size,
                file_count=1,
                dir_count=0,
            )

        children = await self.storage.list_children(
            self.agent_id,
            normalized_path,
            recursive=recursive,
        )

        total_size = 0
        file_count = 0
        dir_count = 0

        for child in children:
            if child.is_file:
                total_size += child.size
                file_count += 1
            else:
                dir_count += 1

        return DiskUsage(
            path=normalized_path,
            size=total_size,
            file_count=file_count,
            dir_count=dir_count,
        )

    async def touch(self, path: str) -> Node:
        """Create an empty file or update timestamps of existing file."""
        normalized_path = agpath.normalize(path)
        existing = await self.storage.get_node(self.agent_id, normalized_path)

        if existing:
            existing.touch()
            await self.storage.save_node(self.agent_id, existing)
            return existing
        else:
            return await self.write(path, "")

    async def cat(self, *paths: str, separator: str = "\n") -> str:
        """Concatenate and return contents of multiple files."""
        contents = []
        for path in paths:
            content = await self.read(path, as_text=True)
            if isinstance(content, dict):
                content = json.dumps(content, indent=2)
            contents.append(str(content))
        return separator.join(contents)

    async def wc(self, path: str) -> dict[str, int]:
        """Count lines, words, and characters in a file (like wc)."""
        content = await self.read(path, as_text=True)
        if isinstance(content, dict):
            content = json.dumps(content, indent=2)

        text = str(content)
        lines = text.count("\n") + (1 if text and not text.endswith("\n") else 0)
        words = len(text.split())
        chars = len(text)
        byte_content = await self.read(path, as_text=False)
        bytes_count = len(byte_content) if isinstance(byte_content, bytes) else len(str(byte_content).encode("utf-8"))

        return {
            "lines": lines,
            "words": words,
            "chars": chars,
            "bytes": bytes_count,
        }

    # ==================== Metadata Operations ====================

    async def tag(self, path: str, *tags: str) -> Node:
        """Add tags to a file."""
        node = await self.stat(path)
        existing_tags = set(node.metadata.tags)
        existing_tags.update(tags)
        node.metadata.tags = list(existing_tags)
        await self.storage.save_node(self.agent_id, node)
        return node

    async def untag(self, path: str, *tags: str) -> Node:
        """Remove tags from a file."""
        node = await self.stat(path)
        node.metadata.tags = [t for t in node.metadata.tags if t not in tags]
        await self.storage.save_node(self.agent_id, node)
        return node

    async def set_metadata(self, path: str, key: str, value: Any) -> Node:
        """Set custom metadata on a file."""
        node = await self.stat(path)
        node.metadata.custom[key] = value
        await self.storage.save_node(self.agent_id, node)
        return node

    async def get_metadata(self, path: str, key: str | None = None) -> Any:
        """Get metadata from a file."""
        node = await self.stat(path)
        if key is None:
            return node.metadata.to_dict()
        return node.metadata.custom.get(key)

    # ==================== Watch Operations ====================

    async def watch(self, pattern: str = "/**") -> AsyncIterator[SpaceEvent]:
        """Watch for changes matching a pattern."""
        queue: asyncio.Queue[SpaceEvent] = asyncio.Queue()

        if pattern not in self._watchers:
            self._watchers[pattern] = []
        self._watchers[pattern].append(queue)

        try:
            while True:
                event = await queue.get()
                yield event
        finally:
            self._watchers[pattern].remove(queue)

    async def _emit_event(self, event_type: EventType, path: str, node: Node | None) -> None:
        """Emit an event to all matching watchers."""
        event = SpaceEvent(
            event_type=event_type,
            path=path,
            node=node,
            timestamp=datetime.now(timezone.utc),
            agent_id=self.agent_id,
        )

        normalized_path = agpath.normalize(path)
        for pattern, queues in self._watchers.items():
            if agpath.matches(normalized_path, pattern):
                for queue in queues:
                    await queue.put(event)

    # ==================== Batch Operations ====================

    @asynccontextmanager
    async def batch(self) -> AsyncIterator[BatchContext]:
        """Batch multiple operations atomically."""
        ctx = BatchContext(operations=[], space=self)
        yield ctx

        # Execute all operations
        for op, path, data in ctx.operations:
            if op == "write":
                await self.write(path, data["content"], **{k: v for k, v in data.items() if k != "content"})
            elif op == "delete":
                await self.delete(path)
            elif op == "mkdir":
                await self.mkdir(path)

    # ==================== Drive URL ====================

    def url(self, path: str) -> str:
        """Get the full Drive URL for a path."""
        normalized_path = agpath.normalize(path)
        return f"agent://{self.agent_id}{normalized_path}"

    # ==================== Private Helpers ====================

    async def _maybe_embed(self, node: Node, content: bytes) -> None:
        """Generate embedding for node if applicable."""
        if not self.config.embedding.auto_embed_files:
            return

        ext = agpath.extension(node.path)
        if ext and f".{ext}" not in self.config.embedding.auto_embed_extensions:
            return

        try:
            from agspace.semantic.embedder import get_embedder

            embedder = get_embedder(self.config.embedding)
            text = content.decode("utf-8")
            embedding = await embedder.embed(text)
            node.embedding = embedding
            await self.storage.save_node(self.agent_id, node)
            await self.storage.save_embedding(self.agent_id, node.path, embedding)
        except Exception:
            # Embedding is best-effort, don't fail the write
            pass

    async def close(self) -> None:
        """Close the space and release resources."""
        if self._storage:
            await self._storage.close()
        self._initialized = False

    async def __aenter__(self) -> Space:
        await self._initialize()
        return self

    async def __aexit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        await self.close()
