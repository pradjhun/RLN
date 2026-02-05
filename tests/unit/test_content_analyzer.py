"""Unit tests for ContentAnalyzer."""

import json
import pytest
from unittest.mock import Mock, patch, MagicMock

from src.processing.content_analyzer import ContentAnalyzer, MAX_CHUNK_CHARS
from src.models.chunk import Chunk
from src.models.concept import Concept
from src.models.enums import ConceptType
from src.utils.bedrock_client import (
    BedrockClient,
    BedrockError,
    BedrockThrottlingError,
    BedrockValidationError,
)


class TestContentAnalyzerInit:
    """Tests for ContentAnalyzer initialization."""
    
    def test_init_default_client(self):
        """Test initialization with default BedrockClient."""
        with patch('src.processing.content_analyzer.BedrockClient') as mock_client:
            mock_client.return_value = Mock()
            analyzer = ContentAnalyzer()
            
            assert analyzer.bedrock_client is not None
            assert analyzer.max_tokens == ContentAnalyzer.DEFAULT_MAX_TOKENS
            assert analyzer.temperature == ContentAnalyzer.DEFAULT_TEMPERATURE
    
    def test_init_custom_client(self):
        """Test initialization with custom BedrockClient."""
        mock_client = Mock(spec=BedrockClient)
        analyzer = ContentAnalyzer(bedrock_client=mock_client)
        
        assert analyzer.bedrock_client is mock_client
    
    def test_init_custom_parameters(self):
        """Test initialization with custom parameters."""
        mock_client = Mock(spec=BedrockClient)
        analyzer = ContentAnalyzer(
            bedrock_client=mock_client,
            max_tokens=2048,
            temperature=0.7
        )
        
        assert analyzer.max_tokens == 2048
        assert analyzer.temperature == 0.7


class TestAnalyzeChunk:
    """Tests for analyze_chunk method."""
    
    @pytest.fixture
    def mock_bedrock_client(self):
        """Create a mock BedrockClient."""
        return Mock(spec=BedrockClient)
    
    @pytest.fixture
    def sample_chunk(self):
        """Create a sample chunk for testing."""
        return Chunk(
            id="chunk-123",
            content="Photosynthesis is the process by which plants convert light energy into chemical energy.",
            start_position=0,
            end_position=85,
            depth=0,
            parent_id=None,
            children=[]
        )
    
    @pytest.fixture
    def sample_raw_concepts(self):
        """Create sample raw concepts from BedrockClient."""
        return [
            {
                "text": "Photosynthesis",
                "relevance_score": 0.95,
                "concept_type": "process",
                "context": "Core biological process for energy conversion",
                "source_chunk_id": "chunk-123"
            },
            {
                "text": "Light energy",
                "relevance_score": 0.85,
                "concept_type": "term",
                "context": "Input energy source for photosynthesis",
                "source_chunk_id": "chunk-123"
            },
            {
                "text": "Chemical energy",
                "relevance_score": 0.80,
                "concept_type": "term",
                "context": "Output energy form stored in glucose",
                "source_chunk_id": "chunk-123"
            }
        ]
    
    def test_analyze_chunk_success(
        self, mock_bedrock_client, sample_chunk, sample_raw_concepts
    ):
        """Test successful concept extraction from a chunk."""
        mock_bedrock_client.extract_concepts.return_value = sample_raw_concepts
        
        analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
        concepts = analyzer.analyze_chunk(sample_chunk)
        
        # Verify extract_concepts was called correctly
        mock_bedrock_client.extract_concepts.assert_called_once_with(
            text=sample_chunk.content,
            chunk_id=sample_chunk.id,
            max_tokens=ContentAnalyzer.DEFAULT_MAX_TOKENS,
            temperature=ContentAnalyzer.DEFAULT_TEMPERATURE,
        )
        
        # Verify concepts were converted correctly
        assert len(concepts) == 3
        assert all(isinstance(c, Concept) for c in concepts)
        
        # Check first concept
        assert concepts[0].text == "Photosynthesis"
        assert concepts[0].relevance_score == 0.95
        assert concepts[0].concept_type == ConceptType.PROCESS
        assert concepts[0].source_chunk_id == "chunk-123"
    
    def test_analyze_chunk_empty_content(self, mock_bedrock_client):
        """Test that empty chunks return empty list."""
        empty_chunk = Chunk(
            id="empty-chunk",
            content="",
            start_position=0,
            end_position=0,
            depth=0,
            parent_id=None,
            children=[]
        )
        
        analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
        concepts = analyzer.analyze_chunk(empty_chunk)
        
        assert concepts == []
        mock_bedrock_client.extract_concepts.assert_not_called()
    
    def test_analyze_chunk_whitespace_only(self, mock_bedrock_client):
        """Test that whitespace-only chunks return empty list."""
        whitespace_chunk = Chunk(
            id="whitespace-chunk",
            content="   \n\t  ",
            start_position=0,
            end_position=7,
            depth=0,
            parent_id=None,
            children=[]
        )
        
        analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
        concepts = analyzer.analyze_chunk(whitespace_chunk)
        
        assert concepts == []
        mock_bedrock_client.extract_concepts.assert_not_called()
    
    def test_analyze_chunk_bedrock_error(self, mock_bedrock_client, sample_chunk):
        """Test graceful handling of BedrockError."""
        mock_bedrock_client.extract_concepts.side_effect = BedrockError("API error")
        
        analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
        concepts = analyzer.analyze_chunk(sample_chunk)
        
        # Should return empty list, not raise exception
        assert concepts == []
    
    def test_analyze_chunk_throttling_error(self, mock_bedrock_client, sample_chunk):
        """Test graceful handling of BedrockThrottlingError."""
        mock_bedrock_client.extract_concepts.side_effect = BedrockThrottlingError(
            "Rate limit exceeded"
        )
        
        analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
        concepts = analyzer.analyze_chunk(sample_chunk)
        
        assert concepts == []
    
    def test_analyze_chunk_validation_error(self, mock_bedrock_client, sample_chunk):
        """Test graceful handling of BedrockValidationError."""
        mock_bedrock_client.extract_concepts.side_effect = BedrockValidationError(
            "Invalid input"
        )
        
        analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
        concepts = analyzer.analyze_chunk(sample_chunk)
        
        assert concepts == []
    
    def test_analyze_chunk_value_error(self, mock_bedrock_client, sample_chunk):
        """Test graceful handling of ValueError from parsing."""
        mock_bedrock_client.extract_concepts.side_effect = ValueError(
            "Invalid JSON response"
        )
        
        analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
        concepts = analyzer.analyze_chunk(sample_chunk)
        
        assert concepts == []
    
    def test_analyze_chunk_unexpected_error(self, mock_bedrock_client, sample_chunk):
        """Test graceful handling of unexpected errors."""
        mock_bedrock_client.extract_concepts.side_effect = RuntimeError(
            "Unexpected error"
        )
        
        analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
        concepts = analyzer.analyze_chunk(sample_chunk)
        
        assert concepts == []


