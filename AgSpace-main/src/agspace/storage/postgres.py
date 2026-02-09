"""
PostgreSQL storage backend with pgvector support.
"""

from __future__ import annotations

import json
from typing import Any

from agspace.core.node import Node
from agspace.core.types import Embedding
from agspace.storage.base import StorageBackend


class PostgresStorage(StorageBackend):
    """
    PostgreSQL storage backend with pgvector for embeddings.

    Uses:
    - PostgreSQL for metadata storage
    - pgvector extension for vector similarity search
    """

    def __init__(
        self,
        connection_string: str,
        *,
        embedding_dim: int = 1536,
        pool_size: int = 10,
        max_overflow: int = 20,
    ) -> None:
        self.connection_string = connection_string
        self.embedding_dim = embedding_dim
        self.pool_size = pool_size
        self.max_overflow = max_overflow
        self._engine: Any = None
        self._session_factory: Any = None

    async def initialize(self) -> None:
        """Initialize PostgreSQL connection and tables."""
        from sqlalchemy import text
        from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

        self._engine = create_async_engine(
            self.connection_string,
            pool_size=self.pool_size,
            max_overflow=self.max_overflow,
            echo=False,
        )

        self._session_factory = async_sessionmaker(
            self._engine,
            class_=AsyncSession,
            expire_on_commit=False,
        )

        # Create tables
        async with self._engine.begin() as conn:
            # Enable pgvector extension
            await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))

            # Create nodes table
            # Note: DDL statements don't support parameters, so we use f-string
            await conn.execute(text(f"""
                CREATE TABLE IF NOT EXISTS nodes (
                    agent_id TEXT NOT NULL,
                    path TEXT NOT NULL,
                    data JSONB NOT NULL,
                    embedding vector({self.embedding_dim}),
                    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
                    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
                    PRIMARY KEY (agent_id, path)
                )
            """))

            # Create index for vector search
            await conn.execute(text("""
                CREATE INDEX IF NOT EXISTS idx_nodes_embedding
                ON nodes USING ivfflat (embedding vector_cosine_ops)
                WITH (lists = 100)
            """))

            # Create index for path prefix queries
            await conn.execute(text("""
                CREATE INDEX IF NOT EXISTS idx_nodes_agent_path
                ON nodes (agent_id, path text_pattern_ops)
            """))

    async def close(self) -> None:
        """Close the connection pool."""
        if self._engine:
            await self._engine.dispose()
            self._engine = None

    def _get_session(self) -> Any:
        """Get a new session."""
        return self._session_factory()

    # ==================== Node Operations ====================

    async def get_node(self, agent_id: str, path: str) -> Node | None:
        """Get a node by path."""
        from sqlalchemy import text

        async with self._get_session() as session:
            result = await session.execute(
                text("SELECT data FROM nodes WHERE agent_id = :agent_id AND path = :path"),
                {"agent_id": agent_id, "path": path},
            )
            row = result.fetchone()
            if row:
                return Node.from_dict(row[0])
            return None

    async def save_node(self, agent_id: str, node: Node) -> None:
        """Save a node."""
        from sqlalchemy import text

        data = json.dumps(node.to_dict())

        async with self._get_session() as session:
            await session.execute(
                text("""
                    INSERT INTO nodes (agent_id, path, data, updated_at)
                    VALUES (:agent_id, :path, CAST(:data AS jsonb), NOW())
                    ON CONFLICT (agent_id, path)
                    DO UPDATE SET data = CAST(EXCLUDED.data AS jsonb), updated_at = NOW()
                """),
                {"agent_id": agent_id, "path": node.path, "data": data},
            )
            await session.commit()

    async def delete_node(self, agent_id: str, path: str) -> bool:
        """Delete a node."""
        from sqlalchemy import text

        async with self._get_session() as session:
            result = await session.execute(
                text("DELETE FROM nodes WHERE agent_id = :agent_id AND path = :path"),
                {"agent_id": agent_id, "path": path},
            )
            await session.commit()
            return result.rowcount > 0

    async def exists(self, agent_id: str, path: str) -> bool:
        """Check if a path exists."""
        from sqlalchemy import text

        async with self._get_session() as session:
            result = await session.execute(
                text("SELECT 1 FROM nodes WHERE agent_id = :agent_id AND path = :path"),
                {"agent_id": agent_id, "path": path},
            )
            return result.fetchone() is not None

    async def list_children(
        self,
        agent_id: str,
        path: str,
        *,
        recursive: bool = False,
    ) -> list[Node]:
        """List children of a directory."""
        from sqlalchemy import text

        path = path.rstrip("/")
        prefix = path + "/"

        async with self._get_session() as session:
            result = await session.execute(
                text("""
                    SELECT data FROM nodes
                    WHERE agent_id = :agent_id AND path LIKE :prefix AND path != :path
                    ORDER BY path
                """),
                {"agent_id": agent_id, "prefix": prefix + "%", "path": path},
            )

            children = []
            for row in result.fetchall():
                node = Node.from_dict(row[0])
                if recursive:
                    children.append(node)
                else:
                    # Check if direct child
                    relative = node.path[len(prefix):]
                    if "/" not in relative:
                        children.append(node)

            return children

    # ==================== Content Operations ====================
    # Content is stored in MinIO, these are stubs

    async def read_content(self, agent_id: str, path: str) -> bytes | None:
        """Read file content - delegated to blob storage."""
        raise NotImplementedError("Content is stored in MinIO")

    async def write_content(self, agent_id: str, path: str, content: bytes) -> None:
        """Write file content - delegated to blob storage."""
        raise NotImplementedError("Content is stored in MinIO")

    async def delete_content(self, agent_id: str, path: str) -> bool:
        """Delete file content - delegated to blob storage."""
        raise NotImplementedError("Content is stored in MinIO")

    # ==================== Vector Operations ====================

    async def save_embedding(
        self,
        agent_id: str,
        path: str,
        embedding: Embedding,
    ) -> None:
        """Save embedding for a node."""
        from sqlalchemy import text

        embedding_str = "[" + ",".join(str(x) for x in embedding) + "]"

        async with self._get_session() as session:
            await session.execute(
                text("""
                    UPDATE nodes
                    SET embedding = CAST(:embedding AS vector)
                    WHERE agent_id = :agent_id AND path = :path
                """),
                {"agent_id": agent_id, "path": path, "embedding": embedding_str},
            )
            await session.commit()

    async def vector_search(
        self,
        agent_id: str,
        query_embedding: Embedding,
        *,
        path_prefix: str = "/",
        limit: int = 10,
        min_score: float = 0.5,
    ) -> list[dict[str, Any]]:
        """Search for similar nodes by vector using pgvector."""
        from sqlalchemy import text

        embedding_str = "[" + ",".join(str(x) for x in query_embedding) + "]"
        prefix = path_prefix.rstrip("/") + "/" if path_prefix != "/" else "/"

        async with self._get_session() as session:
            result = await session.execute(
                text("""
                    SELECT data, 1 - (embedding <=> CAST(:embedding AS vector)) AS score
                    FROM nodes
                    WHERE agent_id = :agent_id
                      AND (path LIKE :prefix OR path = :path_prefix)
                      AND embedding IS NOT NULL
                    ORDER BY embedding <=> CAST(:embedding AS vector)
                    LIMIT :limit
                """),
                {
                    "agent_id": agent_id,
                    "embedding": embedding_str,
                    "prefix": prefix + "%",
                    "path_prefix": path_prefix,
                    "limit": limit,
                },
            )

            results = []
            for row in result.fetchall():
                data, score = row
                if score >= min_score:
                    node = Node.from_dict(data)
                    results.append({
                        "node": node,
                        "score": float(score),
                        "snippet": None,
                    })

            return results

