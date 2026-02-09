"""
Semantic processing for AgSpace.
"""

from agspace.semantic.embedder import Embedder, get_embedder
from agspace.semantic.tagger import AutoTagger, get_tagger

__all__ = [
    "Embedder",
    "get_embedder",
    "AutoTagger",
    "get_tagger",
]