class TestAnalyzeChunks:
    """Tests for analyze_chunks batch processing method."""
    
    @pytest.fixture
    def mock_bedrock_client(self):
        """Create a mock BedrockClient."""
        return Mock(spec=BedrockClient)
    
    @pytest.fixture
    def sample_chunks(self):
        """Create sample chunks for batch testing."""
        return [
            Chunk(
                id="chunk-1",
                content="First chunk about photosynthesis.",
                start_position=0,
                end_position=35,
                depth=0,
                parent_id=None,
                children=[]
            ),
            Chunk(
                id="chunk-2",
                content="Second chunk about cellular respiration.",
                start_position=36,
                end_position=77,
                depth=0,
                parent_id=None,
                children=[]
            ),
            Chunk(
                id="chunk-3",
                content="Third chunk about ATP synthesis.",
                start_position=78,
                end_position=110,
                depth=0,
                parent_id=None,
                children=[]
            )
        ]
    
    def test_analyze_chunks_success(self, mock_bedrock_client, sample_chunks):
        """Test successful batch processing of multiple chunks."""
        # Set up mock to return different concepts for each chunk
        mock_bedrock_client.extract_concepts.side_effect = [
            [{"text": "Photosynthesis", "relevance_score": 0.9, 
              "concept_type": "process", "context": "Energy conversion",
              "source_chunk_id": "chunk-1"}],
            [{"text": "Cellular respiration", "relevance_score": 0.85,
              "concept_type": "process", "context": "Energy release",
              "source_chunk_id": "chunk-2"}],
            [{"text": "ATP", "relevance_score": 0.95,
              "concept_type": "term", "context": "Energy currency",
              "source_chunk_id": "chunk-3"}]
        ]
        
        analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
        results = analyzer.analyze_chunks(sample_chunks)
        
        # Verify results structure
        assert len(results) == 3
        assert "chunk-1" in results
        assert "chunk-2" in results
        assert "chunk-3" in results
        
        # Verify each chunk has concepts
        assert len(results["chunk-1"]) == 1
        assert results["chunk-1"][0].text == "Photosynthesis"
        
        assert len(results["chunk-2"]) == 1
        assert results["chunk-2"][0].text == "Cellular respiration"
        
        assert len(results["chunk-3"]) == 1
        assert results["chunk-3"][0].text == "ATP"
    
    def test_analyze_chunks_empty_list(self, mock_bedrock_client):
        """Test batch processing with empty chunk list."""
        analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
        results = analyzer.analyze_chunks([])
        
        assert results == {}
        mock_bedrock_client.extract_concepts.assert_not_called()
    
    def test_analyze_chunks_partial_failure(self, mock_bedrock_client, sample_chunks):
        """Test batch processing when some chunks fail."""
        # First and third succeed, second fails
        mock_bedrock_client.extract_concepts.side_effect = [
            [{"text": "Concept1", "relevance_score": 0.9,
              "concept_type": "term", "context": "Context",
              "source_chunk_id": "chunk-1"}],
            BedrockError("API error"),
            [{"text": "Concept3", "relevance_score": 0.8,
              "concept_type": "term", "context": "Context",
              "source_chunk_id": "chunk-3"}]
        ]
        
        analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
        results = analyzer.analyze_chunks(sample_chunks)
        
        # All chunks should be in results
        assert len(results) == 3
        
        # First and third should have concepts
        assert len(results["chunk-1"]) == 1
        assert len(results["chunk-3"]) == 1
        
        # Second should have empty list (failed)
        assert results["chunk-2"] == []
    
    def test_analyze_chunks_all_fail(self, mock_bedrock_client, sample_chunks):
        """Test batch processing when all chunks fail."""
        mock_bedrock_client.extract_concepts.side_effect = BedrockError("API error")
        
        analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
        results = analyzer.analyze_chunks(sample_chunks)
        
        # All chunks should be in results with empty lists
        assert len(results) == 3
        assert all(concepts == [] for concepts in results.values())


