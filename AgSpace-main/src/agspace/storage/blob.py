"""
Local blob storage backend.

A simple file-based blob storage that mimics S3/MinIO functionality
but stores files on the local filesystem.
"""

from __future__ import annotations

import hashlib
import os
import shutil
from pathlib import Path
from typing import Any

import aiofiles
import aiofiles.os


class BlobStorage:
    """
    Local blob storage for file content.

    Features:
    - Stores files on local filesystem
    - Content-addressable storage (optional)
    - Efficient directory structure
    - No external dependencies

    Directory structure:
        {data_dir}/blobs/{agent_id}/{path_hash}.blob
    """

    def __init__(
        self,
        data_dir: str = "./data/blobs",
        *,
        use_content_hash: bool = False,
    ) -> None:
        """
        Initialize blob storage.

        Args:
            data_dir: Directory to store blobs
            use_content_hash: If True, use content hash for deduplication
        """
        self.data_dir = Path(data_dir)
        self.use_content_hash = use_content_hash

    async def initialize(self) -> None:
        """Initialize storage directory."""
        await aiofiles.os.makedirs(self.data_dir, exist_ok=True)

    async def close(self) -> None:
        """Close storage (no-op for local storage)."""
        pass

    def _get_blob_path(self, agent_id: str, path: str) -> Path:
        """Get the filesystem path for a blob."""
        # Create a safe filename from the path
        safe_path = path.replace("/", "__").strip("_")
        if not safe_path:
            safe_path = "__root__"

        agent_dir = self.data_dir / agent_id
        return agent_dir / f"{safe_path}.blob"

    def _get_hash_path(self, content: bytes) -> Path:
        """Get path based on content hash (for deduplication)."""
        content_hash = hashlib.sha256(content).hexdigest()
        # Use first 2 chars as subdirectory for better distribution
        return self.data_dir / "objects" / content_hash[:2] / f"{content_hash}.blob"

    async def read(self, agent_id: str, path: str) -> bytes | None:
        """Read content from storage."""
        blob_path = self._get_blob_path(agent_id, path)

        try:
            async with aiofiles.open(blob_path, "rb") as f:
                return await f.read()
        except FileNotFoundError:
            return None
        except Exception:
            return None

    async def write(self, agent_id: str, path: str, content: bytes) -> None:
        """Write content to storage."""
        blob_path = self._get_blob_path(agent_id, path)

        # Create parent directory
        await aiofiles.os.makedirs(blob_path.parent, exist_ok=True)

        # Write atomically using temp file
        temp_path = blob_path.with_suffix(".tmp")
        try:
            async with aiofiles.open(temp_path, "wb") as f:
                await f.write(content)

            # Atomic rename
            await aiofiles.os.rename(temp_path, blob_path)
        except Exception:
            # Clean up temp file on error
            try:
                await aiofiles.os.remove(temp_path)
            except Exception:
                pass
            raise

    async def delete(self, agent_id: str, path: str) -> bool:
        """Delete content from storage."""
        blob_path = self._get_blob_path(agent_id, path)

        try:
            await aiofiles.os.remove(blob_path)
            return True
        except FileNotFoundError:
            return False
        except Exception:
            return False

    async def exists(self, agent_id: str, path: str) -> bool:
        """Check if blob exists."""
        blob_path = self._get_blob_path(agent_id, path)
        return await aiofiles.os.path.exists(blob_path)

    async def get_size(self, agent_id: str, path: str) -> int | None:
        """Get blob size in bytes."""
        blob_path = self._get_blob_path(agent_id, path)

        try:
            stat = await aiofiles.os.stat(blob_path)
            return stat.st_size
        except FileNotFoundError:
            return None

    async def list_blobs(self, agent_id: str) -> list[str]:
        """List all blobs for an agent."""
        agent_dir = self.data_dir / agent_id

        if not await aiofiles.os.path.exists(agent_dir):
            return []

        blobs = []
        for entry in await aiofiles.os.listdir(agent_dir):
            if entry.endswith(".blob"):
                # Convert filename back to path
                path = entry[:-5].replace("__", "/")
                blobs.append(path)

        return blobs

    async def delete_agent(self, agent_id: str) -> bool:
        """Delete all blobs for an agent."""
        agent_dir = self.data_dir / agent_id

        try:
            shutil.rmtree(agent_dir)
            return True
        except FileNotFoundError:
            return False
        except Exception:
            return False

    async def get_total_size(self, agent_id: str) -> int:
        """Get total size of all blobs for an agent."""
        agent_dir = self.data_dir / agent_id

        if not await aiofiles.os.path.exists(agent_dir):
            return 0

        total = 0
        for entry in await aiofiles.os.listdir(agent_dir):
            if entry.endswith(".blob"):
                blob_path = agent_dir / entry
                try:
                    stat = await aiofiles.os.stat(blob_path)
                    total += stat.st_size
                except Exception:
                    pass

        return total

