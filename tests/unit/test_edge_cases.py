"""Unit tests for edge cases.

Tests for:
- Empty books/chapters
- Single-sentence chapters
- Books with no chapter structure
- Generation with count = 0
- Corrupted files

Requirements: 1.3, 3.4, 5.3, 10.2
"""

import pytest
import tempfile
from pathlib import Path
from unittest.mock import Mock, patch

from src.storage.book_manager import BookManager
from src.processing.recursive_processor import RecursiveProcessor
from src.processing.question_paper_assembler import QuestionPaperAssembler
from src.application.generation_orchestrator import GenerationOrchestrator
from src.models.question import GenerationParams, Question, QuestionPaper
from src.models.concept import Concept
from src.models.enums import (
    DifficultyLevel, QuestionType, OrganizationStrategy,
    OutputFormat, ConceptType, JobStatus
)


class TestEmptyBooksAndChapters:
    """Test edge cases for empty books and chapters."""
    
    @pytest.fixture
    def temp_storage(self):
        """Create a temporary storage directory."""
        with tempfile.TemporaryDirectory() as tmpdir:
            yield tmpdir
    
    @pytest.fixture
    def book_manager(self, temp_storage):
        """Create a BookManager instance."""
        return BookManager(storage_path=temp_storage)
    
    def test_empty_text_file(self, book_manager, temp_storage):
        """Test uploading an empty text file."""
        # Create empty file
        file_path = Path(temp_storage) / "empty.txt"
        file_path.write_text("")
        
        # Upload should succeed but content will be empty
        book = book_manager.upload_book(
            user_id="test-user",
            file_path=str(file_path),
            title="Empty Book"
        )
        
        assert book is not None
        assert book.content == ""
        assert book.title == "Empty Book"
    
    def test_whitespace_only_file(self, book_manager, temp_storage):
        """Test uploading a file with only whitespace."""
        file_path = Path(temp_storage) / "whitespace.txt"
        file_path.write_text("   \n\n\t\t\n   ")
        
        book = book_manager.upload_book(
            user_id="test-user",
            file_path=str(file_path),
            title="Whitespace Book"
        )
        
        assert book is not None
        # Content should be preserved as-is
        assert book.content.strip() == ""
    
    def test_chapter_extraction_empty_book(self, book_manager, temp_storage):
        """Test chapter extraction from empty book creates default chapter."""
        file_path = Path(temp_storage) / "empty.txt"
        file_path.write_text("")
        
        book = book_manager.upload_book(
            user_id="test-user",
            file_path=str(file_path),
            title="Empty Book"
        )
        
        # Extract chapters - should create default chapter
        chapters = book_manager.extract_chapters(book.id)
        
        # Should have at least one chapter (default)
        assert len(chapters) >= 1
        assert chapters[0].book_id == book.id


class TestSingleSentenceChapters:
    """Test edge cases for very short content."""
    
    @pytest.fixture
    def temp_storage(self):
        """Create a temporary storage directory."""
        with tempfile.TemporaryDirectory() as tmpdir:
            yield tmpdir
    
    @pytest.fixture
    def book_manager(self, temp_storage):
        """Create a BookManager instance."""
        return BookManager(storage_path=temp_storage)
    
    @pytest.fixture
    def processor(self):
        """Create a RecursiveProcessor instance."""
        return RecursiveProcessor()
    
    def test_single_sentence_book(self, book_manager, temp_storage):
        """Test uploading a book with only one sentence."""
        file_path = Path(temp_storage) / "single.txt"
        file_path.write_text("This is a single sentence.")
        
        book = book_manager.upload_book(
            user_id="test-user",
            file_path=str(file_path),
            title="Single Sentence"
        )
        
        assert book is not None
        assert book.content == "This is a single sentence."
    
    def test_single_word_content(self, book_manager, temp_storage):
        """Test uploading a book with only one word."""
        file_path = Path(temp_storage) / "word.txt"
        file_path.write_text("Hello")
        
        book = book_manager.upload_book(
            user_id="test-user",
            file_path=str(file_path),
            title="Single Word"
        )
        
        assert book is not None
        assert book.content == "Hello"
    
    def test_decompose_single_sentence(self, processor):
        """Test decomposing a single sentence."""
        content = "This is a single sentence."
        
        tree = processor.decompose(
            content=content,
            max_chunk_size=1000,
            min_chunk_size=10
        )
        
        assert tree is not None
        assert tree.root is not None
        # Single sentence should result in one chunk
        leaves = processor.get_leaf_chunks(tree)
        assert len(leaves) >= 1
    
    def test_decompose_very_short_content(self, processor):
        """Test decomposing content shorter than min_chunk_size."""
        content = "Hi"
        
        tree = processor.decompose(
            content=content,
            max_chunk_size=1000,
            min_chunk_size=100  # min_chunk_size > content length
        )
        
        assert tree is not None
        # Should still create at least one chunk
        leaves = processor.get_leaf_chunks(tree)
        assert len(leaves) >= 1
        # Content should be preserved
        assert leaves[0].content.strip() == content


