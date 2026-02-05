"""Chunk and ChunkTree data models for recursive content decomposition."""

from typing import Dict, List, Optional
from pydantic import BaseModel, Field


class Chunk(BaseModel):
    """A chunk of content from recursive decomposition."""
    
    id: str
    content: str
    start_position: int
    end_position: int
    depth: int
    parent_id: Optional[str] = None
    children: List[str] = Field(default_factory=list)
    
    class Config:
        """Pydantic configuration."""
        frozen = False
    
    def is_leaf(self) -> bool:
        """Check if this chunk is a leaf node (has no children)."""
        return len(self.children) == 0
    
    def size(self) -> int:
        """Get the size of this chunk in characters."""
        return len(self.content)


class ChunkTree(BaseModel):
    """A hierarchical tree of chunks from recursive decomposition."""
    
    root: Chunk
    chunks: Dict[str, Chunk] = Field(default_factory=dict)
    max_depth: int
    
    class Config:
        """Pydantic configuration."""
        frozen = False
    
    def get_chunk(self, chunk_id: str) -> Optional[Chunk]:
        """Get a chunk by ID."""
        return self.chunks.get(chunk_id)
    
    def get_leaf_chunks(self) -> List[Chunk]:
        """
        Get all leaf chunks in the tree, sorted by start_position.
        
        Returns:
            List of leaf Chunk objects sorted by their start_position.
        """
        leaf_chunks = [chunk for chunk in self.chunks.values() if chunk.is_leaf()]
        return sorted(leaf_chunks, key=lambda c: c.start_position)
    
    def get_chunks_at_depth(self, depth: int) -> List[Chunk]:
        """Get all chunks at a specific depth."""
        return [chunk for chunk in self.chunks.values() if chunk.depth == depth]
    
    def get_chunk_hierarchy(self) -> Dict[int, List[Chunk]]:
        """
        Get chunks organized by depth level.
        
        Returns:
            Dictionary mapping depth level (0 = root, 1 = first level children, etc.)
            to list of Chunk objects at that depth, sorted by start_position.
        """
        hierarchy: Dict[int, List[Chunk]] = {}
        for chunk in self.chunks.values():
            if chunk.depth not in hierarchy:
                hierarchy[chunk.depth] = []
            hierarchy[chunk.depth].append(chunk)
        
        # Sort chunks at each depth by start_position
        for depth in hierarchy:
            hierarchy[depth] = sorted(hierarchy[depth], key=lambda c: c.start_position)
        
        return hierarchy
    
    def get_chunk_parent_child_map(self) -> Dict[str, List[str]]:
        """
        Get the parent-child mapping of chunks.
        
        Returns:
            Dictionary mapping each chunk ID to its list of child IDs.
        """
        hierarchy = {}
        for chunk_id, chunk in self.chunks.items():
            hierarchy[chunk_id] = chunk.children
        return hierarchy
    
    def get_parent_chunk(self, chunk_id: str) -> Optional[Chunk]:
        """
        Get the parent chunk of a given chunk.
        
        Args:
            chunk_id: The ID of the chunk whose parent to find.
            
        Returns:
            The parent Chunk, or None if the chunk is the root or not found.
        """
        chunk = self.get_chunk(chunk_id)
        if chunk is None or chunk.parent_id is None:
            return None
        return self.get_chunk(chunk.parent_id)
    
    def get_children_chunks(self, chunk_id: str) -> List[Chunk]:
        """
        Get all direct children of a given chunk.
        
        Args:
            chunk_id: The ID of the parent chunk.
            
        Returns:
            List of child Chunks.
        """
        chunk = self.get_chunk(chunk_id)
        if chunk is None:
            return []
        return [self.get_chunk(child_id) for child_id in chunk.children 
                if self.get_chunk(child_id) is not None]
    
    def size(self) -> int:
        """
        Get the total number of chunks in the tree.
        
        Returns:
            The number of chunks in the tree.
        """
        return len(self.chunks)
