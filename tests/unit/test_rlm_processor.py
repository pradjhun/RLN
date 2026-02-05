"""Unit tests for RLMProcessor.

Tests the RLM (Recursive Language Model) processor for bottom-up
recursive processing of content to generate questions.

Requirements: 5.1, 6.3, 7.1
"""

import pytest
from unittest.mock import Mock, MagicMock, patch
from typing import List, Dict

from src.processing.rlm_processor import RLMProcessor, ProcessingResult
from src.processing.recursive_processor import RecursiveProcessor
from src.processing.content_analyzer import ContentAnalyzer
from src.processing.question_generator import QuestionGenerator
from src.models.chunk import Chunk, ChunkTree
from src.models.concept import Concept
from src.models.question import Question
from src.models.enums import QuestionType, DifficultyLevel, ConceptType


# =============================================================================
# Test Fixtures
# =============================================================================

@pytest.fixture
def mock_recursive_processor():
    """Create a mock RecursiveProcessor."""
    return Mock(spec=RecursiveProcessor)


@pytest.fixture
def mock_content_analyzer():
    """Create a mock ContentAnalyzer."""
    return Mock(spec=ContentAnalyzer)


@pytest.fixture
def mock_question_generator():
    """Create a mock QuestionGenerator."""
    return Mock(spec=QuestionGenerator)


@pytest.fixture
def sample_chunk():
    """Create a sample leaf chunk."""
    return Chunk(
        id="chunk-1",
        content="Photosynthesis is the process by which plants convert light energy into chemical energy.",
        start_position=0,
        end_position=85,
        depth=1,
        parent_id="root-chunk",
        children=[]
    )


@pytest.fixture
def sample_root_chunk():
    """Create a sample root chunk with children."""
    return Chunk(
        id="root-chunk",
        content="Chapter on Photosynthesis. Photosynthesis is important for life on Earth.",
        start_position=0,
        end_position=200,
        depth=0,
        parent_id=None,
        children=["chunk-1", "chunk-2"]
    )


@pytest.fixture
def sample_chunk_tree(sample_root_chunk, sample_chunk):
    """Create a sample chunk tree."""
    chunk2 = Chunk(
        id="chunk-2",
        content="The Calvin cycle uses ATP and NADPH to fix carbon dioxide into glucose.",
        start_position=86,
        end_position=155,
        depth=1,
        parent_id="root-chunk",
        children=[]
    )
    
    return ChunkTree(
        root=sample_root_chunk,
        chunks={
            sample_root_chunk.id: sample_root_chunk,
            sample_chunk.id: sample_chunk,
            chunk2.id: chunk2
        },
        max_depth=1
    )


@pytest.fixture
def sample_concepts():
    """Create sample concepts."""
    return [
        Concept(
            text="Photosynthesis",
            relevance_score=0.9,
            concept_type=ConceptType.PROCESS,
            context="Plants convert light energy",
            source_chunk_id="chunk-1"
        ),
        Concept(
            text="Light energy",
            relevance_score=0.8,
            concept_type=ConceptType.TERM,
            context="Energy from sunlight",
            source_chunk_id="chunk-1"
        ),
        Concept(
            text="Chemical energy",
            relevance_score=0.7,
            concept_type=ConceptType.TERM,
            context="Stored in glucose",
            source_chunk_id="chunk-1"
        )
    ]


@pytest.fixture
def sample_questions():
    """Create sample questions."""
    return [
        Question(
            id="q-1",
            text="What is photosynthesis?",
            question_type=QuestionType.MULTIPLE_CHOICE,
            difficulty=DifficultyLevel.EASY,
            options=["A process", "A chemical", "A plant", "An animal"],
            answer_key="A process"
        ),
        Question(
            id="q-2",
            text="Explain the role of light in photosynthesis.",
            question_type=QuestionType.SHORT_ANSWER,
            difficulty=DifficultyLevel.MEDIUM,
            answer_key="Light provides energy for the process."
        )
    ]


# =============================================================================
# Test RLMProcessor Initialization
# =============================================================================