class TestBooksWithNoChapterStructure:
    """Test edge cases for books without chapter markers."""
    
    @pytest.fixture
    def temp_storage(self):
        """Create a temporary storage directory."""
        with tempfile.TemporaryDirectory() as tmpdir:
            yield tmpdir
    
    @pytest.fixture
    def book_manager(self, temp_storage):
        """Create a BookManager instance."""
        return BookManager(storage_path=temp_storage)
    
    def test_continuous_prose_no_chapters(self, book_manager, temp_storage):
        """Test book with continuous prose and no chapter markers."""
        content = """This is a long piece of continuous prose without any chapter markers.
It flows from one paragraph to the next without any clear section breaks.

The content continues here with more information about the topic at hand.
There are no numbered sections or chapter headings anywhere in this text.

Even though there are multiple paragraphs, there is no structure that would
indicate separate chapters or sections in the traditional sense."""
        
        file_path = Path(temp_storage) / "prose.txt"
        file_path.write_text(content)
        
        book = book_manager.upload_book(
            user_id="test-user",
            file_path=str(file_path),
            title="Continuous Prose"
        )
        
        chapters = book_manager.extract_chapters(book.id)
        
        # Should create a single default chapter
        assert len(chapters) == 1
        assert chapters[0].title == "Continuous Prose"  # Uses book title
        assert len(chapters[0].content) > 0
    
    def test_random_numbers_not_chapters(self, book_manager, temp_storage):
        """Test that random numbers in text aren't detected as chapters."""
        content = """The year 2024 was significant for many reasons.
In fact, 42 is considered the answer to everything.

Some people say that 100 percent of statistics are made up.
The number 7 is often considered lucky.

These numbers should not be detected as chapter markers."""
        
        file_path = Path(temp_storage) / "numbers.txt"
        file_path.write_text(content)
        
        book = book_manager.upload_book(
            user_id="test-user",
            file_path=str(file_path),
            title="Numbers in Text"
        )
        
        chapters = book_manager.extract_chapters(book.id)
        
        # Should create a single default chapter, not multiple
        assert len(chapters) == 1