class TestTruncation:
    """Tests for chunk content truncation."""
    
    @pytest.fixture
    def mock_bedrock_client(self):
        """Create a mock BedrockClient."""
        return Mock(spec=BedrockClient)
    
    def test_truncate_large_chunk(self, mock_bedrock_client):
        """Test that large chunks are truncated."""
        # Create a chunk larger than MAX_CHUNK_CHARS
        large_content = "A" * (MAX_CHUNK_CHARS + 1000)
        large_chunk = Chunk(
            id="large-chunk",
            content=large_content,
            start_position=0,
            end_position=len(large_content),
            depth=0,
            parent_id=None,
            children=[]
        )
        
        mock_bedrock_client.extract_concepts.return_value = [
            {"text": "Test", "relevance_score": 0.5,
             "concept_type": "term", "context": "Context",
             "source_chunk_id": "large-chunk"}
        ]
        
        analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
        analyzer.analyze_chunk(large_chunk)
        
        # Verify the content passed to extract_concepts was truncated
        call_args = mock_bedrock_client.extract_concepts.call_args
        passed_text = call_args.kwargs["text"]
        assert len(passed_text) <= MAX_CHUNK_CHARS
    
    def test_no_truncation_for_small_chunk(self, mock_bedrock_client):
        """Test that small chunks are not truncated."""
        small_content = "This is a small chunk of text."
        small_chunk = Chunk(
            id="small-chunk",
            content=small_content,
            start_position=0,
            end_position=len(small_content),
            depth=0,
            parent_id=None,
            children=[]
        )
        
        mock_bedrock_client.extract_concepts.return_value = []
        
        analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
        analyzer.analyze_chunk(small_chunk)
        
        # Verify the full content was passed
        call_args = mock_bedrock_client.extract_concepts.call_args
        passed_text = call_args.kwargs["text"]
        assert passed_text == small_content
    
    def test_truncation_at_sentence_boundary(self, mock_bedrock_client):
        """Test that truncation tries to find sentence boundaries."""
        # Create content with sentences near the truncation point
        sentences = "This is sentence one. " * 100
        # Add content to exceed MAX_CHUNK_CHARS
        large_content = sentences + "A" * (MAX_CHUNK_CHARS - len(sentences) + 1000)
        
        large_chunk = Chunk(
            id="sentence-chunk",
            content=large_content,
            start_position=0,
            end_position=len(large_content),
            depth=0,
            parent_id=None,
            children=[]
        )
        
        mock_bedrock_client.extract_concepts.return_value = []
        
        analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
        analyzer.analyze_chunk(large_chunk)
        
        # Verify truncation occurred
        call_args = mock_bedrock_client.extract_concepts.call_args
        passed_text = call_args.kwargs["text"]
        assert len(passed_text) <= MAX_CHUNK_CHARS


class TestConceptTypeMapping:
    """Tests for concept type string to enum mapping."""
    
    @pytest.fixture
    def mock_bedrock_client(self):
        """Create a mock BedrockClient."""
        return Mock(spec=BedrockClient)
    
    @pytest.fixture
    def sample_chunk(self):
        """Create a sample chunk."""
        return Chunk(
            id="test-chunk",
            content="Test content for concept type mapping.",
            start_position=0,
            end_position=40,
            depth=0,
            parent_id=None,
            children=[]
        )
    
    def test_map_term_type(self, mock_bedrock_client, sample_chunk):
        """Test mapping 'term' concept type."""
        mock_bedrock_client.extract_concepts.return_value = [
            {"text": "Test term", "relevance_score": 0.8,
             "concept_type": "term", "context": "A term",
             "source_chunk_id": "test-chunk"}
        ]
        
        analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
        concepts = analyzer.analyze_chunk(sample_chunk)
        
        assert concepts[0].concept_type == ConceptType.TERM
    
    def test_map_definition_type(self, mock_bedrock_client, sample_chunk):
        """Test mapping 'definition' concept type."""
        mock_bedrock_client.extract_concepts.return_value = [
            {"text": "Test definition", "relevance_score": 0.8,
             "concept_type": "definition", "context": "A definition",
             "source_chunk_id": "test-chunk"}
        ]
        
        analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
        concepts = analyzer.analyze_chunk(sample_chunk)
        
        assert concepts[0].concept_type == ConceptType.DEFINITION
    
    def test_map_relationship_type(self, mock_bedrock_client, sample_chunk):
        """Test mapping 'relationship' concept type."""
        mock_bedrock_client.extract_concepts.return_value = [
            {"text": "Test relationship", "relevance_score": 0.8,
             "concept_type": "relationship", "context": "A relationship",
             "source_chunk_id": "test-chunk"}
        ]
        
        analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
        concepts = analyzer.analyze_chunk(sample_chunk)
        
        assert concepts[0].concept_type == ConceptType.RELATIONSHIP
    
    def test_map_process_type(self, mock_bedrock_client, sample_chunk):
        """Test mapping 'process' concept type."""
        mock_bedrock_client.extract_concepts.return_value = [
            {"text": "Test process", "relevance_score": 0.8,
             "concept_type": "process", "context": "A process",
             "source_chunk_id": "test-chunk"}
        ]
        
        analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
        concepts = analyzer.analyze_chunk(sample_chunk)
        
        assert concepts[0].concept_type == ConceptType.PROCESS
    
    def test_map_unknown_type_defaults_to_term(self, mock_bedrock_client, sample_chunk):
        """Test that unknown concept types default to TERM."""
        mock_bedrock_client.extract_concepts.return_value = [
            {"text": "Unknown type", "relevance_score": 0.8,
             "concept_type": "unknown_type", "context": "Unknown",
             "source_chunk_id": "test-chunk"}
        ]
        
        analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
        concepts = analyzer.analyze_chunk(sample_chunk)
        
        assert concepts[0].concept_type == ConceptType.TERM
    
    def test_map_uppercase_type(self, mock_bedrock_client, sample_chunk):
        """Test that uppercase concept types are handled."""
        mock_bedrock_client.extract_concepts.return_value = [
            {"text": "Uppercase type", "relevance_score": 0.8,
             "concept_type": "PROCESS", "context": "Uppercase",
             "source_chunk_id": "test-chunk"}
        ]
        
        analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
        concepts = analyzer.analyze_chunk(sample_chunk)
        
        assert concepts[0].concept_type == ConceptType.PROCESS