class TestRLMProcessorInit:
    """Tests for RLMProcessor initialization."""
    
    def test_init_with_defaults(self):
        """Test initialization with default components."""
        with patch('src.processing.rlm_processor.RecursiveProcessor') as mock_rp, \
             patch('src.processing.rlm_processor.ContentAnalyzer') as mock_ca, \
             patch('src.processing.rlm_processor.QuestionGenerator') as mock_qg:
            
            processor = RLMProcessor()
            
            assert processor.max_chunk_size == RLMProcessor.DEFAULT_MAX_CHUNK_SIZE
            assert processor.min_chunk_size == RLMProcessor.DEFAULT_MIN_CHUNK_SIZE
    
    def test_init_with_custom_components(
        self,
        mock_recursive_processor,
        mock_content_analyzer,
        mock_question_generator
    ):
        """Test initialization with custom components."""
        processor = RLMProcessor(
            recursive_processor=mock_recursive_processor,
            content_analyzer=mock_content_analyzer,
            question_generator=mock_question_generator,
            max_chunk_size=3000,
            min_chunk_size=300
        )
        
        assert processor.recursive_processor is mock_recursive_processor
        assert processor.content_analyzer is mock_content_analyzer
        assert processor.question_generator is mock_question_generator
        assert processor.max_chunk_size == 3000
        assert processor.min_chunk_size == 300


# =============================================================================
# Test ProcessingResult
# =============================================================================

class TestProcessingResult:
    """Tests for ProcessingResult data class."""
    
    def test_processing_result_creation(self, sample_concepts, sample_questions):
        """Test creating a ProcessingResult."""
        result = ProcessingResult(
            concepts=sample_concepts,
            questions=sample_questions,
            chunk_id="test-chunk",
            depth=1
        )
        
        assert result.concepts == sample_concepts
        assert result.questions == sample_questions
        assert result.chunk_id == "test-chunk"
        assert result.depth == 1
    
    def test_processing_result_repr(self, sample_concepts, sample_questions):
        """Test ProcessingResult string representation."""
        result = ProcessingResult(
            concepts=sample_concepts,
            questions=sample_questions,
            chunk_id="test-chunk",
            depth=2
        )
        
        repr_str = repr(result)
        assert "test-chunk" in repr_str
        assert "depth=2" in repr_str
        assert f"concepts={len(sample_concepts)}" in repr_str
        assert f"questions={len(sample_questions)}" in repr_str


# =============================================================================
# Test process_chapter Method
# =============================================================================

