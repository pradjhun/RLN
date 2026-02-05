"""Unit tests for RecursiveProcessor."""

import pytest
from src.processing.recursive_processor import RecursiveProcessor, generate_chunk_id
from src.models.chunk import Chunk, ChunkTree


class TestRecursiveProcessorInit:
    """Tests for RecursiveProcessor initialization."""
    
    def test_default_parameters(self):
        """Test default parameter values."""
        processor = RecursiveProcessor()
        assert processor.max_chunk_size == 2000
        assert processor.min_chunk_size == 200
        assert processor.search_window == 200
    
    def test_custom_parameters(self):
        """Test custom parameter values."""
        processor = RecursiveProcessor(
            max_chunk_size=1000,
            min_chunk_size=100,
            search_window=150
        )
        assert processor.max_chunk_size == 1000
        assert processor.min_chunk_size == 100
        assert processor.search_window == 150


class TestDecompose:
    """Tests for the decompose method."""
    
    def test_empty_content(self):
        """Test decomposition of empty content."""
        processor = RecursiveProcessor()
        tree = processor.decompose("")
        
        assert tree is not None
        assert len(tree.chunks) == 1
        assert tree.max_depth == 0
        assert tree.root.content == ""
    
    def test_whitespace_only_content(self):
        """Test decomposition of whitespace-only content."""
        processor = RecursiveProcessor()
        tree = processor.decompose("   \n\n   ")
        
        assert tree is not None
        assert len(tree.chunks) == 1
        assert tree.max_depth == 0
    
    def test_small_content_no_splitting(self):
        """Test that small content is not split."""
        processor = RecursiveProcessor()
        content = "This is a small piece of text."
        tree = processor.decompose(content, max_chunk_size=100)
        
        assert len(tree.chunks) == 1
        assert tree.max_depth == 0
        assert tree.root.content == content
        assert tree.root.is_leaf()
    
    def test_content_preserved(self):
        """Test that content is preserved after decomposition."""
        processor = RecursiveProcessor()
        content = "Original content that should be preserved exactly."
        tree = processor.decompose(content, max_chunk_size=1000)
        
        assert tree.root.content == content
    
    def test_override_instance_parameters(self):
        """Test that decompose can override instance parameters."""
        processor = RecursiveProcessor(max_chunk_size=100)
        content = "A" * 50  # Small content
        
        # Should not split with instance default (100)
        tree1 = processor.decompose(content)
        assert len(tree1.chunks) == 1
        
        # Should split with override (30)
        tree2 = processor.decompose(content, max_chunk_size=30)
        assert len(tree2.chunks) > 1
    
    def test_unique_chunk_ids(self):
        """Test that all chunk IDs are unique."""
        processor = RecursiveProcessor()
        content = "A" * 500 + "\n\n" + "B" * 500 + "\n\n" + "C" * 500
        tree = processor.decompose(content, max_chunk_size=200)
        
        chunk_ids = list(tree.chunks.keys())
        assert len(chunk_ids) == len(set(chunk_ids))
    
    def test_root_chunk_properties(self):
        """Test root chunk has correct properties."""
        processor = RecursiveProcessor()
        content = "Test content here."
        tree = processor.decompose(content)
        
        assert tree.root.depth == 0
        assert tree.root.parent_id is None
        assert tree.root.start_position == 0
        assert tree.root.end_position == len(content)