class TestRelevanceScoreValidation:
    """Tests for relevance score validation and clamping."""
    
    @pytest.fixture
    def mock_bedrock_client(self):
        """Create a mock BedrockClient."""
        return Mock(spec=BedrockClient)
    
    @pytest.fixture
    def sample_chunk(self):
        """Create a sample chunk."""
        return Chunk(
            id="test-chunk",
            content="Test content for relevance score validation.",
            start_position=0,
            end_position=45,
            depth=0,
            parent_id=None,
            children=[]
        )
    
    def test_valid_relevance_score(self, mock_bedrock_client, sample_chunk):
        """Test that valid relevance scores are preserved."""
        mock_bedrock_client.extract_concepts.return_value = [
            {"text": "Valid score", "relevance_score": 0.75,
             "concept_type": "term", "context": "Context",
             "source_chunk_id": "test-chunk"}
        ]
        
        analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
        concepts = analyzer.analyze_chunk(sample_chunk)
        
        assert concepts[0].relevance_score == 0.75
    
    def test_relevance_score_zero(self, mock_bedrock_client, sample_chunk):
        """Test that zero relevance score is valid."""
        mock_bedrock_client.extract_concepts.return_value = [
            {"text": "Zero score", "relevance_score": 0.0,
             "concept_type": "term", "context": "Context",
             "source_chunk_id": "test-chunk"}
        ]
        
        analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
        concepts = analyzer.analyze_chunk(sample_chunk)
        
        assert concepts[0].relevance_score == 0.0
    
    def test_relevance_score_one(self, mock_bedrock_client, sample_chunk):
        """Test that relevance score of 1.0 is valid."""
        mock_bedrock_client.extract_concepts.return_value = [
            {"text": "Max score", "relevance_score": 1.0,
             "concept_type": "term", "context": "Context",
             "source_chunk_id": "test-chunk"}
        ]
        
        analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
        concepts = analyzer.analyze_chunk(sample_chunk)
        
        assert concepts[0].relevance_score == 1.0
    
    def test_relevance_score_above_one_clamped(self, mock_bedrock_client, sample_chunk):
        """Test that relevance scores above 1.0 are clamped."""
        mock_bedrock_client.extract_concepts.return_value = [
            {"text": "High score", "relevance_score": 1.5,
             "concept_type": "term", "context": "Context",
             "source_chunk_id": "test-chunk"}
        ]
        
        analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
        concepts = analyzer.analyze_chunk(sample_chunk)
        
        assert concepts[0].relevance_score == 1.0
    
    def test_relevance_score_below_zero_clamped(self, mock_bedrock_client, sample_chunk):
        """Test that relevance scores below 0.0 are clamped."""
        mock_bedrock_client.extract_concepts.return_value = [
            {"text": "Low score", "relevance_score": -0.5,
             "concept_type": "term", "context": "Context",
             "source_chunk_id": "test-chunk"}
        ]
        
        analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
        concepts = analyzer.analyze_chunk(sample_chunk)
        
        assert concepts[0].relevance_score == 0.0
    
    def test_relevance_score_string_converted(self, mock_bedrock_client, sample_chunk):
        """Test that string relevance scores are converted to float."""
        mock_bedrock_client.extract_concepts.return_value = [
            {"text": "String score", "relevance_score": "0.85",
             "concept_type": "term", "context": "Context",
             "source_chunk_id": "test-chunk"}
        ]
        
        analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
        concepts = analyzer.analyze_chunk(sample_chunk)
        
        assert concepts[0].relevance_score == 0.85
    
    def test_relevance_score_invalid_defaults(self, mock_bedrock_client, sample_chunk):
        """Test that invalid relevance scores default to 0.5."""
        mock_bedrock_client.extract_concepts.return_value = [
            {"text": "Invalid score", "relevance_score": "not_a_number",
             "concept_type": "term", "context": "Context",
             "source_chunk_id": "test-chunk"}
        ]
        
        analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
        concepts = analyzer.analyze_chunk(sample_chunk)
        
        assert concepts[0].relevance_score == 0.5
    
    def test_relevance_score_none_defaults(self, mock_bedrock_client, sample_chunk):
        """Test that None relevance scores default to 0.5."""
        mock_bedrock_client.extract_concepts.return_value = [
            {"text": "None score", "relevance_score": None,
             "concept_type": "term", "context": "Context",
             "source_chunk_id": "test-chunk"}
        ]
        
        analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
        concepts = analyzer.analyze_chunk(sample_chunk)
        
        assert concepts[0].relevance_score == 0.5


