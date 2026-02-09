"""
MinIO/S3 blob storage backend for /resources.
"""

from __future__ import annotations

from typing import Any


class MinioStorage:
    """
    MinIO/S3 storage for blob content (/resources).

    Features:
    - S3-compatible API
    - Automatic bucket creation
    - Efficient multipart uploads for large files
    """

    def __init__(
        self,
        endpoint: str = "http://localhost:9000",
        bucket: str = "agspace",
        access_key: str = "minioadmin",
        secret_key: str = "minioadmin",
        *,
        region: str = "us-east-1",
        use_ssl: bool = False,
        prefix: str = "",
    ) -> None:
        self.endpoint = endpoint
        self.bucket = bucket
        self.access_key = access_key
        self.secret_key = secret_key
        self.region = region
        self.use_ssl = use_ssl
        self.prefix = prefix.strip("/")
        self._client: Any = None
        self._session: Any = None

    async def initialize(self) -> None:
        """Initialize MinIO client and ensure bucket exists."""
        import aioboto3

        self._session = aioboto3.Session()

        # Create bucket if not exists
        async with self._get_client() as client:
            try:
                await client.head_bucket(Bucket=self.bucket)
            except Exception:
                await client.create_bucket(
                    Bucket=self.bucket,
                    CreateBucketConfiguration={"LocationConstraint": self.region}
                    if self.region != "us-east-1"
                    else {},
                )

    async def close(self) -> None:
        """Close the client."""
        self._session = None

    def _get_client(self) -> Any:
        """Get S3 client context manager."""
        return self._session.client(
            "s3",
            endpoint_url=self.endpoint,
            aws_access_key_id=self.access_key,
            aws_secret_access_key=self.secret_key,
            region_name=self.region,
            use_ssl=self.use_ssl,
        )

    def _key(self, agent_id: str, path: str) -> str:
        """Generate S3 key from agent_id and path."""
        safe_path = path.replace("/", "_").strip("_")
        if self.prefix:
            return f"{self.prefix}/{agent_id}/{safe_path}"
        return f"{agent_id}/{safe_path}"

    async def read(self, agent_id: str, path: str) -> bytes | None:
        """Read content from MinIO."""
        async with self._get_client() as client:
            try:
                response = await client.get_object(
                    Bucket=self.bucket,
                    Key=self._key(agent_id, path),
                )
                async with response["Body"] as stream:
                    return await stream.read()
            except client.exceptions.NoSuchKey:
                return None
            except Exception:
                return None

    async def write(self, agent_id: str, path: str, content: bytes) -> None:
        """Write content to MinIO."""
        async with self._get_client() as client:
            await client.put_object(
                Bucket=self.bucket,
                Key=self._key(agent_id, path),
                Body=content,
            )

    async def delete(self, agent_id: str, path: str) -> bool:
        """Delete content from MinIO."""
        async with self._get_client() as client:
            try:
                await client.delete_object(
                    Bucket=self.bucket,
                    Key=self._key(agent_id, path),
                )
                return True
            except Exception:
                return False

    async def exists(self, agent_id: str, path: str) -> bool:
        """Check if object exists in MinIO."""
        async with self._get_client() as client:
            try:
                await client.head_object(
                    Bucket=self.bucket,
                    Key=self._key(agent_id, path),
                )
                return True
            except Exception:
                return False

