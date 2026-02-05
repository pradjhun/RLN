"""Recursive processor for content decomposition using RLM techniques."""

import re
import uuid
from typing import Dict, List, Optional, Tuple

from src.models.chunk import Chunk, ChunkTree


def generate_chunk_id() -> str:
    """Generate a unique chunk ID."""
    return str(uuid.uuid4())


class RecursiveProcessor:
    """
    Processor for recursively decomposing content into hierarchical chunks.
    
    This implements the RLM (Recursive Language Model) decomposition strategy
    that breaks down large chapters into manageable chunks while preserving
    semantic boundaries.
    """
    
    def __init__(
        self,
        max_chunk_size: int = 2000,
        min_chunk_size: int = 200,
        search_window: int = 200
    ):
        """
        Initialize the RecursiveProcessor.
        
        Args:
            max_chunk_size: Maximum characters per chunk before splitting (default 2000).
            min_chunk_size: Minimum characters per chunk (default 200).
            search_window: Characters to search for boundaries (default 200).
        """
        self.max_chunk_size = max_chunk_size
        self.min_chunk_size = min_chunk_size
        self.search_window = search_window
    
    def decompose(
        self,
        content: str,
        max_chunk_size: Optional[int] = None,
        min_chunk_size: Optional[int] = None
    ) -> ChunkTree:
        """
        Recursively decompose content into hierarchical chunks.
        
        Args:
            content: The text content to decompose.
            max_chunk_size: Maximum characters per chunk before splitting.
                           Uses instance default if not provided.
            min_chunk_size: Minimum characters per chunk (stop recursion).
                           Uses instance default if not provided.
        
        Returns:
            ChunkTree with hierarchical structure of chunks.
        """
        # Use provided values or instance defaults
        max_size = max_chunk_size if max_chunk_size is not None else self.max_chunk_size
        min_size = min_chunk_size if min_chunk_size is not None else self.min_chunk_size
        
        # Handle empty content
        if not content or not content.strip():
            root_chunk = Chunk(
                id=generate_chunk_id(),
                content=content if content else "",
                start_position=0,
                end_position=len(content) if content else 0,
                depth=0,
                parent_id=None,
                children=[]
            )
            return ChunkTree(
                root=root_chunk,
                chunks={root_chunk.id: root_chunk},
                max_depth=0
            )
        
        # Create root chunk
        root_chunk = Chunk(
            id=generate_chunk_id(),
            content=content,
            start_position=0,
            end_position=len(content),
            depth=0,
            parent_id=None,
            children=[]
        )
        
        chunks: Dict[str, Chunk] = {root_chunk.id: root_chunk}
        
        # Recursively decompose
        self._decompose_recursive(root_chunk, chunks, max_size, min_size)
        
        # Calculate max depth
        max_depth = self._calculate_max_depth(chunks)
        
        return ChunkTree(
            root=root_chunk,
            chunks=chunks,
            max_depth=max_depth
        )
    
    def _decompose_recursive(
        self,
        chunk: Chunk,
        chunks: Dict[str, Chunk],
        max_size: int,
        min_size: int
    ) -> None:
        """
        Recursively split a chunk if it exceeds max_size.
        
        Args:
            chunk: The chunk to potentially split.
            chunks: Dictionary of all chunks (modified in place).
            max_size: Maximum chunk size before splitting.
            min_size: Minimum chunk size (stop recursion).
        """
        # Base case: chunk is small enough
        if len(chunk.content) <= max_size:
            return
        
        # Try to split at semantic boundaries
        splits = self._find_split_points(chunk.content, max_size)
        
        if not splits or len(splits) <= 1:
            # Cannot split further (e.g., single long paragraph)
            return
        
        # Create child chunks
        for start, end in splits:
            child_content = chunk.content[start:end]
            
            # Skip empty chunks
            if not child_content.strip():
                continue
            
            child_chunk = Chunk(
                id=generate_chunk_id(),
                content=child_content,
                start_position=chunk.start_position + start,
                end_position=chunk.start_position + end,
                depth=chunk.depth + 1,
                parent_id=chunk.id,
                children=[]
            )
            
            chunk.children.append(child_chunk.id)
            chunks[child_chunk.id] = child_chunk
            
            # Recursively process child if still too large
            if len(child_content) > max_size:
                self._decompose_recursive(child_chunk, chunks, max_size, min_size)
    
    def _find_split_points(
        self,
        content: str,
        max_size: int
    ) -> List[Tuple[int, int]]:
        """
        Find optimal split points in content based on semantic boundaries.
        
        Priority order:
        1. Double newline (paragraph breaks)
        2. Single newline (line breaks)
        3. Sentence boundaries (. ! ?)
        4. Word boundaries (spaces)
        
        Args:
            content: The text content to split.
            max_size: Maximum size for each chunk.
        
        Returns:
            List of (start, end) positions for each chunk.
        """
        if not content:
            return []
        
        splits: List[Tuple[int, int]] = []
        current_pos = 0
        
        while current_pos < len(content):
            # Calculate target end position
            target_end = min(current_pos + max_size, len(content))
            
            if target_end == len(content):
                # Last chunk - include everything remaining
                splits.append((current_pos, target_end))
                break
            
            # Try to find semantic boundary near target_end
            split_pos = self._find_nearest_boundary(
                content,
                current_pos,
                target_end
            )
            
            if split_pos is None or split_pos <= current_pos:
                # No good boundary found, split at target
                split_pos = target_end
            
            splits.append((current_pos, split_pos))
            current_pos = split_pos
        
        return splits
    
    def _find_nearest_boundary(
        self,
        content: str,
        start: int,
        target: int
    ) -> Optional[int]:
        """
        Find the nearest semantic boundary to target position.
        
        Searches within [target - search_window, target + search_window].
        
        Priority order:
        1. Paragraph breaks (double newline)
        2. Single newlines
        3. Sentence boundaries (. ! ?)
        4. Word boundaries (spaces)
        
        Args:
            content: The full text content.
            start: The start position of the current chunk.
            target: The target split position.
        
        Returns:
            The position of the nearest boundary, or None if not found.
        """
        search_start = max(start, target - self.search_window)
        search_end = min(len(content), target + self.search_window)
        
        # Ensure we have a valid search range
        if search_start >= search_end:
            return None
        
        search_text = content[search_start:search_end]
        
        # Priority 1: Paragraph breaks (double newline)
        paragraph_breaks = [
            m.end() for m in re.finditer(r'\n\s*\n', search_text)
        ]
        if paragraph_breaks:
            # Find closest to target
            closest = min(
                paragraph_breaks,
                key=lambda pos: abs((search_start + pos) - target)
            )
            return search_start + closest
        
        # Priority 2: Single newlines
        newlines = [
            m.end() for m in re.finditer(r'\n', search_text)
        ]
        if newlines:
            closest = min(
                newlines,
                key=lambda pos: abs((search_start + pos) - target)
            )
            return search_start + closest
        
        # Priority 3: Sentence boundaries
        sentences = [
            m.end() for m in re.finditer(r'[.!?]\s+', search_text)
        ]
        if sentences:
            closest = min(
                sentences,
                key=lambda pos: abs((search_start + pos) - target)
            )
            return search_start + closest
        
        # Priority 4: Word boundaries
        words = [
            m.end() for m in re.finditer(r'\s+', search_text)
        ]
        if words:
            closest = min(
                words,
                key=lambda pos: abs((search_start + pos) - target)
            )
            return search_start + closest
        
        # No boundary found
        return None
    
    def _calculate_max_depth(self, chunks: Dict[str, Chunk]) -> int:
        """
        Calculate the maximum depth in the chunk tree.
        
        Args:
            chunks: Dictionary of all chunks.
        
        Returns:
            The maximum depth value.
        """
        if not chunks:
            return 0
        return max(chunk.depth for chunk in chunks.values())
    
    def get_leaf_chunks(self, tree: ChunkTree) -> List[Chunk]:
        """
        Get all leaf chunks from a chunk tree, sorted by start_position.
        
        Leaf chunks are chunks with no children - they represent the
        smallest units of content after decomposition.
        
        Args:
            tree: The ChunkTree to extract leaf chunks from.
        
        Returns:
            List of leaf Chunk objects sorted by their start_position.
        
        Requirements: 5.4
        """
        return tree.get_leaf_chunks()
    
    def get_chunk_hierarchy(self, tree: ChunkTree) -> Dict[int, List[Chunk]]:
        """
        Get chunks organized by depth level.
        
        Returns chunks grouped by their depth in the tree:
        - Depth 0: Root chunk(s)
        - Depth 1: First level children
        - Depth 2: Second level children
        - etc.
        
        Args:
            tree: The ChunkTree to extract hierarchy from.
        
        Returns:
            Dictionary mapping depth level (int) to list of Chunk objects
            at that depth, sorted by start_position.
        
        Requirements: 5.4
        """
        return tree.get_chunk_hierarchy()