class TestConceptConversion:
    """Tests for converting raw concepts to Concept objects."""
    
    @pytest.fixture
    def mock_bedrock_client(self):
        """Create a mock BedrockClient."""
        return Mock(spec=BedrockClient)
    
    @pytest.fixture
    def sample_chunk(self):
        """Create a sample chunk."""
        return Chunk(
            id="test-chunk",
            content="Test content for concept conversion.",
            start_position=0,
            end_position=38,
            depth=0,
            parent_id=None,
            children=[]
        )
    
    def test_all_fields_converted(self, mock_bedrock_client, sample_chunk):
        """Test that all concept fields are properly converted."""
        mock_bedrock_client.extract_concepts.return_value = [
            {
                "text": "Complete concept",
                "relevance_score": 0.9,
                "concept_type": "definition",
                "context": "Full context explanation",
                "source_chunk_id": "test-chunk"
            }
        ]
        
        analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
        concepts = analyzer.analyze_chunk(sample_chunk)
        
        assert len(concepts) == 1
        concept = concepts[0]
        
        assert concept.text == "Complete concept"
        assert concept.relevance_score == 0.9
        assert concept.concept_type == ConceptType.DEFINITION
        assert concept.context == "Full context explanation"
        assert concept.source_chunk_id == "test-chunk"
    
    def test_missing_context_uses_empty_string(self, mock_bedrock_client, sample_chunk):
        """Test that missing context defaults to empty string."""
        mock_bedrock_client.extract_concepts.return_value = [
            {
                "text": "No context",
                "relevance_score": 0.8,
                "concept_type": "term",
                "source_chunk_id": "test-chunk"
                # context is missing
            }
        ]
        
        analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
        concepts = analyzer.analyze_chunk(sample_chunk)
        
        assert concepts[0].context == ""
    
    def test_multiple_concepts_converted(self, mock_bedrock_client, sample_chunk):
        """Test that multiple concepts are all converted."""
        mock_bedrock_client.extract_concepts.return_value = [
            {"text": "Concept 1", "relevance_score": 0.9,
             "concept_type": "term", "context": "Context 1",
             "source_chunk_id": "test-chunk"},
            {"text": "Concept 2", "relevance_score": 0.8,
             "concept_type": "definition", "context": "Context 2",
             "source_chunk_id": "test-chunk"},
            {"text": "Concept 3", "relevance_score": 0.7,
             "concept_type": "process", "context": "Context 3",
             "source_chunk_id": "test-chunk"}
        ]
        
        analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
        concepts = analyzer.analyze_chunk(sample_chunk)
        
        assert len(concepts) == 3
        assert concepts[0].text == "Concept 1"
        assert concepts[1].text == "Concept 2"
        assert concepts[2].text == "Concept 3"
    
    def test_invalid_concept_skipped(self, mock_bedrock_client, sample_chunk):
        """Test that invalid concepts are skipped during conversion."""
        mock_bedrock_client.extract_concepts.return_value = [
            {"text": "Valid concept", "relevance_score": 0.9,
             "concept_type": "term", "context": "Context",
             "source_chunk_id": "test-chunk"},
            "not a dict",  # Invalid - not a dict
            {"text": "Another valid", "relevance_score": 0.8,
             "concept_type": "term", "context": "Context",
             "source_chunk_id": "test-chunk"}
        ]
        
        analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
        concepts = analyzer.analyze_chunk(sample_chunk)
        
        # Should have 2 valid concepts (invalid one skipped)
        assert len(concepts) == 2
        assert concepts[0].text == "Valid concept"
        assert concepts[1].text == "Another valid"