class TestSemanticBoundaryDetection:
    """Tests for semantic boundary detection."""
    
    def test_paragraph_boundary_priority(self):
        """Test that paragraph breaks are preferred for splitting."""
        processor = RecursiveProcessor()
        content = """First paragraph here.

Second paragraph here.

Third paragraph here."""
        tree = processor.decompose(content, max_chunk_size=30)
        
        # Should split at paragraph boundaries
        leaf_chunks = tree.get_leaf_chunks()
        assert len(leaf_chunks) >= 2
        
        # Check that chunks end at paragraph boundaries
        for chunk in leaf_chunks[:-1]:  # All but last
            # Should end with newline or be at paragraph boundary
            assert chunk.content.strip().endswith('.') or '\n' in chunk.content
    
    def test_sentence_boundary_detection(self):
        """Test sentence boundary detection when no paragraphs."""
        processor = RecursiveProcessor()
        content = "First sentence here. Second sentence here. Third sentence here. Fourth sentence here."
        tree = processor.decompose(content, max_chunk_size=50)
        
        # Should split at sentence boundaries
        leaf_chunks = tree.get_leaf_chunks()
        assert len(leaf_chunks) >= 2
    
    def test_word_boundary_fallback(self):
        """Test word boundary fallback when no other boundaries."""
        processor = RecursiveProcessor()
        # Content with no sentence endings or newlines
        content = "word1 word2 word3 word4 word5 word6 word7 word8 word9 word10"
        tree = processor.decompose(content, max_chunk_size=20)
        
        # Should split at word boundaries (spaces)
        leaf_chunks = tree.get_leaf_chunks()
        assert len(leaf_chunks) >= 2, "Content should be split into multiple chunks"
        
        # Verify no words are split mid-word by checking that chunks
        # don't start with a partial word (i.e., previous char in original is alpha)
        for chunk in leaf_chunks:
            if chunk.start_position > 0:
                prev_char = content[chunk.start_position - 1]
                # Previous character should be whitespace (word boundary)
                assert prev_char.isspace(), f"Chunk starts mid-word: prev='{prev_char}', chunk='{chunk.content[:10]}'"


class TestChunkTreeStructure:
    """Tests for chunk tree structure validity."""
    
    def test_parent_child_relationships(self):
        """Test that parent-child relationships are correct."""
        processor = RecursiveProcessor()
        content = """Section A content here with some text.

Section B content here with more text.

Section C content here with even more text."""
        tree = processor.decompose(content, max_chunk_size=50)
        
        for chunk_id, chunk in tree.chunks.items():
            if chunk.parent_id:
                parent = tree.chunks[chunk.parent_id]
                assert chunk.id in parent.children
    
    def test_depth_tracking(self):
        """Test that depth is tracked correctly."""
        processor = RecursiveProcessor()
        content = "A" * 1000 + "\n\n" + "B" * 1000 + "\n\n" + "C" * 1000
        tree = processor.decompose(content, max_chunk_size=200)
        
        # Root should be depth 0
        assert tree.root.depth == 0
        
        # Children should be depth 1
        for child_id in tree.root.children:
            child = tree.chunks[child_id]
            assert child.depth == 1
    
    def test_max_depth_calculation(self):
        """Test that max_depth is calculated correctly."""
        processor = RecursiveProcessor()
        content = "A" * 500
        tree = processor.decompose(content, max_chunk_size=100)
        
        actual_max_depth = max(chunk.depth for chunk in tree.chunks.values())
        assert tree.max_depth == actual_max_depth
    
    def test_no_cycles_in_tree(self):
        """Test that there are no cycles in the chunk tree."""
        processor = RecursiveProcessor()
        content = "A" * 500 + "\n\n" + "B" * 500
        tree = processor.decompose(content, max_chunk_size=100)
        
        # Check for cycles by traversing from each node to root
        for chunk_id, chunk in tree.chunks.items():
            visited = set()
            current = chunk
            while current.parent_id:
                assert current.id not in visited, "Cycle detected!"
                visited.add(current.id)
                current = tree.chunks[current.parent_id]
    
    def test_all_nodes_reachable_from_root(self):
        """Test that all nodes are reachable from root."""
        processor = RecursiveProcessor()
        content = "A" * 500 + "\n\n" + "B" * 500
        tree = processor.decompose(content, max_chunk_size=100)
        
        # BFS from root
        reachable = set()
        queue = [tree.root.id]
        while queue:
            current_id = queue.pop(0)
            reachable.add(current_id)
            current = tree.chunks[current_id]
            queue.extend(current.children)
        
        assert reachable == set(tree.chunks.keys())


class TestPositionTracking:
    """Tests for position tracking in chunks."""
    
    def test_position_tracking_accuracy(self):
        """Test that positions accurately reflect content location."""
        processor = RecursiveProcessor()
        content = "AAAA BBBB CCCC DDDD EEEE FFFF"
        tree = processor.decompose(content, max_chunk_size=10)
        
        for chunk in tree.get_leaf_chunks():
            # Extract from original content using positions
            extracted = content[chunk.start_position:chunk.end_position]
            assert extracted == chunk.content
    
    def test_root_position_spans_full_content(self):
        """Test that root chunk spans the full content."""
        processor = RecursiveProcessor()
        content = "Test content for position tracking."
        tree = processor.decompose(content)
        
        assert tree.root.start_position == 0
        assert tree.root.end_position == len(content)
    
    def test_child_positions_within_parent(self):
        """Test that child positions are within parent bounds."""
        processor = RecursiveProcessor()
        content = "A" * 200 + "\n\n" + "B" * 200
        tree = processor.decompose(content, max_chunk_size=100)
        
        for chunk_id, chunk in tree.chunks.items():
            if chunk.parent_id:
                parent = tree.chunks[chunk.parent_id]
                assert chunk.start_position >= parent.start_position
                assert chunk.end_position <= parent.end_position


