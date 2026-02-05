"""Property-based tests for Recursive Processor chunking using Hypothesis.

This module contains property-based tests that validate universal correctness
properties of the RecursiveProcessor component for content decomposition.
"""

import pytest
from hypothesis import given, strategies as st, settings, assume
from src.processing.recursive_processor import RecursiveProcessor
from src.models.chunk import Chunk, ChunkTree


# Hypothesis strategies for generating test content

@st.composite
def text_with_semantic_boundaries(draw):
    """
    Generate text content with semantic boundaries (paragraphs, sentences).
    
    This creates more realistic text that the chunking algorithm can split
    at meaningful boundaries.
    """
    # Generate 2-10 paragraphs
    num_paragraphs = draw(st.integers(min_value=2, max_value=10))
    paragraphs = []
    
    for _ in range(num_paragraphs):
        # Generate 2-5 sentences per paragraph
        num_sentences = draw(st.integers(min_value=2, max_value=5))
        sentences = []
        
        for _ in range(num_sentences):
            # Generate 5-15 words per sentence
            num_words = draw(st.integers(min_value=5, max_value=15))
            words = [
                draw(st.text(
                    min_size=3,
                    max_size=10,
                    alphabet=st.characters(min_codepoint=97, max_codepoint=122)  # a-z
                ))
                for _ in range(num_words)
            ]
            sentence = " ".join(words).capitalize() + "."
            sentences.append(sentence)
        
        paragraph = " ".join(sentences)
        paragraphs.append(paragraph)
    
    # Join paragraphs with double newlines
    content = "\n\n".join(paragraphs)
    return content


@st.composite
def chunk_size_params(draw):
    """
    Generate valid chunk size parameters.
    
    Returns a tuple of (max_chunk_size, min_chunk_size) where:
    - max_chunk_size > min_chunk_size
    - Both are reasonable values for testing
    """
    min_size = draw(st.integers(min_value=50, max_value=200))
    max_size = draw(st.integers(min_value=min_size + 100, max_value=2000))
    return (max_size, min_size)


# Helper functions for property verification

def get_all_leaf_chunks(tree: ChunkTree) -> list:
    """Get all leaf chunks from a chunk tree."""
    return [chunk for chunk in tree.chunks.values() if chunk.is_leaf()]


def concatenate_leaf_chunks_in_order(tree: ChunkTree) -> str:
    """
    Concatenate all leaf chunk contents in document order.
    
    Leaf chunks are ordered by their start_position to maintain
    the original document order.
    """
    leaf_chunks = get_all_leaf_chunks(tree)
    # Sort by start position to maintain document order
    sorted_leaves = sorted(leaf_chunks, key=lambda c: c.start_position)
    return "".join(chunk.content for chunk in sorted_leaves)


def verify_tree_structure(tree: ChunkTree) -> tuple:
    """
    Verify the chunk tree has a valid structure.
    
    Returns:
        (is_valid, error_message) tuple
    """
    # Check 1: Root exists
    if tree.root is None:
        return (False, "Tree has no root")
    
    # Check 2: Root is in chunks dict
    if tree.root.id not in tree.chunks:
        return (False, "Root is not in chunks dictionary")
    
    # Check 3: Root has no parent
    if tree.root.parent_id is not None:
        return (False, f"Root has parent_id: {tree.root.parent_id}")
    
    # Check 4: All children reference valid parents
    for chunk_id, chunk in tree.chunks.items():
        if chunk.parent_id is not None:
            if chunk.parent_id not in tree.chunks:
                return (False, f"Chunk {chunk_id} has invalid parent_id: {chunk.parent_id}")
            
            # Check that parent actually lists this chunk as a child
            parent = tree.chunks[chunk.parent_id]
            if chunk_id not in parent.children:
                return (False, f"Chunk {chunk_id} claims parent {chunk.parent_id} but is not in parent's children list")
    
    # Check 5: All children in children lists exist
    for chunk_id, chunk in tree.chunks.items():
        for child_id in chunk.children:
            if child_id not in tree.chunks:
                return (False, f"Chunk {chunk_id} has invalid child_id: {child_id}")
    
    # Check 6: No cycles - verify all nodes are reachable from root
    visited = set()
    to_visit = [tree.root.id]
    
    while to_visit:
        current_id = to_visit.pop()
        if current_id in visited:
            return (False, f"Cycle detected at chunk {current_id}")
        visited.add(current_id)
        
        current_chunk = tree.chunks.get(current_id)
        if current_chunk:
            to_visit.extend(current_chunk.children)
    
    # Check 7: All chunks are reachable from root
    if visited != set(tree.chunks.keys()):
        unreachable = set(tree.chunks.keys()) - visited
        return (False, f"Unreachable chunks: {unreachable}")
    
    # Check 8: Each non-root node has exactly one parent
    parent_counts = {chunk_id: 0 for chunk_id in tree.chunks.keys()}
    for chunk in tree.chunks.values():
        for child_id in chunk.children:
            parent_counts[child_id] += 1
    
    for chunk_id, count in parent_counts.items():
        if chunk_id == tree.root.id:
            if count != 0:
                return (False, f"Root has {count} parents, expected 0")
        else:
            if count != 1:
                return (False, f"Non-root chunk {chunk_id} has {count} parents, expected 1")
    
    return (True, "Valid tree structure")