class TestProcessChapter:
    """Tests for the process_chapter method."""
    
    def test_process_chapter_empty_content(
        self,
        mock_recursive_processor,
        mock_content_analyzer,
        mock_question_generator
    ):
        """Test processing empty chapter content."""
        processor = RLMProcessor(
            recursive_processor=mock_recursive_processor,
            content_analyzer=mock_content_analyzer,
            question_generator=mock_question_generator
        )
        
        result = processor.process_chapter(
            chapter_content="",
            question_types=[QuestionType.MULTIPLE_CHOICE],
            difficulty=DifficultyLevel.EASY,
            count=5
        )
        
        assert result == []
        mock_recursive_processor.decompose.assert_not_called()
    
    def test_process_chapter_whitespace_only(
        self,
        mock_recursive_processor,
        mock_content_analyzer,
        mock_question_generator
    ):
        """Test processing whitespace-only content."""
        processor = RLMProcessor(
            recursive_processor=mock_recursive_processor,
            content_analyzer=mock_content_analyzer,
            question_generator=mock_question_generator
        )
        
        result = processor.process_chapter(
            chapter_content="   \n\t  ",
            question_types=[QuestionType.MULTIPLE_CHOICE],
            difficulty=DifficultyLevel.EASY,
            count=5
        )
        
        assert result == []

    
    def test_process_chapter_no_question_types(
        self,
        mock_recursive_processor,
        mock_content_analyzer,
        mock_question_generator
    ):
        """Test processing with no question types."""
        processor = RLMProcessor(
            recursive_processor=mock_recursive_processor,
            content_analyzer=mock_content_analyzer,
            question_generator=mock_question_generator
        )
        
        result = processor.process_chapter(
            chapter_content="Some content",
            question_types=[],
            difficulty=DifficultyLevel.EASY,
            count=5
        )
        
        assert result == []
    
    def test_process_chapter_zero_count(
        self,
        mock_recursive_processor,
        mock_content_analyzer,
        mock_question_generator
    ):
        """Test processing with zero question count."""
        processor = RLMProcessor(
            recursive_processor=mock_recursive_processor,
            content_analyzer=mock_content_analyzer,
            question_generator=mock_question_generator
        )
        
        result = processor.process_chapter(
            chapter_content="Some content",
            question_types=[QuestionType.MULTIPLE_CHOICE],
            difficulty=DifficultyLevel.EASY,
            count=0
        )
        
        assert result == []

    
    def test_process_chapter_negative_count(
        self,
        mock_recursive_processor,
        mock_content_analyzer,
        mock_question_generator
    ):
        """Test processing with negative question count."""
        processor = RLMProcessor(
            recursive_processor=mock_recursive_processor,
            content_analyzer=mock_content_analyzer,
            question_generator=mock_question_generator
        )
        
        result = processor.process_chapter(
            chapter_content="Some content",
            question_types=[QuestionType.MULTIPLE_CHOICE],
            difficulty=DifficultyLevel.EASY,
            count=-5
        )
        
        assert result == []
    
    def test_process_chapter_success(
        self,
        mock_recursive_processor,
        mock_content_analyzer,
        mock_question_generator,
        sample_chunk_tree,
        sample_concepts,
        sample_questions
    ):
        """Test successful chapter processing."""
        # Setup mocks
        mock_recursive_processor.decompose.return_value = sample_chunk_tree
        mock_content_analyzer.analyze_chunk.return_value = sample_concepts
        mock_content_analyzer.aggregate_concepts.return_value = sample_concepts
        mock_content_analyzer.rank_concepts.return_value = sample_concepts
        mock_question_generator.generate_questions.return_value = sample_questions
        
        processor = RLMProcessor(
            recursive_processor=mock_recursive_processor,
            content_analyzer=mock_content_analyzer,
            question_generator=mock_question_generator
        )
        
        result = processor.process_chapter(
            chapter_content="Photosynthesis is the process...",
            question_types=[QuestionType.MULTIPLE_CHOICE],
            difficulty=DifficultyLevel.EASY,
            count=5
        )
        
        # Verify decompose was called
        mock_recursive_processor.decompose.assert_called_once()
        
        # Verify questions were generated
        assert len(result) > 0


# =============================================================================
# Test _process_tree_bottom_up Method
# =============================================================================

class TestProcessTreeBottomUp:
    """Tests for the _process_tree_bottom_up method."""
    
    def test_process_tree_bottom_up_leaf_chunks(
        self,
        mock_recursive_processor,
        mock_content_analyzer,
        mock_question_generator,
        sample_chunk_tree,
        sample_concepts
    ):
        """Test bottom-up processing extracts concepts from leaf chunks."""
        mock_content_analyzer.analyze_chunk.return_value = sample_concepts
        mock_content_analyzer.aggregate_concepts.return_value = sample_concepts
        
        processor = RLMProcessor(
            recursive_processor=mock_recursive_processor,
            content_analyzer=mock_content_analyzer,
            question_generator=mock_question_generator
        )
        
        result = processor._process_tree_bottom_up(sample_chunk_tree)
        
        # Should have concepts for all chunks
        assert len(result) == len(sample_chunk_tree.chunks)
        
        # Leaf chunks should have been analyzed
        assert mock_content_analyzer.analyze_chunk.call_count >= 2
    
    def test_process_tree_bottom_up_aggregates_at_parent(
        self,
        mock_recursive_processor,
        mock_content_analyzer,
        mock_question_generator,
        sample_chunk_tree,
        sample_concepts
    ):
        """Test that parent nodes aggregate child concepts."""
        mock_content_analyzer.analyze_chunk.return_value = sample_concepts
        mock_content_analyzer.aggregate_concepts.return_value = sample_concepts
        
        processor = RLMProcessor(
            recursive_processor=mock_recursive_processor,
            content_analyzer=mock_content_analyzer,
            question_generator=mock_question_generator
        )
        
        result = processor._process_tree_bottom_up(sample_chunk_tree)
        
        # aggregate_concepts should be called for parent node
        mock_content_analyzer.aggregate_concepts.assert_called()