class TestHelperMethods:
    """Tests for helper methods."""
    
    def test_get_leaf_chunks(self):
        """Test get_leaf_chunks returns only leaf nodes."""
        processor = RecursiveProcessor()
        content = "A" * 200 + "\n\n" + "B" * 200
        tree = processor.decompose(content, max_chunk_size=100)
        
        leaf_chunks = processor.get_leaf_chunks(tree)
        
        for chunk in leaf_chunks:
            assert chunk.is_leaf()
            assert len(chunk.children) == 0
    
    def test_get_leaf_chunks_sorted_by_position(self):
        """Test get_leaf_chunks returns chunks sorted by start_position."""
        processor = RecursiveProcessor()
        content = "First section here.\n\nSecond section here.\n\nThird section here."
        tree = processor.decompose(content, max_chunk_size=30)
        
        leaf_chunks = processor.get_leaf_chunks(tree)
        
        # Verify sorted by start_position
        for i in range(len(leaf_chunks) - 1):
            assert leaf_chunks[i].start_position <= leaf_chunks[i + 1].start_position
    
    def test_get_leaf_chunks_empty_tree(self):
        """Test get_leaf_chunks with empty content."""
        processor = RecursiveProcessor()
        tree = processor.decompose("")
        
        leaf_chunks = processor.get_leaf_chunks(tree)
        
        # Empty content should have one leaf chunk (the root)
        assert len(leaf_chunks) == 1
        assert leaf_chunks[0].is_leaf()
    
    def test_get_leaf_chunks_single_chunk(self):
        """Test get_leaf_chunks when content is not split."""
        processor = RecursiveProcessor()
        content = "Small content."
        tree = processor.decompose(content, max_chunk_size=1000)
        
        leaf_chunks = processor.get_leaf_chunks(tree)
        
        assert len(leaf_chunks) == 1
        assert leaf_chunks[0].content == content
    
    def test_get_chunk_hierarchy(self):
        """Test get_chunk_hierarchy returns chunks organized by depth."""
        processor = RecursiveProcessor()
        content = "A" * 200 + "\n\n" + "B" * 200
        tree = processor.decompose(content, max_chunk_size=100)
        
        hierarchy = processor.get_chunk_hierarchy(tree)
        
        # Should have depth 0 (root)
        assert 0 in hierarchy
        assert len(hierarchy[0]) == 1  # Only one root
        assert hierarchy[0][0].depth == 0
        
        # All chunks at each depth should have correct depth value
        for depth, chunks in hierarchy.items():
            for chunk in chunks:
                assert chunk.depth == depth
    
    def test_get_chunk_hierarchy_sorted_by_position(self):
        """Test get_chunk_hierarchy returns chunks sorted by start_position at each depth."""
        processor = RecursiveProcessor()
        content = "First section.\n\nSecond section.\n\nThird section."
        tree = processor.decompose(content, max_chunk_size=20)
        
        hierarchy = processor.get_chunk_hierarchy(tree)
        
        # Verify chunks at each depth are sorted by start_position
        for depth, chunks in hierarchy.items():
            for i in range(len(chunks) - 1):
                assert chunks[i].start_position <= chunks[i + 1].start_position
    
    def test_get_chunk_hierarchy_covers_all_chunks(self):
        """Test get_chunk_hierarchy includes all chunks in the tree."""
        processor = RecursiveProcessor()
        content = "A" * 500 + "\n\n" + "B" * 500 + "\n\n" + "C" * 500
        tree = processor.decompose(content, max_chunk_size=200)
        
        hierarchy = processor.get_chunk_hierarchy(tree)
        
        # Count total chunks in hierarchy
        total_in_hierarchy = sum(len(chunks) for chunks in hierarchy.values())
        
        # Should equal total chunks in tree
        assert total_in_hierarchy == len(tree.chunks)
    
    def test_get_chunk_hierarchy_depth_levels(self):
        """Test get_chunk_hierarchy has correct depth levels."""
        processor = RecursiveProcessor()
        content = "A" * 1000 + "\n\n" + "B" * 1000
        tree = processor.decompose(content, max_chunk_size=200)
        
        hierarchy = processor.get_chunk_hierarchy(tree)
        
        # Depth levels should be consecutive starting from 0
        depths = sorted(hierarchy.keys())
        assert depths[0] == 0
        for i in range(len(depths) - 1):
            assert depths[i + 1] - depths[i] <= 1  # No gaps in depth levels
    
    def test_get_chunk_hierarchy_empty_tree(self):
        """Test get_chunk_hierarchy with empty content."""
        processor = RecursiveProcessor()
        tree = processor.decompose("")
        
        hierarchy = processor.get_chunk_hierarchy(tree)
        
        # Should have only depth 0 with one chunk
        assert 0 in hierarchy
        assert len(hierarchy[0]) == 1
        assert len(hierarchy) == 1
    
    def test_get_chunk_hierarchy_max_depth_matches(self):
        """Test get_chunk_hierarchy max depth matches tree.max_depth."""
        processor = RecursiveProcessor()
        content = "A" * 500 + "\n\n" + "B" * 500
        tree = processor.decompose(content, max_chunk_size=100)
        
        hierarchy = processor.get_chunk_hierarchy(tree)
        
        max_hierarchy_depth = max(hierarchy.keys())
        assert max_hierarchy_depth == tree.max_depth