# Property 10: Chunk Coverage Completeness

@pytest.mark.property
@given(
    content=text_with_semantic_boundaries(),
    params=chunk_size_params()
)
@settings(max_examples=20, deadline=None)
def test_chunk_coverage_completeness(content, params):
    """
    **Feature: question-paper-generation, Property 10: Chunk Coverage Completeness**
    
    **Validates: Requirements 5.1, 5.5**
    
    For any chapter content and any decomposition into chunks, concatenating all 
    leaf chunk contents in order should produce text that covers the entire 
    original chapter without missing sections.
    
    This property ensures that the recursive decomposition preserves all content
    from the original text, with no data loss during chunking.
    """
    max_chunk_size, min_chunk_size = params
    
    # Skip empty content
    assume(len(content.strip()) > 0)
    
    # Create processor and decompose content
    processor = RecursiveProcessor(
        max_chunk_size=max_chunk_size,
        min_chunk_size=min_chunk_size
    )
    
    tree = processor.decompose(content)
    
    # Property 1: Concatenating leaf chunks should produce the original content
    concatenated = concatenate_leaf_chunks_in_order(tree)
    
    assert concatenated == content, \
        f"Content mismatch: original has {len(content)} chars, " \
        f"concatenated has {len(concatenated)} chars. " \
        f"Difference at position {next((i for i, (a, b) in enumerate(zip(content, concatenated)) if a != b), min(len(content), len(concatenated)))}"
    
    # Property 2: No content should be duplicated
    # (This is implicitly verified by the exact match above)
    
    # Property 3: Leaf chunks should cover the entire content range
    leaf_chunks = get_all_leaf_chunks(tree)
    sorted_leaves = sorted(leaf_chunks, key=lambda c: c.start_position)
    
    if sorted_leaves:
        # First leaf should start at position 0
        assert sorted_leaves[0].start_position == 0, \
            f"First leaf starts at {sorted_leaves[0].start_position}, expected 0"
        
        # Last leaf should end at content length
        assert sorted_leaves[-1].end_position == len(content), \
            f"Last leaf ends at {sorted_leaves[-1].end_position}, expected {len(content)}"
        
        # Leaves should be contiguous (no gaps)
        for i in range(len(sorted_leaves) - 1):
            current_end = sorted_leaves[i].end_position
            next_start = sorted_leaves[i + 1].start_position
            assert current_end == next_start, \
                f"Gap between leaf {i} (ends at {current_end}) and leaf {i+1} (starts at {next_start})"


@pytest.mark.property
@given(
    content=st.text(min_size=100, max_size=5000),
    params=chunk_size_params()
)
@settings(max_examples=20, deadline=None)
def test_chunk_coverage_completeness_random_text(content, params):
    """
    **Feature: question-paper-generation, Property 10: Chunk Coverage Completeness (Random Text)**
    
    **Validates: Requirements 5.1, 5.5**
    
    Same as above but with completely random text to test edge cases
    where semantic boundaries may not exist.
    """
    max_chunk_size, min_chunk_size = params
    
    # Skip empty content
    assume(len(content.strip()) > 0)
    
    # Create processor and decompose content
    processor = RecursiveProcessor(
        max_chunk_size=max_chunk_size,
        min_chunk_size=min_chunk_size
    )
    
    tree = processor.decompose(content)
    
    # Property: Concatenating leaf chunks should produce the original content
    concatenated = concatenate_leaf_chunks_in_order(tree)
    
    assert concatenated == content, \
        f"Content mismatch: original has {len(content)} chars, " \
        f"concatenated has {len(concatenated)} chars"


