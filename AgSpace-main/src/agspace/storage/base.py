"""
Base storage backend interface.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from agspace.core.node import Node
from agspace.core.types import Embedding


class StorageBackend(ABC):
    """
    Abstract base class for storage backends.

    A storage backend handles:
    - Node metadata storage and retrieval
    - Blob content storage and retrieval
    - Vector embeddings storage and search
    """

    # ==================== Node Operations ====================

    @abstractmethod
    async def get_node(self, agent_id: str, path: str) -> Node | None:
        """Get a node by path."""
        ...

    @abstractmethod
    async def save_node(self, agent_id: str, node: Node) -> None:
        """Save a node."""
        ...

    @abstractmethod
    async def delete_node(self, agent_id: str, path: str) -> bool:
        """Delete a node. Returns True if deleted."""
        ...

    @abstractmethod
    async def exists(self, agent_id: str, path: str) -> bool:
        """Check if a path exists."""
        ...

    @abstractmethod
    async def list_children(
        self,
        agent_id: str,
        path: str,
        *,
        recursive: bool = False,
    ) -> list[Node]:
        """List children of a directory."""
        ...

    # ==================== Content Operations ====================

    @abstractmethod
    async def read_content(self, agent_id: str, path: str) -> bytes | None:
        """Read file content."""
        ...

    @abstractmethod
    async def write_content(self, agent_id: str, path: str, content: bytes) -> None:
        """Write file content."""
        ...

    @abstractmethod
    async def delete_content(self, agent_id: str, path: str) -> bool:
        """Delete file content."""
        ...

    # ==================== Vector Operations ====================

    @abstractmethod
    async def save_embedding(
        self,
        agent_id: str,
        path: str,
        embedding: Embedding,
    ) -> None:
        """Save embedding for a node."""
        ...

    @abstractmethod
    async def vector_search(
        self,
        agent_id: str,
        query_embedding: Embedding,
        *,
        path_prefix: str = "/",
        limit: int = 10,
        min_score: float = 0.5,
    ) -> list[dict[str, Any]]:
        """
        Search for similar nodes by vector.

        Returns:
            List of dicts with 'node', 'score', and optionally 'snippet'
        """
        ...

    # ==================== Lifecycle ====================

    @abstractmethod
    async def initialize(self) -> None:
        """Initialize the storage backend."""
        ...

    @abstractmethod
    async def close(self) -> None:
        """Close the storage backend."""
        ...

