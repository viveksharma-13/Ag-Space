"""
Embedding generation for AgSpace.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from agspace.core.config import EmbeddingConfig
from agspace.core.types import Embedding


class Embedder(ABC):
    """Abstract base class for embedding generators."""

    @abstractmethod
    async def embed(self, text: str) -> Embedding:
        """Generate embedding for a single text."""
        ...

    @abstractmethod
    async def embed_batch(self, texts: list[str]) -> list[Embedding]:
        """Generate embeddings for multiple texts."""
        ...


class OpenAIEmbedder(Embedder):
    """OpenAI-based embedder."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str = "text-embedding-3-small",
        base_url: str | None = None,
        batch_size: int = 100,
    ):
        self.api_key = api_key
        self.model = model
        self.base_url = base_url
        self.batch_size = batch_size
        self._client: Any = None

    def _get_client(self) -> Any:
        """Get or create OpenAI client."""
        if self._client is None:
            from openai import AsyncOpenAI

            self._client = AsyncOpenAI(
                api_key=self.api_key,
                base_url=self.base_url,
            )
        return self._client

    async def embed(self, text: str) -> Embedding:
        """Generate embedding for a single text."""
        client = self._get_client()
        response = await client.embeddings.create(model=self.model, input=text)
        return response.data[0].embedding

    async def embed_batch(self, texts: list[str]) -> list[Embedding]:
        """Generate embeddings for multiple texts."""
        client = self._get_client()
        embeddings = []
        for i in range(0, len(texts), self.batch_size):
            batch = texts[i : i + self.batch_size]
            response = await client.embeddings.create(model=self.model, input=batch)
            embeddings.extend([d.embedding for d in response.data])
        return embeddings


class MockEmbedder(Embedder):
    """Mock embedder for testing (no API needed)."""

    def __init__(self, dim: int = 1536):
        self.dim = dim

    async def embed(self, text: str) -> Embedding:
        """Generate a deterministic mock embedding."""
        import hashlib

        h = hashlib.sha256(text.encode()).hexdigest()
        embedding = []
        for i in range(0, min(len(h), self.dim * 2), 2):
            val = int(h[i : i + 2], 16) / 255.0 * 2 - 1
            embedding.append(val)
        while len(embedding) < self.dim:
            embedding.append(0.0)
        norm = sum(x * x for x in embedding) ** 0.5
        if norm > 0:
            embedding = [x / norm for x in embedding]
        return embedding[: self.dim]

    async def embed_batch(self, texts: list[str]) -> list[Embedding]:
        """Generate mock embeddings for multiple texts."""
        return [await self.embed(text) for text in texts]


_embedders: dict[str, Embedder] = {}


def get_embedder(config: EmbeddingConfig) -> Embedder:
    """Get or create an embedder based on configuration."""
    cache_key = f"{config.provider}:{config.model}"

    if cache_key not in _embedders:
        if config.provider == "openai":
            _embedders[cache_key] = OpenAIEmbedder(
                api_key=config.api_key,
                model=config.model,
                base_url=config.base_url,
                batch_size=config.batch_size,
            )
        elif config.provider == "mock":
            _embedders[cache_key] = MockEmbedder(dim=config.dimension)
        else:
            raise ValueError(f"Unknown embedding provider: {config.provider}")

    return _embedders[cache_key]