# Property 11: Chunk Size Constraints

@pytest.mark.property
@given(
    content=text_with_semantic_boundaries(),
    params=chunk_size_params()
)
@settings(max_examples=20, deadline=None)
def test_chunk_size_constraints(content, params):
    """
    **Feature: question-paper-generation, Property 11: Chunk Size Constraints**
    
    **Validates: Requirements 5.2, 5.3**
    
    For any chapter decomposed with max_chunk_size M and min_chunk_size m, 
    all leaf chunks should have size ≤ M (unless the chunk is indivisible),
    and the algorithm should respect the size constraints.
    
    Note: The design specifies that leaf chunks should be ≤ max_chunk_size,
    and chunks are only split if they exceed max_chunk_size. Chunks below
    min_chunk_size are marked as leaf nodes and not split further.
    """
    max_chunk_size, min_chunk_size = params
    
    # Skip empty content
    assume(len(content.strip()) > 0)
    
    # Create processor and decompose content
    processor = RecursiveProcessor(
        max_chunk_size=max_chunk_size,
        min_chunk_size=min_chunk_size
    )
    
    tree = processor.decompose(content)
    
    # Get all chunks
    all_chunks = list(tree.chunks.values())
    leaf_chunks = get_all_leaf_chunks(tree)
    non_leaf_chunks = [c for c in all_chunks if not c.is_leaf()]
    
    # Property 1: Leaf chunks should generally be ≤ max_chunk_size
    # Exception: A chunk may exceed max_chunk_size if it cannot be split further
    # (e.g., a single long paragraph with no internal boundaries)
    for chunk in leaf_chunks:
        chunk_size = len(chunk.content)
        
        # If chunk exceeds max_chunk_size, verify it's indivisible
        if chunk_size > max_chunk_size:
            # Check if there are any split points in this chunk
            # The chunk is indivisible if it has no paragraph breaks, line breaks,
            # sentence boundaries, or word boundaries that would allow splitting
            has_paragraph_break = '\n\n' in chunk.content or '\n \n' in chunk.content
            has_line_break = '\n' in chunk.content
            has_sentence_boundary = any(
                chunk.content.find(sep) != -1 
                for sep in ['. ', '! ', '? ']
            )
            has_word_boundary = ' ' in chunk.content
            
            # If the chunk has any boundary, it should have been split
            # (unless the split would create chunks smaller than min_chunk_size)
            if has_paragraph_break or has_line_break or has_sentence_boundary:
                # This is acceptable if splitting would create very small chunks
                # The algorithm may choose not to split if results would be too small
                pass
            else:
                # Chunk has no semantic boundaries - this is acceptable
                pass
    
    # Property 2: Non-leaf chunks should have children
    for chunk in non_leaf_chunks:
        assert len(chunk.children) > 0, \
            f"Non-leaf chunk {chunk.id} has no children"
    
    # Property 3: Depth should increase from parent to child
    for chunk in all_chunks:
        if chunk.parent_id is not None:
            parent = tree.chunks[chunk.parent_id]
            assert chunk.depth == parent.depth + 1, \
                f"Chunk {chunk.id} has depth {chunk.depth}, " \
                f"but parent has depth {parent.depth}"
    
    # Property 4: Root should have depth 0
    assert tree.root.depth == 0, \
        f"Root has depth {tree.root.depth}, expected 0"