class TestAggregateConceptsMethod:
    """Tests for aggregate_concepts method."""
    
    @pytest.fixture
    def mock_bedrock_client(self):
        """Create a mock BedrockClient."""
        return Mock(spec=BedrockClient)
    
    @pytest.fixture
    def sample_concepts_list1(self):
        """Create first sample concept list."""
        return [
            Concept(
                text="Photosynthesis",
                relevance_score=0.9,
                concept_type=ConceptType.PROCESS,
                context="Energy conversion in plants",
                source_chunk_id="chunk-1"
            ),
            Concept(
                text="Chloroplast",
                relevance_score=0.8,
                concept_type=ConceptType.TERM,
                context="Organelle for photosynthesis",
                source_chunk_id="chunk-1"
            )
        ]
    
    @pytest.fixture
    def sample_concepts_list2(self):
        """Create second sample concept list."""
        return [
            Concept(
                text="ATP",
                relevance_score=0.85,
                concept_type=ConceptType.TERM,
                context="Energy currency",
                source_chunk_id="chunk-2"
            ),
            Concept(
                text="Glucose",
                relevance_score=0.75,
                concept_type=ConceptType.TERM,
                context="Sugar product",
                source_chunk_id="chunk-2"
            )
        ]
    
    def test_aggregate_multiple_lists(
        self, mock_bedrock_client, sample_concepts_list1, sample_concepts_list2
    ):
        """Test aggregating multiple concept lists."""
        analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
        
        result = analyzer.aggregate_concepts([sample_concepts_list1, sample_concepts_list2])
        
        # Should have all 4 unique concepts
        assert len(result) == 4
        
        # Should be sorted by relevance score (highest first)
        assert result[0].relevance_score >= result[1].relevance_score
        assert result[1].relevance_score >= result[2].relevance_score
        assert result[2].relevance_score >= result[3].relevance_score
    
    def test_aggregate_with_duplicates(self, mock_bedrock_client):
        """Test that duplicates are removed during aggregation."""
        analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
        
        list1 = [
            Concept(
                text="Photosynthesis",
                relevance_score=0.7,
                concept_type=ConceptType.PROCESS,
                context="Context 1",
                source_chunk_id="chunk-1"
            )
        ]
        list2 = [
            Concept(
                text="photosynthesis",  # Same concept, different case
                relevance_score=0.9,
                concept_type=ConceptType.PROCESS,
                context="Context 2",
                source_chunk_id="chunk-2"
            )
        ]
        
        result = analyzer.aggregate_concepts([list1, list2])
        
        # Should have only 1 concept (duplicates merged)
        assert len(result) == 1
        # Should keep the one with higher relevance score
        assert result[0].relevance_score == 0.9
    
    def test_aggregate_empty_lists(self, mock_bedrock_client):
        """Test aggregating empty lists."""
        analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
        
        result = analyzer.aggregate_concepts([[], []])
        
        assert result == []
    
    def test_aggregate_single_list(self, mock_bedrock_client, sample_concepts_list1):
        """Test aggregating a single list."""
        analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
        
        result = analyzer.aggregate_concepts([sample_concepts_list1])
        
        assert len(result) == 2
        # Should be sorted by relevance score
        assert result[0].relevance_score >= result[1].relevance_score
    
    def test_aggregate_with_none_in_list(self, mock_bedrock_client, sample_concepts_list1):
        """Test aggregating when some lists are empty."""
        analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
        
        result = analyzer.aggregate_concepts([sample_concepts_list1, [], []])
        
        assert len(result) == 2
    
    def test_aggregate_preserves_concept_from_each_list(self, mock_bedrock_client):
        """Test that at least one concept from each non-empty list is preserved."""
        analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
        
        list1 = [
            Concept(
                text="Concept A",
                relevance_score=0.8,
                concept_type=ConceptType.TERM,
                context="Context A",
                source_chunk_id="chunk-1"
            )
        ]
        list2 = [
            Concept(
                text="Concept B",
                relevance_score=0.7,
                concept_type=ConceptType.TERM,
                context="Context B",
                source_chunk_id="chunk-2"
            )
        ]
        list3 = [
            Concept(
                text="Concept C",
                relevance_score=0.9,
                concept_type=ConceptType.TERM,
                context="Context C",
                source_chunk_id="chunk-3"
            )
        ]
        
        result = analyzer.aggregate_concepts([list1, list2, list3])
        
        # All 3 unique concepts should be present
        assert len(result) == 3
        result_texts = {c.text for c in result}
        assert "Concept A" in result_texts
        assert "Concept B" in result_texts
        assert "Concept C" in result_texts


