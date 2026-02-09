"""
AgSpace - Persistent Storage for AI Agents

Usage:
    from agspace import Space

    space = await Space.mount("agent://my-agent")
    await space.write("/memory/note.txt", "Hello!")
    content = await space.read("/memory/note.txt")
"""

from agspace.core.space import Space
from agspace.core.node import Node
from agspace.core.types import NodeType
from agspace.core.config import AgSpaceConfig

__version__ = "0.3.0"
__all__ = [
    "Space",
    "Node",
    "NodeType",
    "AgSpaceConfig",
]