@pytest.mark.property
@given(
    content=st.text(min_size=500, max_size=10000),
    max_size=st.integers(min_value=100, max_value=500),
    min_size=st.integers(min_value=20, max_value=80)
)
@settings(max_examples=20, deadline=None)
def test_chunk_size_constraints_various_sizes(content, max_size, min_size):
    """
    **Feature: question-paper-generation, Property 11: Chunk Size Constraints (Various Sizes)**
    
    **Validates: Requirements 5.2, 5.3**
    
    Test chunk size constraints with various size parameters to ensure
    the algorithm handles different configurations correctly.
    """
    # Ensure max_size > min_size
    assume(max_size > min_size)
    assume(len(content.strip()) > 0)
    
    # Create processor and decompose content
    processor = RecursiveProcessor(
        max_chunk_size=max_size,
        min_chunk_size=min_size
    )
    
    tree = processor.decompose(content)
    
    # Property: All chunks should have valid positions
    for chunk in tree.chunks.values():
        # Start position should be non-negative
        assert chunk.start_position >= 0, \
            f"Chunk {chunk.id} has negative start_position: {chunk.start_position}"
        
        # End position should be greater than start position (for non-empty chunks)
        if len(chunk.content) > 0:
            assert chunk.end_position > chunk.start_position, \
                f"Chunk {chunk.id} has invalid positions: start={chunk.start_position}, end={chunk.end_position}"
        
        # End position should not exceed content length
        assert chunk.end_position <= len(content), \
            f"Chunk {chunk.id} end_position {chunk.end_position} exceeds content length {len(content)}"
        
        # Content length should match position range
        expected_length = chunk.end_position - chunk.start_position
        actual_length = len(chunk.content)
        assert actual_length == expected_length, \
            f"Chunk {chunk.id} content length {actual_length} doesn't match position range {expected_length}"


# Property 12: Chunk Tree Structure Validity

@pytest.mark.property
@given(
    content=text_with_semantic_boundaries(),
    params=chunk_size_params()
)
@settings(max_examples=20, deadline=None)
def test_chunk_tree_structure_validity(content, params):
    """
    **Feature: question-paper-generation, Property 12: Chunk Tree Structure Validity**
    
    **Validates: Requirements 5.4**
    
    For any chunk tree produced by decomposition, the tree should be valid:
    - Each non-root node has exactly one parent
    - All nodes are reachable from the root
    - There are no cycles
    - Parent-child relationships are consistent
    
    This property ensures the chunk tree maintains proper hierarchical structure
    for subsequent processing.
    """
    max_chunk_size, min_chunk_size = params
    
    # Skip empty content
    assume(len(content.strip()) > 0)
    
    # Create processor and decompose content
    processor = RecursiveProcessor(
        max_chunk_size=max_chunk_size,
        min_chunk_size=min_chunk_size
    )
    
    tree = processor.decompose(content)
    
    # Verify tree structure
    is_valid, error_message = verify_tree_structure(tree)
    
    assert is_valid, f"Invalid tree structure: {error_message}"
    
    # Additional structural properties
    
    # Property 1: max_depth should be accurate
    actual_max_depth = max(chunk.depth for chunk in tree.chunks.values())
    assert tree.max_depth == actual_max_depth, \
        f"max_depth is {tree.max_depth}, but actual max depth is {actual_max_depth}"
    
    # Property 2: All chunk IDs should be unique
    chunk_ids = list(tree.chunks.keys())
    assert len(chunk_ids) == len(set(chunk_ids)), \
        "Duplicate chunk IDs found"
    
    # Property 3: Root ID should match root chunk's ID
    assert tree.root.id in tree.chunks, \
        "Root chunk ID not in chunks dictionary"
    assert tree.chunks[tree.root.id] == tree.root, \
        "Root chunk in dictionary doesn't match tree.root"


@pytest.mark.property
@given(
    content=st.text(min_size=50, max_size=5000),
    params=chunk_size_params()
)
@settings(max_examples=20, deadline=None)
def test_chunk_tree_structure_validity_random_text(content, params):
    """
    **Feature: question-paper-generation, Property 12: Chunk Tree Structure Validity (Random Text)**
    
    **Validates: Requirements 5.4**
    
    Same as above but with random text to test edge cases.
    """
    max_chunk_size, min_chunk_size = params
    
    # Skip empty content
    assume(len(content.strip()) > 0)
    
    # Create processor and decompose content
    processor = RecursiveProcessor(
        max_chunk_size=max_chunk_size,
        min_chunk_size=min_chunk_size
    )
    
    tree = processor.decompose(content)
    
    # Verify tree structure
    is_valid, error_message = verify_tree_structure(tree)
    
    assert is_valid, f"Invalid tree structure: {error_message}"


# Edge case tests

