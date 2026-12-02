# AgSpace

**Persistent Storage Layer for AI Agents** — File system-like API with semantic vector search (pgvector) and S3-compatible binary storage.

[![Live Demo](https://img.shields.io/badge/Live%20Demo-Visit%20App-00D4AA?style=for-the-badge&logo=vercel)](https://ag-space.vercel.app)
[![API Docs](https://img.shields.io/badge/API%20Docs-OpenAPI-85EA2D?style=for-the-badge&logo=fastapi)](https://ag-space-api.onrender.com/docs)
[![GitHub](https://img.shields.io/badge/GitHub-Repository-181717?style=for-the-badge&logo=github)](https://github.com/viveksharma-13/Ag-Space)

---

<p align="center">
  <img src="assets/banner.png" alt="AgSpace" width="600">
</p>

<p align="center">
  <strong>Persistent Storage for AI Agents</strong>
</p>

---

## Overview

AgSpace provides a structured, file system-like storage layer designed for AI agents. It combines PostgreSQL (with pgvector for semantic search) and MinIO (S3-compatible) for binary storage, all behind a clean async Python API.

### Key Capabilities

- **File System API** — Familiar `read/write/list/delete/copy/move` operations
- **Semantic Search** — Vector similarity search powered by pgvector + OpenAI embeddings
- **Auto Tagging** — Automatic metadata extraction and tagging
- **Binary Storage** — S3-compatible (MinIO) for images, PDFs, large files
- **Async First** — Built on asyncio for high-performance agent workloads
- **Multi-Agent** — Isolated namespaces per agent (`agent://agent-name`)

---

## Tech Stack

| Layer | Technology |
|-------|------------|
| **Core Library** | Python 3.11+, Pydantic, SQLAlchemy (async), pgvector |
| **Storage** | PostgreSQL 16 + pgvector, MinIO (S3-compatible) |
| **API Layer** | FastAPI (new — for HTTP access) |
| **Frontend Demo** | React 19 + TypeScript + Vite |
| **Embeddings** | OpenAI (optional), sentence-transformers (local) |
| **DevOps** | Docker Compose, uv, Ruff, Render, Vercel |

---

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                      Space API                               │
│     read() • write() • search() • list() • copy() • ...     │
├─────────────────────────────────────────────────────────────┤
│                    Combined Storage                          │
│                                                              │
│  ┌─────────────────────────┐  ┌─────────────────────────┐  │
│  │  PostgreSQL + pgvector  │  │  MinIO (S3-compatible)  │  │
│  │                         │  │                         │  │
│  │  • Node metadata        │  │  • /resources/*         │  │
│  │  • Vector embeddings    │  │  • Binary files         │  │
│  │  • /memory/*            │  │  • Large files          │  │
│  │  • /skills/*            │  │                         │  │
│  │  • /log/*               │  │                         │  │
│  └─────────────────────────┘  └─────────────────────────┘  │
└─────────────────────────────────────────────────────────────┘
```

---

## Directory Structure

Each agent gets an isolated, structured file system:

```
/agent://my-agent/
├── memory/           # Persistent memories and notes (PostgreSQL)
│   ├── conversations/
│   └── knowledge/
├── skills/           # Learned skills and workflows (PostgreSQL)
├── log/              # Activity logs and history (PostgreSQL)
└── resources/        # Binary files — images, PDFs (MinIO/S3)
```

| Path | Storage | Use Case |
|------|---------|----------|
| `/memory/*` | PostgreSQL + pgvector | Memories, notes, knowledge, semantic search |
| `/skills/*` | PostgreSQL | Skills, workflows, procedures |
| `/log/*` | PostgreSQL | Logs, audit trails, history |
| `/resources/*` | MinIO (S3) | Images, PDFs, binary files, large data |

---

## Quick Start

### Prerequisites

- Python 3.11+
- Docker Desktop (for PostgreSQL + MinIO)
- OpenAI API key (optional — for semantic search)

### 1. Clone & Configure

```bash
git clone https://github.com/viveksharma-13/Ag-Space.git
cd Ag-Space/AgSpace-main

cp .env.example .env
# Edit .env with your values
```

### 2. Start Services

```bash
docker compose up -d
```

| Service | URL |
|---------|-----|
| PostgreSQL + pgvector | localhost:5432 |
| MinIO API | localhost:9000 |
| MinIO Console | localhost:9001 |

### 3. Install Library

```bash
# Using uv (recommended)
uv pip install -e ".[all]"

# Or pip
pip install -e ".[all]"
```

### 4. Run Demo

```bash
# Python API demo
python -m agspace.demo

# Or start FastAPI server (new)
uvicorn agspace.api:app --reload --port 8000
# API docs at http://localhost:8000/docs
```

---

## Core API (Python)

```python
import asyncio
from agspace import Space

async def main():
    # Mount a space for your agent
    space = await Space.mount("agent://my-agent")

    # Write files (auto-detects JSON/dict)
    await space.write("/memory/note.txt", "Remember to call Alice")
    await space.write("/memory/config.json", {"theme": "dark"})

    # Read files
    note = await space.read("/memory/note.txt")
    config = await space.read("/memory/config.json")  # Returns dict

    # List directory
    files = await space.list("/memory")

    # Semantic search (requires OpenAI API key)
    results = await space.search("Alice")
    for r in results:
        print(f"{r.node.path}: {r.score:.2f}")

    # Binary resources (MinIO)
    with open("chart.png", "rb") as f:
        await space.write("/resources/charts/sales.png", f.read())
    data = await space.read("/resources/charts/sales.png", as_text=False)

    await space.close()

asyncio.run(main())
```

---

## HTTP API (FastAPI) — New

Deploy as a microservice for any language:

```bash
# Start server
uvicorn agspace.api:app --host 0.0.0.0 --port 8000

# Endpoints:
POST   /api/v1/spaces/{agent_id}/write
GET    /api/v1/spaces/{agent_id}/read
GET    /api/v1/spaces/{agent_id}/list
DELETE /api/v1/spaces/{agent_id}/delete
POST   /api/v1/spaces/{agent_id}/search
POST   /api/v1/spaces/{agent_id}/mkdir
```

Interactive docs at `/docs`

---

## Frontend Demo (React + TypeScript)

```bash
cd demo-frontend
npm install
npm run dev
# http://localhost:5173
```

Features: File browser, semantic search UI, binary upload/download, agent namespace switcher.

---

## Deployment

### Backend API (Render)

1. Create **Web Service** from repository
2. Root directory: `AgSpace-main`
3. Build command: `uv pip install -e ".[server,pgvector,openai]"`
4. Start command: `uvicorn agspace.api:app --host 0.0.0.0 --port $PORT`
5. Add **PostgreSQL** (with pgvector) and **Redis** (optional) managed services
6. Environment variables:
   - `AGSPACE_POSTGRES_URL` → from Render PostgreSQL
   - `AGSPACE_MINIO_ENDPOINT` → use Render Object Storage or external MinIO
   - `OPENAI_API_KEY` → for semantic search

### Frontend Demo (Vercel)

1. Import repository in Vercel
2. Root directory: `AgSpace-main/demo-frontend`
3. Environment variables:
   - `VITE_API_URL` = `https://your-api.onrender.com`

---

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `AGSPACE_POSTGRES_URL` | `postgresql+asyncpg://postgres:postgres@localhost:5432/agspace` | PostgreSQL connection |
| `AGSPACE_MINIO_ENDPOINT` | `http://localhost:9000` | MinIO endpoint |
| `AGSPACE_MINIO_BUCKET` | `agspace` | MinIO bucket name |
| `AGSPACE_MINIO_ACCESS_KEY` | `minioadmin` | MinIO access key |
| `AGSPACE_MINIO_SECRET_KEY` | `minioadmin` | MinIO secret key |
| `AGSPACE_BLOB_DIR` | `./data/blobs` | Local blob storage (fallback) |
| `OPENAI_API_KEY` | — | OpenAI embeddings for semantic search |

---

## Project Structure

```
AgSpace-main/
├── src/agspace/           # Core library
│   ├── __init__.py
│   ├── core/              # Space, Node, Config
│   ├── semantic/          # Embeddings, tagger
│   ├── storage/           # PostgreSQL, MinIO, combined
│   ├── api.py             # FastAPI HTTP layer (NEW)
│   └── demo.py            # Python CLI demo
├── demo-frontend/         # React + TS demo (NEW)
│   ├── src/
│   ├── package.json
│   └── vite.config.ts
├── docker-compose.yml
├── pyproject.toml
├── uv.lock
├── .env.example
├── LICENSE.txt
├── README.md
└── assets/banner.png
```

---

## License

MIT License — see [LICENSE.txt](LICENSE.txt)

---

## Author

**Vivek Sharma** — Full Stack Engineer · AI Engineer · Generative AI · AI Automation

- GitHub: [@viveksharma-13](https://github.com/viveksharma-13)
- LinkedIn: [vivek-sharma-ai](https://linkedin.com/in/vivek-sharma-ai)
- Email: vivek.sharma227777@gmail.com