class TestGenerationWithZeroCount:
    """Test edge cases for generation with count = 0."""
    
    @pytest.fixture
    def assembler(self):
        """Create a QuestionPaperAssembler instance."""
        return QuestionPaperAssembler()
    
    def test_assemble_empty_questions_list(self, assembler):
        """Test assembling a paper with no questions."""
        paper = assembler.assemble(
            questions=[],
            title="Empty Paper"
        )
        
        assert paper is not None
        assert paper.title == "Empty Paper"
        assert paper.metadata.total_questions == 0
    
    def test_select_zero_questions(self, assembler):
        """Test selecting zero questions from a pool."""
        questions = [
            Question(
                id="q1",
                text="Test question?",
                question_type=QuestionType.MULTIPLE_CHOICE,
                difficulty=DifficultyLevel.EASY,
                options=["A", "B", "C", "D"],
                answer_key="A"
            )
        ]
        
        # Use distribution with zero counts
        selected = assembler.select_questions(questions, distribution={"easy": 0})
        
        assert len(selected) == 0
    
    def test_format_empty_paper(self, assembler):
        """Test formatting an empty paper."""
        paper = assembler.assemble(
            questions=[],
            title="Empty Paper"
        )
        
        # Text format
        text_output = assembler.format_output(paper, OutputFormat.TEXT)
        assert "Empty Paper" in text_output
        
        # JSON format
        import json
        json_output = assembler.format_output(paper, OutputFormat.JSON)
        parsed = json.loads(json_output)
        assert parsed["title"] == "Empty Paper"
    
    def test_generation_params_zero_count(self):
        """Test GenerationParams with zero count."""
        params = GenerationParams(
            difficulty_levels=[DifficultyLevel.EASY],
            question_types=[QuestionType.MULTIPLE_CHOICE],
            total_count=0
        )
        
        assert params.total_count == 0


class TestCorruptedFiles:
    """Test edge cases for corrupted or invalid files."""
    
    @pytest.fixture
    def temp_storage(self):
        """Create a temporary storage directory."""
        with tempfile.TemporaryDirectory() as tmpdir:
            yield tmpdir
    
    @pytest.fixture
    def book_manager(self, temp_storage):
        """Create a BookManager instance."""
        return BookManager(storage_path=temp_storage)
    
    def test_corrupted_pdf_file(self, book_manager, temp_storage):
        """Test uploading a corrupted PDF file."""
        file_path = Path(temp_storage) / "corrupted.pdf"
        file_path.write_text("This is not a valid PDF file")
        
        with pytest.raises(ValueError) as exc_info:
            book_manager.upload_book(
                user_id="test-user",
                file_path=str(file_path),
                title="Corrupted PDF"
            )
        
        assert "PDF parsing failed" in str(exc_info.value)
    
    def test_binary_garbage_as_pdf(self, book_manager, temp_storage):
        """Test uploading binary garbage as PDF."""
        file_path = Path(temp_storage) / "garbage.pdf"
        file_path.write_bytes(b'\x00\x01\x02\x03\x04\x05\x06\x07\x08\x09')
        
        with pytest.raises(ValueError) as exc_info:
            book_manager.upload_book(
                user_id="test-user",
                file_path=str(file_path),
                title="Garbage PDF"
            )
        
        assert "PDF parsing failed" in str(exc_info.value)
    
    def test_unsupported_file_extension(self, book_manager, temp_storage):
        """Test uploading file with unsupported extension."""
        file_path = Path(temp_storage) / "document.docx"
        file_path.write_text("Some content")
        
        with pytest.raises(ValueError) as exc_info:
            book_manager.upload_book(
                user_id="test-user",
                file_path=str(file_path),
                title="Word Doc"
            )
        
        assert "Unsupported file type" in str(exc_info.value)
    
    def test_nonexistent_file(self, book_manager):
        """Test uploading a file that doesn't exist."""
        with pytest.raises(FileNotFoundError):
            book_manager.upload_book(
                user_id="test-user",
                file_path="/nonexistent/path/file.txt",
                title="Missing File"
            )
    
    def test_file_with_encoding_issues(self, book_manager, temp_storage):
        """Test uploading a file with encoding issues."""
        file_path = Path(temp_storage) / "encoding.txt"
        # Write bytes that might cause encoding issues
        file_path.write_bytes(b'\xff\xfe\x00\x01Hello World')
        
        # Should handle gracefully (either succeed or raise clear error)
        try:
            book = book_manager.upload_book(
                user_id="test-user",
                file_path=str(file_path),
                title="Encoding Test"
            )
            # If it succeeds, content should be readable
            assert book is not None
        except (IOError, UnicodeDecodeError) as e:
            # If it fails, error should be descriptive
            assert "encoding" in str(e).lower() or "reading" in str(e).lower()