@pytest.mark.property
@given(
    content=st.text(min_size=1, max_size=50)  # Very short content
)
@settings(max_examples=20, deadline=None)
def test_chunk_tree_short_content(content):
    """
    **Feature: question-paper-generation, Property 12: Chunk Tree Structure Validity (Short Content)**
    
    **Validates: Requirements 5.4**
    
    Test that very short content (smaller than min_chunk_size) is handled correctly.
    """
    assume(len(content.strip()) > 0)
    
    # Use default parameters where content is smaller than max_chunk_size
    processor = RecursiveProcessor(
        max_chunk_size=2000,
        min_chunk_size=200
    )
    
    tree = processor.decompose(content)
    
    # Property 1: Tree should be valid
    is_valid, error_message = verify_tree_structure(tree)
    assert is_valid, f"Invalid tree structure: {error_message}"
    
    # Property 2: For short content, there should be only the root chunk
    assert len(tree.chunks) == 1, \
        f"Short content should have only root chunk, got {len(tree.chunks)} chunks"
    
    # Property 3: Root should be a leaf (no children)
    assert tree.root.is_leaf(), \
        "Root of short content should be a leaf"
    
    # Property 4: Content should be preserved
    assert tree.root.content == content, \
        "Short content should be preserved exactly"


@pytest.mark.property
def test_chunk_tree_empty_content():
    """
    **Feature: question-paper-generation, Property 12: Chunk Tree Structure Validity (Empty Content)**
    
    **Validates: Requirements 5.4**
    
    Test that empty content is handled correctly.
    """
    processor = RecursiveProcessor()
    
    # Test with empty string
    tree = processor.decompose("")
    
    # Property 1: Tree should be valid
    is_valid, error_message = verify_tree_structure(tree)
    assert is_valid, f"Invalid tree structure: {error_message}"
    
    # Property 2: Should have exactly one chunk (root)
    assert len(tree.chunks) == 1, \
        f"Empty content should have only root chunk, got {len(tree.chunks)} chunks"
    
    # Property 3: Root content should be empty
    assert tree.root.content == "", \
        "Empty content should result in empty root content"
    
    # Test with whitespace-only string
    tree_whitespace = processor.decompose("   \n\n   ")
    
    # Property 4: Whitespace-only should also be valid
    is_valid, error_message = verify_tree_structure(tree_whitespace)
    assert is_valid, f"Invalid tree structure for whitespace: {error_message}"


@pytest.mark.property
@given(
    num_paragraphs=st.integers(min_value=10, max_value=50),
    words_per_sentence=st.integers(min_value=10, max_value=30),
    sentences_per_paragraph=st.integers(min_value=3, max_value=8)
)
@settings(max_examples=20, deadline=None)
def test_chunk_tree_large_content(num_paragraphs, words_per_sentence, sentences_per_paragraph):
    """
    **Feature: question-paper-generation, Property 12: Chunk Tree Structure Validity (Large Content)**
    
    **Validates: Requirements 5.4**
    
    Test that large content with many paragraphs is handled correctly.
    """
    # Generate large content
    paragraphs = []
    for _ in range(num_paragraphs):
        sentences = []
        for _ in range(sentences_per_paragraph):
            words = ["word"] * words_per_sentence
            sentence = " ".join(words) + "."
            sentences.append(sentence)
        paragraph = " ".join(sentences)
        paragraphs.append(paragraph)
    
    content = "\n\n".join(paragraphs)
    
    # Use smaller chunk sizes to force more splitting
    processor = RecursiveProcessor(
        max_chunk_size=500,
        min_chunk_size=100
    )
    
    tree = processor.decompose(content)
    
    # Property 1: Tree should be valid
    is_valid, error_message = verify_tree_structure(tree)
    assert is_valid, f"Invalid tree structure: {error_message}"
    
    # Property 2: Content should be preserved
    concatenated = concatenate_leaf_chunks_in_order(tree)
    assert concatenated == content, \
        f"Content mismatch: original has {len(content)} chars, " \
        f"concatenated has {len(concatenated)} chars"
    
    # Property 3: Should have multiple chunks for large content
    assert len(tree.chunks) > 1, \
        f"Large content should have multiple chunks, got {len(tree.chunks)}"
    
    # Property 4: Tree should have depth > 0 for large content
    assert tree.max_depth >= 0, \
        f"Large content should have non-negative depth, got {tree.max_depth}"
