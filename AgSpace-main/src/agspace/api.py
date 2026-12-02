"""
AgSpace HTTP API — FastAPI wrapper for the Space library.
Deploy as a microservice for any language client.
"""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException, Path as FastAPIPath
from pydantic import BaseModel, Field

from agspace import Space, AgSpaceConfig


# Global space instances (per agent)
_spaces: dict[str, Space] = {}


def get_config() -> AgSpaceConfig:
    """Build config from environment variables."""
    return AgSpaceConfig(
        postgres_url=os.getenv("AGSPACE_POSTGRES_URL", "postgresql+asyncpg://postgres:postgres@localhost:5432/agspace"),
        minio_endpoint=os.getenv("AGSPACE_MINIO_ENDPOINT", "http://localhost:9000"),
        minio_bucket=os.getenv("AGSPACE_MINIO_BUCKET", "agspace"),
        minio_access_key=os.getenv("AGSPACE_MINIO_ACCESS_KEY", "minioadmin"),
        minio_secret_key=os.getenv("AGSPACE_MINIO_SECRET_KEY", "minioadmin"),
        blob_dir=os.getenv("AGSPACE_BLOB_DIR", "./data/blobs"),
        openai_api_key=os.getenv("OPENAI_API_KEY") or None,
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    yield
    # Shutdown: close all spaces
    for space in _spaces.values():
        await space.close()
    _spaces.clear()


app = FastAPI(
    title="AgSpace API",
    version="0.3.0",
    description="HTTP API for AgSpace — Persistent Storage for AI Agents",
    lifespan=lifespan,
)


async def get_space(agent_id: str) -> Space:
    """Get or create a Space for an agent."""
    if agent_id not in _spaces:
        config = get_config()
        _spaces[agent_id] = await Space.mount(f"agent://{agent_id}", config)
    return _spaces[agent_id]


class WriteRequest(BaseModel):
    content: Any = Field(..., description="Content to write (string, dict, bytes, etc.)")
    tags: list[str] | None = Field(default=None, description="Optional tags for the file")


class WriteResponse(BaseModel):
    path: str
    size: int
    node_type: str
    created_at: str
    updated_at: str


class ReadResponse(BaseModel):
    path: str
    content: Any
    node_type: str
    size: int
    created_at: str
    updated_at: str
    metadata: dict | None = None


class ListResponse(BaseModel):
    path: str
    items: list[dict]


class SearchRequest(BaseModel):
    query: str = Field(..., description="Search query for semantic similarity")
    path: str = Field(default="/", description="Root path to search from")
    limit: int = Field(default=10, ge=1, le=100)


class SearchResult(BaseModel):
    path: str
    name: str
    node_type: str
    score: float
    snippet: str | None = None


class SearchResponse(BaseModel):
    query: str
    results: list[SearchResult]


class MkdirRequest(BaseModel):
    path: str = Field(..., description="Directory path to create")


@app.get("/health")
async def health():
    return {"status": "ok", "service": "agspace-api"}


@app.post("/api/v1/spaces/{agent_id}/write", response_model=WriteResponse)
async def write_file(
    agent_id: str = FastAPIPath(..., description="Agent identifier"),
    path: str = FastAPIPath(..., description="File path (e.g., /memory/note.txt)"),
    request: WriteRequest = ...,
):
    """Write a file to the agent's space."""
    try:
        space = await get_space(agent_id)
        node = await space.write(path, request.content, tags=request.tags)
        return WriteResponse(
            path=node.path,
            size=node.size,
            node_type=node.node_type.value,
            created_at=node.created_at.isoformat(),
            updated_at=node.updated_at.isoformat(),
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/v1/spaces/{agent_id}/read", response_model=ReadResponse)
async def read_file(
    agent_id: str = FastAPIPath(..., description="Agent identifier"),
    path: str = FastAPIPath(..., description="File path to read"),
    as_text: bool = True,
):
    """Read a file from the agent's space."""
    try:
        space = await get_space(agent_id)
        node = await space.stat(path)
        content = await space.read(path, as_text=as_text)
        return ReadResponse(
            path=node.path,
            content=content,
            node_type=node.node_type.value,
            size=node.size,
            created_at=node.created_at.isoformat(),
            updated_at=node.updated_at.isoformat(),
            metadata=node.metadata.model_dump() if node.metadata else None,
        )
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail=f"File not found: {path}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/v1/spaces/{agent_id}/list", response_model=ListResponse)
async def list_directory(
    agent_id: str = FastAPIPath(..., description="Agent identifier"),
    path: str = FastAPIPath(default="/", description="Directory path to list"),
    recursive: bool = False,
):
    """List contents of a directory."""
    try:
        space = await get_space(agent_id)
        nodes = await space.list(path, recursive=recursive)
        return ListResponse(
            path=path,
            items=[
                {
                    "name": n.name,
                    "path": n.path,
                    "node_type": n.node_type.value,
                    "size": n.size,
                    "created_at": n.created_at.isoformat(),
                    "updated_at": n.updated_at.isoformat(),
                }
                for n in nodes
            ],
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.delete("/api/v1/spaces/{agent_id}/delete")
async def delete_file(
    agent_id: str = FastAPIPath(..., description="Agent identifier"),
    path: str = FastAPIPath(..., description="File/directory path to delete"),
    recursive: bool = False,
):
    """Delete a file or directory."""
    try:
        space = await get_space(agent_id)
        await space.delete(path, recursive=recursive)
        return {"status": "deleted", "path": path}
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail=f"File not found: {path}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/v1/spaces/{agent_id}/search", response_model=SearchResponse)
async def search(
    agent_id: str = FastAPIPath(..., description="Agent identifier"),
    request: SearchRequest = ...,
):
    """Semantic search in the agent's space."""
    try:
        space = await get_space(agent_id)
        results = await space.search(request.query, path=request.path, limit=request.limit)
        return SearchResponse(
            query=request.query,
            results=[
                SearchResult(
                    path=r.node.path,
                    name=r.node.name,
                    node_type=r.node.node_type.value,
                    score=r.score,
                    snippet=r.snippet,
                )
                for r in results
            ],
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/v1/spaces/{agent_id}/mkdir")
async def make_directory(
    agent_id: str = FastAPIPath(..., description="Agent identifier"),
    request: MkdirRequest = ...,
):
    """Create a directory."""
    try:
        space = await get_space(agent_id)
        await space.mkdir(request.path)
        return {"status": "created", "path": request.path}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/v1/spaces/{agent_id}/stats")
async def get_stats(
    agent_id: str = FastAPIPath(..., description="Agent identifier"),
):
    """Get space statistics."""
    try:
        space = await get_space(agent_id)
        root_nodes = await space.list("/", recursive=True)
        total_files = sum(1 for n in root_nodes if n.node_type.value == "FILE")
        total_dirs = sum(1 for n in root_nodes if n.node_type.value == "DIRECTORY")
        total_size = sum(n.size for n in root_nodes)
        return {
            "agent_id": agent_id,
            "total_files": total_files,
            "total_directories": total_dirs,
            "total_size_bytes": total_size,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)