# =============================================================================
# Test _aggregate_child_concepts Method
# =============================================================================

class TestAggregateChildConcepts:
    """Tests for the _aggregate_child_concepts method."""
    
    def test_aggregate_child_concepts_success(
        self,
        mock_recursive_processor,
        mock_content_analyzer,
        mock_question_generator,
        sample_chunk_tree,
        sample_concepts
    ):
        """Test successful aggregation of child concepts."""
        mock_content_analyzer.aggregate_concepts.return_value = sample_concepts
        
        processor = RLMProcessor(
            recursive_processor=mock_recursive_processor,
            content_analyzer=mock_content_analyzer,
            question_generator=mock_question_generator
        )
        
        # Create child concepts dict
        child_concepts = {
            "chunk-1": sample_concepts[:2],
            "chunk-2": sample_concepts[2:]
        }
        
        parent_chunk = sample_chunk_tree.root
        
        result = processor._aggregate_child_concepts(
            parent_chunk=parent_chunk,
            child_concepts=child_concepts,
            tree=sample_chunk_tree
        )
        
        mock_content_analyzer.aggregate_concepts.assert_called_once()
        assert result == sample_concepts
    
    def test_aggregate_child_concepts_no_children(
        self,
        mock_recursive_processor,
        mock_content_analyzer,
        mock_question_generator,
        sample_chunk
    ):
        """Test aggregation with no child concepts."""
        processor = RLMProcessor(
            recursive_processor=mock_recursive_processor,
            content_analyzer=mock_content_analyzer,
            question_generator=mock_question_generator
        )
        
        # Leaf chunk has no children
        result = processor._aggregate_child_concepts(
            parent_chunk=sample_chunk,
            child_concepts={},
            tree=Mock()
        )
        
        assert result == []


# =============================================================================
# Test _calculate_level_distribution Method
# =============================================================================

class TestCalculateLevelDistribution:
    """Tests for the _calculate_level_distribution method."""
    
    def test_distribution_single_chunk(
        self,
        mock_recursive_processor,
        mock_content_analyzer,
        mock_question_generator
    ):
        """Test distribution with single chunk (depth 0 only)."""
        # Create a single-chunk tree
        root = Chunk(
            id="root",
            content="Single chunk content",
            start_position=0,
            end_position=20,
            depth=0,
            parent_id=None,
            children=[]
        )
        tree = ChunkTree(root=root, chunks={root.id: root}, max_depth=0)
        
        processor = RLMProcessor(
            recursive_processor=mock_recursive_processor,
            content_analyzer=mock_content_analyzer,
            question_generator=mock_question_generator
        )
        
        distribution = processor._calculate_level_distribution(tree, 10)
        
        assert distribution == {0: 10}
    
    def test_distribution_multi_level(
        self,
        mock_recursive_processor,
        mock_content_analyzer,
        mock_question_generator,
        sample_chunk_tree
    ):
        """Test distribution across multiple levels."""
        processor = RLMProcessor(
            recursive_processor=mock_recursive_processor,
            content_analyzer=mock_content_analyzer,
            question_generator=mock_question_generator
        )
        
        distribution = processor._calculate_level_distribution(sample_chunk_tree, 10)
        
        # Should have questions at both levels
        assert len(distribution) > 0
        # Total should equal requested count
        assert sum(distribution.values()) == 10


# =============================================================================
# Test process_recursive Method
# =============================================================================

