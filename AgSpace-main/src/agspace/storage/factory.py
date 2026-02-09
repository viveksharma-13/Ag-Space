"""
Factory for creating storage backends.
"""

from __future__ import annotations

from agspace.core.config import AgSpaceConfig
from agspace.storage.base import StorageBackend


async def create_storage_backend(config: AgSpaceConfig) -> StorageBackend:
    """
    Create a storage backend based on configuration.

    Uses combined storage:
    - PostgreSQL + pgvector for /memory, /skills, /log
    - MinIO for /resources

    Args:
        config: AgSpace configuration

    Returns:
        Initialized StorageBackend instance
    """
    from agspace.storage.combined import CombinedStorage

    backend = CombinedStorage(
        postgres_url=config.postgres.url,
        minio_endpoint=config.minio.endpoint,
        minio_bucket=config.minio.bucket,
        minio_access_key=config.minio.access_key,
        minio_secret_key=config.minio.secret_key,
        blob_dir=config.blob.data_dir,
        embedding_dim=config.embedding.dimension,
        pool_size=config.postgres.pool_size,
    )
    await backend.initialize()
    return backend