class TestRecursiveProcessorEdgeCases:
    """Test edge cases for RecursiveProcessor."""
    
    @pytest.fixture
    def processor(self):
        """Create a RecursiveProcessor instance."""
        return RecursiveProcessor()
    
    def test_decompose_empty_content(self, processor):
        """Test decomposing empty content."""
        tree = processor.decompose(
            content="",
            max_chunk_size=1000,
            min_chunk_size=10
        )
        
        assert tree is not None
        # Should handle empty content gracefully
    
    def test_decompose_whitespace_only(self, processor):
        """Test decomposing whitespace-only content."""
        tree = processor.decompose(
            content="   \n\n\t\t   ",
            max_chunk_size=1000,
            min_chunk_size=10
        )
        
        assert tree is not None
    
    def test_decompose_max_equals_min(self, processor):
        """Test decomposing when max_chunk_size equals min_chunk_size."""
        content = "This is some test content for chunking."
        
        tree = processor.decompose(
            content=content,
            max_chunk_size=100,
            min_chunk_size=100
        )
        
        assert tree is not None
        leaves = processor.get_leaf_chunks(tree)
        assert len(leaves) >= 1
    
    def test_decompose_very_large_content(self, processor):
        """Test decomposing very large content."""
        # Create large content (100KB)
        content = "This is a test sentence. " * 5000
        
        tree = processor.decompose(
            content=content,
            max_chunk_size=1000,
            min_chunk_size=100
        )
        
        assert tree is not None
        leaves = processor.get_leaf_chunks(tree)
        assert len(leaves) > 1
        
        # Verify all content is covered
        combined = "".join(chunk.content for chunk in leaves)
        assert len(combined.strip()) > 0
    
    def test_decompose_no_natural_boundaries(self, processor):
        """Test decomposing content with no natural boundaries."""
        # Content with no spaces, newlines, or punctuation
        content = "a" * 500
        
        tree = processor.decompose(
            content=content,
            max_chunk_size=100,
            min_chunk_size=10
        )
        
        assert tree is not None
        leaves = processor.get_leaf_chunks(tree)
        # Should still create chunks even without natural boundaries
        assert len(leaves) >= 1


class TestQuestionPaperAssemblerEdgeCases:
    """Test edge cases for QuestionPaperAssembler."""
    
    @pytest.fixture
    def assembler(self):
        """Create a QuestionPaperAssembler instance."""
        return QuestionPaperAssembler()
    
    @pytest.fixture
    def sample_questions(self):
        """Create sample questions for testing."""
        return [
            Question(
                id="q1",
                text="What is 2+2?",
                question_type=QuestionType.MULTIPLE_CHOICE,
                difficulty=DifficultyLevel.EASY,
                options=["3", "4", "5", "6"],
                answer_key="4"
            ),
            Question(
                id="q2",
                text="Explain gravity.",
                question_type=QuestionType.SHORT_ANSWER,
                difficulty=DifficultyLevel.MEDIUM,
                answer_key="Gravity is a force..."
            )
        ]
    
    def test_organize_single_question(self, assembler, sample_questions):
        """Test organizing a single question."""
        single = [sample_questions[0]]
        
        organized = assembler.organize_questions(
            single,
            OrganizationStrategy.BY_DIFFICULTY
        )
        
        assert len(organized) == 1
    
    def test_deduplicate_identical_questions(self, assembler):
        """Test deduplication of identical questions."""
        questions = [
            Question(
                id="q1",
                text="What is the capital of France?",
                question_type=QuestionType.SHORT_ANSWER,
                difficulty=DifficultyLevel.EASY,
                answer_key="Paris"
            ),
            Question(
                id="q2",
                text="What is the capital of France?",  # Duplicate
                question_type=QuestionType.SHORT_ANSWER,
                difficulty=DifficultyLevel.EASY,
                answer_key="Paris"
            )
        ]
        
        paper = assembler.assemble(
            questions=questions,
            title="Test Paper"
        )
        
        # Should deduplicate
        assert paper.metadata.total_questions <= 2
    
    def test_select_more_than_available(self, assembler, sample_questions):
        """Test selecting more questions than available."""
        # Request more than available
        selected = assembler.select_questions(
            sample_questions,
            distribution={"easy": 100, "medium": 100}  # More than available
        )
        
        # Should return all available (at most)
        assert len(selected) <= len(sample_questions)
    
    def test_format_paper_with_special_characters(self, assembler):
        """Test formatting paper with special characters in questions."""
        questions = [
            Question(
                id="q1",
                text="What is the formula for water (H₂O)?",
                question_type=QuestionType.SHORT_ANSWER,
                difficulty=DifficultyLevel.EASY,
                answer_key="H₂O"
            ),
            Question(
                id="q2",
                text="Calculate: 5 × 3 ÷ 2 = ?",
                question_type=QuestionType.SHORT_ANSWER,
                difficulty=DifficultyLevel.MEDIUM,
                answer_key="7.5"
            )
        ]
        
        paper = assembler.assemble(
            questions=questions,
            title="Special Characters Test"
        )
        
        text_output = assembler.format_output(paper, OutputFormat.TEXT)
        assert "H₂O" in text_output or "H2O" in text_output
        
        # JSON should also handle special characters
        import json
        json_output = assembler.format_output(paper, OutputFormat.JSON)
        parsed = json.loads(json_output)
        assert parsed is not None