class TestProcessRecursive:
    """Tests for the process_recursive method."""
    
    def test_process_recursive_leaf_chunk(
        self,
        mock_recursive_processor,
        mock_content_analyzer,
        mock_question_generator,
        sample_chunk,
        sample_concepts,
        sample_questions
    ):
        """Test recursive processing of a leaf chunk."""
        mock_content_analyzer.analyze_chunk.return_value = sample_concepts
        mock_question_generator.generate_questions.return_value = sample_questions
        
        # Create a simple tree with just the leaf chunk
        tree = ChunkTree(
            root=sample_chunk,
            chunks={sample_chunk.id: sample_chunk},
            max_depth=1
        )
        
        processor = RLMProcessor(
            recursive_processor=mock_recursive_processor,
            content_analyzer=mock_content_analyzer,
            question_generator=mock_question_generator
        )
        
        result = processor.process_recursive(
            chunk=sample_chunk,
            tree=tree,
            question_types=[QuestionType.MULTIPLE_CHOICE],
            difficulty=DifficultyLevel.EASY
        )
        
        assert isinstance(result, ProcessingResult)
        assert result.chunk_id == sample_chunk.id
        assert result.depth == sample_chunk.depth
        mock_content_analyzer.analyze_chunk.assert_called_once_with(sample_chunk)

    
    def test_process_recursive_parent_chunk(
        self,
        mock_recursive_processor,
        mock_content_analyzer,
        mock_question_generator,
        sample_chunk_tree,
        sample_concepts,
        sample_questions
    ):
        """Test recursive processing of a parent chunk with children."""
        mock_content_analyzer.analyze_chunk.return_value = sample_concepts
        mock_content_analyzer.aggregate_concepts.return_value = sample_concepts
        mock_content_analyzer.rank_concepts.return_value = sample_concepts
        mock_question_generator.generate_questions.return_value = sample_questions
        
        processor = RLMProcessor(
            recursive_processor=mock_recursive_processor,
            content_analyzer=mock_content_analyzer,
            question_generator=mock_question_generator
        )
        
        result = processor.process_recursive(
            chunk=sample_chunk_tree.root,
            tree=sample_chunk_tree,
            question_types=[QuestionType.MULTIPLE_CHOICE],
            difficulty=DifficultyLevel.EASY
        )
        
        assert isinstance(result, ProcessingResult)
        assert result.chunk_id == sample_chunk_tree.root.id
        assert result.depth == 0
        
        # Should have processed children first
        assert mock_content_analyzer.analyze_chunk.call_count >= 2
        
        # Should have aggregated child concepts
        mock_content_analyzer.aggregate_concepts.assert_called()


# =============================================================================
# Test Error Handling
# =============================================================================

class TestErrorHandling:
    """Tests for error handling in RLMProcessor."""
    
    def test_process_chapter_handles_decompose_error(
        self,
        mock_recursive_processor,
        mock_content_analyzer,
        mock_question_generator
    ):
        """Test that decompose errors are handled gracefully."""
        mock_recursive_processor.decompose.side_effect = Exception("Decompose failed")
        
        processor = RLMProcessor(
            recursive_processor=mock_recursive_processor,
            content_analyzer=mock_content_analyzer,
            question_generator=mock_question_generator
        )
        
        result = processor.process_chapter(
            chapter_content="Some content",
            question_types=[QuestionType.MULTIPLE_CHOICE],
            difficulty=DifficultyLevel.EASY,
            count=5
        )
        
        assert result == []
    
    def test_process_leaf_chunk_handles_analyzer_error(
        self,
        mock_recursive_processor,
        mock_content_analyzer,
        mock_question_generator,
        sample_chunk
    ):
        """Test that analyzer errors are handled gracefully."""
        mock_content_analyzer.analyze_chunk.side_effect = Exception("Analysis failed")
        
        processor = RLMProcessor(
            recursive_processor=mock_recursive_processor,
            content_analyzer=mock_content_analyzer,
            question_generator=mock_question_generator
        )
        
        result = processor._process_leaf_chunk(sample_chunk)
        
        assert result == []


# =============================================================================
# Test Multi-Level Question Generation
# =============================================================================

