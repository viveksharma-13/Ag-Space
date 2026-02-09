"""
Node: The fundamental unit in AgSpace file system.
"""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from agspace.core.types import ContentHash, Embedding, NodeId, NodeType


@dataclass
class Metadata:
    """Metadata associated with a node."""

    tags: list[str] = field(default_factory=list)
    content_type: str = "application/octet-stream"
    encoding: str = "utf-8"
    custom: dict[str, Any] = field(default_factory=dict)

    # Semantic metadata
    summary: str | None = None
    keywords: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "tags": self.tags,
            "content_type": self.content_type,
            "encoding": self.encoding,
            "custom": self.custom,
            "summary": self.summary,
            "keywords": self.keywords,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Metadata:
        return cls(
            tags=data.get("tags", []),
            content_type=data.get("content_type", "application/octet-stream"),
            encoding=data.get("encoding", "utf-8"),
            custom=data.get("custom", {}),
            summary=data.get("summary"),
            keywords=data.get("keywords", []),
        )


@dataclass
class Node:
    """
    A Node represents any entity in the AgSpace file system.

    Everything is a Node - files, directories, links, streams.
    """

    id: NodeId
    path: str
    node_type: NodeType
    owner: str  # Agent ID

    # Content info
    content_hash: ContentHash | None = None
    size: int = 0

    # Metadata
    metadata: Metadata = field(default_factory=Metadata)

    # Semantic embedding for search
    embedding: Embedding | None = None

    # Timestamps
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    accessed_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    # Permissions (Unix-like: rwxrwxrwx)
    permissions: int = 0o644

    # For links
    target_path: str | None = None

    # For directories
    children_count: int = 0

    # Distributed metadata
    shard_id: str | None = None
    version: int = 1
    vector_clock: dict[str, int] = field(default_factory=dict)

    @classmethod
    def create_file(
        cls,
        path: str,
        owner: str,
        content: bytes | None = None,
        metadata: Metadata | None = None,
    ) -> Node:
        """Create a new file node."""
        content_hash = None
        size = 0
        if content:
            content_hash = hashlib.sha256(content).hexdigest()
            size = len(content)

        return cls(
            id=str(uuid.uuid4()),
            path=path,
            node_type=NodeType.FILE,
            owner=owner,
            content_hash=content_hash,
            size=size,
            metadata=metadata or Metadata(),
        )

    @classmethod
    def create_directory(
        cls,
        path: str,
        owner: str,
        metadata: Metadata | None = None,
    ) -> Node:
        """Create a new directory node."""
        return cls(
            id=str(uuid.uuid4()),
            path=path,
            node_type=NodeType.DIRECTORY,
            owner=owner,
            metadata=metadata or Metadata(),
            permissions=0o755,
        )

    @classmethod
    def create_link(
        cls,
        path: str,
        target_path: str,
        owner: str,
        metadata: Metadata | None = None,
    ) -> Node:
        """Create a new symbolic link node."""
        return cls(
            id=str(uuid.uuid4()),
            path=path,
            node_type=NodeType.LINK,
            owner=owner,
            target_path=target_path,
            metadata=metadata or Metadata(),
        )

    @property
    def name(self) -> str:
        """Get the name (last component) of the path."""
        return self.path.rstrip("/").split("/")[-1]

    @property
    def parent_path(self) -> str:
        """Get the parent directory path."""
        parts = self.path.rstrip("/").rsplit("/", 1)
        return parts[0] if len(parts) > 1 else "/"

    @property
    def is_file(self) -> bool:
        return self.node_type == NodeType.FILE

    @property
    def is_directory(self) -> bool:
        return self.node_type == NodeType.DIRECTORY

    @property
    def is_link(self) -> bool:
        return self.node_type == NodeType.LINK

    def update_content(self, content: bytes) -> None:
        """Update content hash and size."""
        self.content_hash = hashlib.sha256(content).hexdigest()
        self.size = len(content)
        self.updated_at = datetime.now(timezone.utc)
        self.version += 1

    def touch(self) -> None:
        """Update access time."""
        self.accessed_at = datetime.now(timezone.utc)

    def to_dict(self) -> dict[str, Any]:
        """Serialize node to dictionary."""
        return {
            "id": self.id,
            "path": self.path,
            "node_type": self.node_type.value,
            "owner": self.owner,
            "content_hash": self.content_hash,
            "size": self.size,
            "metadata": self.metadata.to_dict(),
            "embedding": self.embedding,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            "accessed_at": self.accessed_at.isoformat(),
            "permissions": self.permissions,
            "target_path": self.target_path,
            "children_count": self.children_count,
            "shard_id": self.shard_id,
            "version": self.version,
            "vector_clock": self.vector_clock,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Node:
        """Deserialize node from dictionary."""
        return cls(
            id=data["id"],
            path=data["path"],
            node_type=NodeType(data["node_type"]),
            owner=data["owner"],
            content_hash=data.get("content_hash"),
            size=data.get("size", 0),
            metadata=Metadata.from_dict(data.get("metadata", {})),
            embedding=data.get("embedding"),
            created_at=datetime.fromisoformat(data["created_at"]) if "created_at" in data else datetime.now(timezone.utc),
            updated_at=datetime.fromisoformat(data["updated_at"]) if "updated_at" in data else datetime.now(timezone.utc),
            accessed_at=datetime.fromisoformat(data["accessed_at"]) if "accessed_at" in data else datetime.now(timezone.utc),
            permissions=data.get("permissions", 0o644),
            target_path=data.get("target_path"),
            children_count=data.get("children_count", 0),
            shard_id=data.get("shard_id"),
            version=data.get("version", 1),
            vector_clock=data.get("vector_clock", {}),
        )

