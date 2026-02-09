"""
Configuration for AgSpace.
"""

from __future__ import annotations

import os
from typing import Any

from pydantic import BaseModel, Field


class PostgresConfig(BaseModel):
    """PostgreSQL configuration."""

    url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/agspace"
    pool_size: int = 10
    max_overflow: int = 20


class MinioConfig(BaseModel):
    """MinIO/S3 configuration for /resources."""

    endpoint: str = "http://localhost:9000"
    bucket: str = "agspace"
    access_key: str = "minioadmin"
    secret_key: str = "minioadmin"
    region: str = "us-east-1"
    use_ssl: bool = False


class BlobConfig(BaseModel):
    """Local blob storage configuration for /memory, /skills, /log."""

    data_dir: str = "./data/blobs"


class EmbeddingConfig(BaseModel):
    """Configuration for embedding generation."""

    provider: str = "openai"  # openai, local, mock
    model: str = "text-embedding-3-small"
    api_key: str | None = None
    base_url: str | None = None
    dimension: int = 1536
    batch_size: int = 100

    # Auto-embed settings
    auto_embed_files: bool = True
    auto_embed_extensions: list[str] = Field(
        default_factory=lambda: [".txt", ".md", ".json", ".yaml", ".yml"]
    )


class AgSpaceConfig(BaseModel):
    """Main configuration for AgSpace."""

    # Storage backends
    postgres: PostgresConfig = Field(default_factory=PostgresConfig)
    minio: MinioConfig = Field(default_factory=MinioConfig)
    blob: BlobConfig = Field(default_factory=BlobConfig)

    # Embedding
    embedding: EmbeddingConfig = Field(default_factory=EmbeddingConfig)

    @classmethod
    def default(
        cls,
        postgres_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/agspace",
        minio_endpoint: str = "http://localhost:9000",
        blob_dir: str = "./data/blobs",
    ) -> AgSpaceConfig:
        """Create default configuration."""
        return cls(
            postgres=PostgresConfig(url=postgres_url),
            minio=MinioConfig(endpoint=minio_endpoint),
            blob=BlobConfig(data_dir=blob_dir),
        )

    @classmethod
    def from_env(cls) -> AgSpaceConfig:
        """Create configuration from environment variables."""
        return cls(
            postgres=PostgresConfig(
                url=os.getenv(
                    "AGSPACE_POSTGRES_URL",
                    "postgresql+asyncpg://postgres:postgres@localhost:5432/agspace",
                ),
                pool_size=int(os.getenv("AGSPACE_POSTGRES_POOL_SIZE", "10")),
            ),
            minio=MinioConfig(
                endpoint=os.getenv("AGSPACE_MINIO_ENDPOINT", "http://localhost:9000"),
                bucket=os.getenv("AGSPACE_MINIO_BUCKET", "agspace"),
                access_key=os.getenv("AGSPACE_MINIO_ACCESS_KEY", "minioadmin"),
                secret_key=os.getenv("AGSPACE_MINIO_SECRET_KEY", "minioadmin"),
            ),
            blob=BlobConfig(
                data_dir=os.getenv("AGSPACE_BLOB_DIR", "./data/blobs"),
            ),
            embedding=EmbeddingConfig(
                provider=os.getenv("AGSPACE_EMBEDDING_PROVIDER", "openai"),
                api_key=os.getenv("OPENAI_API_KEY"),
                dimension=int(os.getenv("AGSPACE_EMBEDDING_DIM", "1536")),
            ),
        )

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return self.model_dump()

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AgSpaceConfig:
        """Create from dictionary."""
        return cls.model_validate(data)
