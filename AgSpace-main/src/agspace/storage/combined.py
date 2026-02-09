"""
Combined storage backend: PostgreSQL + MinIO.

Storage routing:
- /memory, /skills, /log -> PostgreSQL (metadata + pgvector)
- /resources -> MinIO (blob storage)
"""

from __future__ import annotations

from typing import Any

from agspace.core.node import Node
from agspace.core.types import Embedding
from agspace.storage.base import StorageBackend
from agspace.storage.blob import BlobStorage
from agspace.storage.minio import MinioStorage
from agspace.storage.postgres import PostgresStorage


class CombinedStorage(StorageBackend):
    """
    Combined storage using PostgreSQL and MinIO.

    Routing:
    - /memory, /skills, /log -> PostgreSQL (metadata + pgvector)
    - /resources -> MinIO (S3-compatible blob storage)

    PostgreSQL stores:
    - Node metadata (JSON)
    - Vector embeddings (pgvector)
    - File content for /memory, /skills, /log (in JSONB or blob table)

    MinIO stores:
    - File content for /resources (images, PDFs, etc.)
    """

    def __init__(
        self,
        postgres_url: str,
        minio_endpoint: str = "http://localhost:9000",
        minio_bucket: str = "agspace",
        minio_access_key: str = "minioadmin",
        minio_secret_key: str = "minioadmin",
        *,
        blob_dir: str = "./data/blobs",
        embedding_dim: int = 1536,
        pool_size: int = 10,
    ) -> None:
        self._postgres = PostgresStorage(
            connection_string=postgres_url,
            embedding_dim=embedding_dim,
            pool_size=pool_size,
        )

        self._minio = MinioStorage(
            endpoint=minio_endpoint,
            bucket=minio_bucket,
            access_key=minio_access_key,
            secret_key=minio_secret_key,
        )

        # Local blob storage for /memory, /skills, /log content
        self._blob = BlobStorage(data_dir=blob_dir)

    def _is_resource_path(self, path: str) -> bool:
        """Check if path is under /resources."""
        return path.startswith("/resources") or path == "/resources"

    async def initialize(self) -> None:
        """Initialize all storage backends."""
        await self._postgres.initialize()
        await self._minio.initialize()
        await self._blob.initialize()

    async def close(self) -> None:
        """Close all connections."""
        await self._postgres.close()
        await self._minio.close()
        await self._blob.close()

    # ==================== Node Operations ====================

    async def get_node(self, agent_id: str, path: str) -> Node | None:
        """Get node from PostgreSQL."""
        return await self._postgres.get_node(agent_id, path)

    async def save_node(self, agent_id: str, node: Node) -> None:
        """Save node to PostgreSQL."""
        await self._postgres.save_node(agent_id, node)

    async def delete_node(self, agent_id: str, path: str) -> bool:
        """Delete node from PostgreSQL."""
        result = await self._postgres.delete_node(agent_id, path)

        # Also delete content
        if self._is_resource_path(path):
            await self._minio.delete(agent_id, path)
        else:
            await self._blob.delete(agent_id, path)

        return result

    async def exists(self, agent_id: str, path: str) -> bool:
        """Check if path exists."""
        return await self._postgres.exists(agent_id, path)

    async def list_children(
        self,
        agent_id: str,
        path: str,
        *,
        recursive: bool = False,
    ) -> list[Node]:
        """List children from PostgreSQL."""
        return await self._postgres.list_children(agent_id, path, recursive=recursive)

    # ==================== Content Operations ====================

    async def read_content(self, agent_id: str, path: str) -> bytes | None:
        """
        Read content.
        - /resources -> MinIO
        - Others -> Local blob
        """
        if self._is_resource_path(path):
            return await self._minio.read(agent_id, path)
        else:
            return await self._blob.read(agent_id, path)

    async def write_content(self, agent_id: str, path: str, content: bytes) -> None:
        """
        Write content.
        - /resources -> MinIO
        - Others -> Local blob
        """
        if self._is_resource_path(path):
            await self._minio.write(agent_id, path, content)
        else:
            await self._blob.write(agent_id, path, content)

    async def delete_content(self, agent_id: str, path: str) -> bool:
        """
        Delete content.
        - /resources -> MinIO
        - Others -> Local blob
        """
        if self._is_resource_path(path):
            return await self._minio.delete(agent_id, path)
        else:
            return await self._blob.delete(agent_id, path)

    # ==================== Vector Operations ====================

    async def save_embedding(
        self,
        agent_id: str,
        path: str,
        embedding: Embedding,
    ) -> None:
        """Save embedding to PostgreSQL (pgvector)."""
        await self._postgres.save_embedding(agent_id, path, embedding)

    async def vector_search(
        self,
        agent_id: str,
        query_embedding: Embedding,
        *,
        path_prefix: str = "/",
        limit: int = 10,
        min_score: float = 0.5,
    ) -> list[dict[str, Any]]:
        """Vector search using pgvector."""
        return await self._postgres.vector_search(
            agent_id,
            query_embedding,
            path_prefix=path_prefix,
            limit=limit,
            min_score=min_score,
        )