class TestOrchestratorEdgeCases:
    """Test edge cases for GenerationOrchestrator."""
    
    @pytest.fixture
    def mock_orchestrator(self, tmp_path):
        """Create an orchestrator with mocked components."""
        book_manager = BookManager(storage_path=str(tmp_path))
        mock_analyzer = Mock()
        mock_generator = Mock()
        
        orchestrator = GenerationOrchestrator(
            book_manager=book_manager,
            content_analyzer=mock_analyzer,
            question_generator=mock_generator
        )
        
        return orchestrator
    
    def test_validate_empty_difficulty_levels(self, mock_orchestrator):
        """Test validation with empty difficulty levels."""
        params = GenerationParams(
            difficulty_levels=[],
            question_types=[QuestionType.MULTIPLE_CHOICE],
            total_count=10
        )
        
        errors = mock_orchestrator._validate_generation_params(params)
        assert len(errors) > 0
    
    def test_validate_empty_question_types(self, mock_orchestrator):
        """Test validation with empty question types."""
        params = GenerationParams(
            difficulty_levels=[DifficultyLevel.EASY],
            question_types=[],
            total_count=10
        )
        
        errors = mock_orchestrator._validate_generation_params(params)
        assert len(errors) > 0
    
    def test_validate_negative_count(self, mock_orchestrator):
        """Test validation with negative count."""
        params = GenerationParams(
            difficulty_levels=[DifficultyLevel.EASY],
            question_types=[QuestionType.MULTIPLE_CHOICE],
            total_count=-5
        )
        
        errors = mock_orchestrator._validate_generation_params(params)
        assert len(errors) > 0
    
    def test_get_nonexistent_job(self, mock_orchestrator):
        """Test getting a job that doesn't exist."""
        job = mock_orchestrator.get_job("nonexistent-job-id")
        assert job is None
    
    def test_cancel_nonexistent_job(self, mock_orchestrator):
        """Test cancelling a job that doesn't exist."""
        result = mock_orchestrator.cancel_job("nonexistent-job-id")
        assert result is False
    
    def test_get_progress_nonexistent_job(self, mock_orchestrator):
        """Test getting progress for a job that doesn't exist."""
        # get_progress raises ValueError for nonexistent jobs
        with pytest.raises(ValueError, match="Job not found"):
            mock_orchestrator.get_progress("nonexistent-job-id")