class TestDeduplicateConceptsMethod:
    """Tests for deduplicate_concepts method."""
    
    @pytest.fixture
    def mock_bedrock_client(self):
        """Create a mock BedrockClient."""
        return Mock(spec=BedrockClient)
    
    def test_deduplicate_exact_match(self, mock_bedrock_client):
        """Test deduplication with exact text match."""
        analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
        
        concepts = [
            Concept(
                text="ATP",
                relevance_score=0.7,
                concept_type=ConceptType.TERM,
                context="Context 1",
                source_chunk_id="chunk-1"
            ),
            Concept(
                text="ATP",
                relevance_score=0.9,
                concept_type=ConceptType.TERM,
                context="Context 2",
                source_chunk_id="chunk-2"
            )
        ]
        
        result = analyzer.deduplicate_concepts(concepts)
        
        assert len(result) == 1
        assert result[0].relevance_score == 0.9
        assert result[0].source_chunk_id == "chunk-2"
    
    def test_deduplicate_case_insensitive(self, mock_bedrock_client):
        """Test that deduplication is case-insensitive."""
        analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
        
        concepts = [
            Concept(
                text="Photosynthesis",
                relevance_score=0.8,
                concept_type=ConceptType.PROCESS,
                context="Context 1",
                source_chunk_id="chunk-1"
            ),
            Concept(
                text="PHOTOSYNTHESIS",
                relevance_score=0.6,
                concept_type=ConceptType.PROCESS,
                context="Context 2",
                source_chunk_id="chunk-2"
            ),
            Concept(
                text="photosynthesis",
                relevance_score=0.9,
                concept_type=ConceptType.PROCESS,
                context="Context 3",
                source_chunk_id="chunk-3"
            )
        ]
        
        result = analyzer.deduplicate_concepts(concepts)
        
        assert len(result) == 1
        # Should keep the one with highest score (0.9)
        assert result[0].relevance_score == 0.9
    
    def test_deduplicate_keeps_highest_score(self, mock_bedrock_client):
        """Test that deduplication keeps concept with highest relevance score."""
        analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
        
        concepts = [
            Concept(
                text="Glucose",
                relevance_score=0.5,
                concept_type=ConceptType.TERM,
                context="Low score",
                source_chunk_id="chunk-1"
            ),
            Concept(
                text="glucose",
                relevance_score=0.95,
                concept_type=ConceptType.TERM,
                context="High score",
                source_chunk_id="chunk-2"
            ),
            Concept(
                text="GLUCOSE",
                relevance_score=0.7,
                concept_type=ConceptType.TERM,
                context="Medium score",
                source_chunk_id="chunk-3"
            )
        ]
        
        result = analyzer.deduplicate_concepts(concepts)
        
        assert len(result) == 1
        assert result[0].relevance_score == 0.95
        assert result[0].source_chunk_id == "chunk-2"
    
    def test_deduplicate_preserves_source_chunk_id(self, mock_bedrock_client):
        """Test that source_chunk_id from kept concept is preserved."""
        analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
        
        concepts = [
            Concept(
                text="Mitochondria",
                relevance_score=0.6,
                concept_type=ConceptType.TERM,
                context="Context 1",
                source_chunk_id="chunk-A"
            ),
            Concept(
                text="mitochondria",
                relevance_score=0.85,
                concept_type=ConceptType.TERM,
                context="Context 2",
                source_chunk_id="chunk-B"
            )
        ]
        
        result = analyzer.deduplicate_concepts(concepts)
        
        assert len(result) == 1
        assert result[0].source_chunk_id == "chunk-B"
    
    def test_deduplicate_no_duplicates(self, mock_bedrock_client):
        """Test deduplication when there are no duplicates."""
        analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
        
        concepts = [
            Concept(
                text="ATP",
                relevance_score=0.9,
                concept_type=ConceptType.TERM,
                context="Context 1",
                source_chunk_id="chunk-1"
            ),
            Concept(
                text="Glucose",
                relevance_score=0.8,
                concept_type=ConceptType.TERM,
                context="Context 2",
                source_chunk_id="chunk-2"
            ),
            Concept(
                text="Chloroplast",
                relevance_score=0.7,
                concept_type=ConceptType.TERM,
                context="Context 3",
                source_chunk_id="chunk-3"
            )
        ]
        
        result = analyzer.deduplicate_concepts(concepts)
        
        assert len(result) == 3
    
    def test_deduplicate_empty_list(self, mock_bedrock_client):
        """Test deduplication of empty list."""
        analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
        
        result = analyzer.deduplicate_concepts([])
        
        assert result == []
    
    def test_deduplicate_single_concept(self, mock_bedrock_client):
        """Test deduplication of single concept."""
        analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
        
        concepts = [
            Concept(
                text="Single",
                relevance_score=0.8,
                concept_type=ConceptType.TERM,
                context="Only one",
                source_chunk_id="chunk-1"
            )
        ]
        
        result = analyzer.deduplicate_concepts(concepts)
        
        assert len(result) == 1
        assert result[0].text == "Single"
    
    def test_deduplicate_with_whitespace(self, mock_bedrock_client):
        """Test that whitespace is handled in deduplication."""
        analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
        
        concepts = [
            Concept(
                text="  ATP  ",
                relevance_score=0.7,
                concept_type=ConceptType.TERM,
                context="With spaces",
                source_chunk_id="chunk-1"
            ),
            Concept(
                text="ATP",
                relevance_score=0.9,
                concept_type=ConceptType.TERM,
                context="No spaces",
                source_chunk_id="chunk-2"
            )
        ]
        
        result = analyzer.deduplicate_concepts(concepts)
        
        # Should be treated as duplicates (after stripping whitespace)
        assert len(result) == 1
        assert result[0].relevance_score == 0.9
    
    def test_deduplicate_skips_empty_text(self, mock_bedrock_client):
        """Test that concepts with empty text are skipped."""
        analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
        
        concepts = [
            Concept(
                text="",
                relevance_score=0.9,
                concept_type=ConceptType.TERM,
                context="Empty text",
                source_chunk_id="chunk-1"
            ),
            Concept(
                text="   ",
                relevance_score=0.8,
                concept_type=ConceptType.TERM,
                context="Whitespace only",
                source_chunk_id="chunk-2"
            ),
            Concept(
                text="Valid",
                relevance_score=0.7,
                concept_type=ConceptType.TERM,
                context="Valid concept",
                source_chunk_id="chunk-3"
            )
        ]
        
        result = analyzer.deduplicate_concepts(concepts)
        
        # Only the valid concept should remain
        assert len(result) == 1
        assert result[0].text == "Valid"


