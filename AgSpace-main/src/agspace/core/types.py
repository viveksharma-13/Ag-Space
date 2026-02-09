"""
Common types for AgSpace.
"""

from __future__ import annotations

from enum import Enum
from typing import TypeAlias

# Type aliases
NodeId: TypeAlias = str
AgentId: TypeAlias = str
ShardId: TypeAlias = str
ContentHash: TypeAlias = str
Embedding: TypeAlias = list[float]


class NodeType(str, Enum):
    """Type of node in the file system."""

    FILE = "file"
    DIRECTORY = "directory"
    LINK = "link"
    STREAM = "stream"


class ConsistencyLevel(str, Enum):
    """Read consistency level."""

    ONE = "one"  # Read from any replica
    QUORUM = "quorum"  # Read from majority
    ALL = "all"  # Read from all replicas
    LOCAL = "local"  # Read from local node only


class WriteMode(str, Enum):
    """Write mode for files."""

    CREATE = "create"  # Fail if exists
    OVERWRITE = "overwrite"  # Always overwrite
    APPEND = "append"  # Append to existing
    CREATE_OR_OVERWRITE = "create_or_overwrite"  # Create if not exists


class EventType(str, Enum):
    """Types of events in the file system."""

    CREATED = "created"
    UPDATED = "updated"
    DELETED = "deleted"
    MOVED = "moved"
    ACCESSED = "accessed"