class TestMultiLevelQuestionGeneration:
    """Tests for multi-level question generation."""
    
    def test_generate_questions_multi_level(
        self,
        mock_recursive_processor,
        mock_content_analyzer,
        mock_question_generator,
        sample_chunk_tree,
        sample_concepts,
        sample_questions
    ):
        """Test question generation at multiple abstraction levels."""
        mock_content_analyzer.rank_concepts.return_value = sample_concepts
        mock_question_generator.generate_questions.return_value = sample_questions
        
        processor = RLMProcessor(
            recursive_processor=mock_recursive_processor,
            content_analyzer=mock_content_analyzer,
            question_generator=mock_question_generator
        )
        
        # Create chunk concepts dict
        chunk_concepts = {
            chunk_id: sample_concepts
            for chunk_id in sample_chunk_tree.chunks.keys()
        }
        
        result = processor._generate_questions_multi_level(
            tree=sample_chunk_tree,
            chunk_concepts=chunk_concepts,
            question_types=[QuestionType.MULTIPLE_CHOICE, QuestionType.SHORT_ANSWER],
            difficulty=DifficultyLevel.MEDIUM,
            total_count=10
        )
        
        # Should have generated questions
        assert len(result) > 0
        
        # Question generator should have been called
        mock_question_generator.generate_questions.assert_called()


# =============================================================================
# Test Integration with Real Components (without mocks)
# =============================================================================

class TestRLMProcessorIntegration:
    """Integration tests using real RecursiveProcessor (no LLM calls)."""
    
    def test_decomposition_integration(self):
        """Test that RLMProcessor correctly uses RecursiveProcessor."""
        # Use real RecursiveProcessor, mock the LLM-dependent components
        real_processor = RecursiveProcessor(
            max_chunk_size=100,
            min_chunk_size=20
        )
        mock_analyzer = Mock(spec=ContentAnalyzer)
        mock_generator = Mock(spec=QuestionGenerator)
        
        # Setup mocks to return empty results
        mock_analyzer.analyze_chunk.return_value = []
        mock_analyzer.aggregate_concepts.return_value = []
        mock_analyzer.rank_concepts.return_value = []
        mock_generator.generate_questions.return_value = []
        
        processor = RLMProcessor(
            recursive_processor=real_processor,
            content_analyzer=mock_analyzer,
            question_generator=mock_generator
        )
        
        content = """
        Introduction to Biology.
        
        Biology is the study of life. It encompasses many different fields
        including genetics, ecology, and molecular biology.
        
        Cells are the basic unit of life. All living organisms are made of cells.
        """
        
        result = processor.process_chapter(
            chapter_content=content,
            question_types=[QuestionType.MULTIPLE_CHOICE],
            difficulty=DifficultyLevel.EASY,
            count=5
        )
        
        # Should have called analyze_chunk for leaf chunks
        assert mock_analyzer.analyze_chunk.call_count > 0


# =============================================================================
# Test Question Type Distribution
# =============================================================================

class TestQuestionTypeDistribution:
    """Tests for question type distribution in generation."""
    
    def test_generate_questions_for_level_distributes_types(
        self,
        mock_recursive_processor,
        mock_content_analyzer,
        mock_question_generator,
        sample_concepts,
        sample_questions
    ):
        """Test that questions are distributed across types."""
        mock_question_generator.generate_questions.return_value = sample_questions[:1]
        
        processor = RLMProcessor(
            recursive_processor=mock_recursive_processor,
            content_analyzer=mock_content_analyzer,
            question_generator=mock_question_generator
        )
        
        result = processor._generate_questions_for_level(
            concepts=sample_concepts,
            question_types=[QuestionType.MULTIPLE_CHOICE, QuestionType.SHORT_ANSWER],
            difficulty=DifficultyLevel.EASY,
            count=4,
            depth=1
        )
        
        # Should have called generate_questions for each type
        assert mock_question_generator.generate_questions.call_count >= 1
    
    def test_generate_questions_for_level_empty_concepts(
        self,
        mock_recursive_processor,
        mock_content_analyzer,
        mock_question_generator
    ):
        """Test generation with empty concepts list."""
        processor = RLMProcessor(
            recursive_processor=mock_recursive_processor,
            content_analyzer=mock_content_analyzer,
            question_generator=mock_question_generator
        )
        
        result = processor._generate_questions_for_level(
            concepts=[],
            question_types=[QuestionType.MULTIPLE_CHOICE],
            difficulty=DifficultyLevel.EASY,
            count=5,
            depth=1
        )
        
        assert result == []
        mock_question_generator.generate_questions.assert_not_called()