class TestRankConceptsMethod:
    """Tests for rank_concepts method."""
    
    @pytest.fixture
    def mock_bedrock_client(self):
        """Create a mock BedrockClient."""
        return Mock(spec=BedrockClient)
    
    def test_rank_by_relevance_score(self, mock_bedrock_client):
        """Test that concepts are ranked by relevance score (highest first)."""
        analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
        
        concepts = [
            Concept(
                text="Low",
                relevance_score=0.3,
                concept_type=ConceptType.TERM,
                context="Low score",
                source_chunk_id="chunk-1"
            ),
            Concept(
                text="High",
                relevance_score=0.95,
                concept_type=ConceptType.TERM,
                context="High score",
                source_chunk_id="chunk-2"
            ),
            Concept(
                text="Medium",
                relevance_score=0.6,
                concept_type=ConceptType.TERM,
                context="Medium score",
                source_chunk_id="chunk-3"
            )
        ]
        
        result = analyzer.rank_concepts(concepts)
        
        assert len(result) == 3
        assert result[0].text == "High"
        assert result[0].relevance_score == 0.95
        assert result[1].text == "Medium"
        assert result[1].relevance_score == 0.6
        assert result[2].text == "Low"
        assert result[2].relevance_score == 0.3
    
    def test_rank_empty_list(self, mock_bedrock_client):
        """Test ranking empty list."""
        analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
        
        result = analyzer.rank_concepts([])
        
        assert result == []
    
    def test_rank_single_concept(self, mock_bedrock_client):
        """Test ranking single concept."""
        analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
        
        concepts = [
            Concept(
                text="Single",
                relevance_score=0.8,
                concept_type=ConceptType.TERM,
                context="Only one",
                source_chunk_id="chunk-1"
            )
        ]
        
        result = analyzer.rank_concepts(concepts)
        
        assert len(result) == 1
        assert result[0].text == "Single"
    
    def test_rank_does_not_modify_original(self, mock_bedrock_client):
        """Test that ranking does not modify the original list."""
        analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
        
        concepts = [
            Concept(
                text="A",
                relevance_score=0.3,
                concept_type=ConceptType.TERM,
                context="Context A",
                source_chunk_id="chunk-1"
            ),
            Concept(
                text="B",
                relevance_score=0.9,
                concept_type=ConceptType.TERM,
                context="Context B",
                source_chunk_id="chunk-2"
            )
        ]
        
        original_order = [c.text for c in concepts]
        result = analyzer.rank_concepts(concepts)
        
        # Original list should be unchanged
        assert [c.text for c in concepts] == original_order
        # Result should be different order
        assert result[0].text == "B"
        assert result[1].text == "A"
    
    def test_rank_equal_scores_stable(self, mock_bedrock_client):
        """Test that ranking is stable for equal scores."""
        analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
        
        concepts = [
            Concept(
                text="First",
                relevance_score=0.8,
                concept_type=ConceptType.TERM,
                context="Context 1",
                source_chunk_id="chunk-1"
            ),
            Concept(
                text="Second",
                relevance_score=0.8,
                concept_type=ConceptType.TERM,
                context="Context 2",
                source_chunk_id="chunk-2"
            ),
            Concept(
                text="Third",
                relevance_score=0.8,
                concept_type=ConceptType.TERM,
                context="Context 3",
                source_chunk_id="chunk-3"
            )
        ]
        
        result = analyzer.rank_concepts(concepts)
        
        # All have same score, so order should be preserved (stable sort)
        assert len(result) == 3
        assert result[0].text == "First"
        assert result[1].text == "Second"
        assert result[2].text == "Third"
    
    def test_rank_boundary_scores(self, mock_bedrock_client):
        """Test ranking with boundary scores (0.0 and 1.0)."""
        analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
        
        concepts = [
            Concept(
                text="Zero",
                relevance_score=0.0,
                concept_type=ConceptType.TERM,
                context="Minimum score",
                source_chunk_id="chunk-1"
            ),
            Concept(
                text="One",
                relevance_score=1.0,
                concept_type=ConceptType.TERM,
                context="Maximum score",
                source_chunk_id="chunk-2"
            ),
            Concept(
                text="Half",
                relevance_score=0.5,
                concept_type=ConceptType.TERM,
                context="Middle score",
                source_chunk_id="chunk-3"
            )
        ]
        
        result = analyzer.rank_concepts(concepts)
        
        assert result[0].text == "One"
        assert result[0].relevance_score == 1.0
        assert result[1].text == "Half"
        assert result[1].relevance_score == 0.5
        assert result[2].text == "Zero"
        assert result[2].relevance_score == 0.0
    
    def test_rank_many_concepts(self, mock_bedrock_client):
        """Test ranking many concepts."""
        analyzer = ContentAnalyzer(bedrock_client=mock_bedrock_client)
        
        # Create 20 concepts with varying scores
        concepts = [
            Concept(
                text=f"Concept-{i}",
                relevance_score=i / 20.0,
                concept_type=ConceptType.TERM,
                context=f"Context {i}",
                source_chunk_id=f"chunk-{i}"
            )
            for i in range(20)
        ]
        
        result = analyzer.rank_concepts(concepts)
        
        assert len(result) == 20
        # Verify descending order
        for i in range(len(result) - 1):
            assert result[i].relevance_score >= result[i + 1].relevance_score