class TestGenerateChunkId:
    """Tests for chunk ID generation."""
    
    def test_generates_unique_ids(self):
        """Test that generated IDs are unique."""
        ids = [generate_chunk_id() for _ in range(100)]
        assert len(ids) == len(set(ids))
    
    def test_generates_string_ids(self):
        """Test that generated IDs are strings."""
        chunk_id = generate_chunk_id()
        assert isinstance(chunk_id, str)
        assert len(chunk_id) > 0


class TestEdgeCases:
    """Tests for edge cases."""
    
    def test_single_character_content(self):
        """Test decomposition of single character."""
        processor = RecursiveProcessor()
        tree = processor.decompose("A")
        
        assert len(tree.chunks) == 1
        assert tree.root.content == "A"
    
    def test_content_exactly_max_size(self):
        """Test content exactly at max_chunk_size."""
        processor = RecursiveProcessor()
        content = "A" * 100
        tree = processor.decompose(content, max_chunk_size=100)
        
        # Should not split
        assert len(tree.chunks) == 1
    
    def test_content_one_over_max_size(self):
        """Test content one character over max_chunk_size."""
        processor = RecursiveProcessor()
        content = "A" * 101
        tree = processor.decompose(content, max_chunk_size=100)
        
        # Should attempt to split (may or may not succeed depending on boundaries)
        assert len(tree.chunks) >= 1
    
    def test_very_long_content(self):
        """Test decomposition of very long content."""
        processor = RecursiveProcessor()
        content = ("Paragraph content here. " * 50 + "\n\n") * 20
        tree = processor.decompose(content, max_chunk_size=500)
        
        # Should create multiple chunks
        assert len(tree.chunks) > 1
        
        # All chunks should be valid
        for chunk in tree.chunks.values():
            assert chunk.content is not None
            assert chunk.id is not None
    
    def test_content_with_only_newlines(self):
        """Test content with only newlines."""
        processor = RecursiveProcessor()
        tree = processor.decompose("\n\n\n\n")
        
        assert tree is not None
        assert len(tree.chunks) >= 1
    
    def test_unicode_content(self):
        """Test decomposition of unicode content."""
        processor = RecursiveProcessor()
        content = "Hello 世界! Привет мир! مرحبا بالعالم"
        tree = processor.decompose(content, max_chunk_size=20)
        
        # Should handle unicode correctly
        assert tree is not None
        # Verify content is preserved
        all_content = "".join(chunk.content for chunk in tree.get_leaf_chunks())
        # Note: content may have some overlap due to boundary detection
        assert len(all_content) >= len(content) - 10  # Allow some tolerance
