"""Integration tests for the complete question paper generation workflow.

These tests verify that all components work together correctly from
book upload to question paper generation.

Requirements: All requirements
"""

import pytest
import tempfile
import os
from pathlib import Path
from unittest.mock import Mock, patch, MagicMock

from src.storage.book_manager import BookManager
from src.processing.recursive_processor import RecursiveProcessor
from src.processing.content_analyzer import ContentAnalyzer
from src.processing.question_generator import QuestionGenerator
from src.processing.question_paper_assembler import QuestionPaperAssembler
from src.application.generation_orchestrator import GenerationOrchestrator
from src.models.question import GenerationParams, Question
from src.models.concept import Concept
from src.models.enums import (
    DifficultyLevel, QuestionType, OrganizationStrategy, 
    OutputFormat, ConceptType, JobStatus
)


class TestBookUploadWorkflow:
    """Integration tests for book upload workflow."""
    
    @pytest.fixture
    def book_manager(self, tmp_path):
        """Create a BookManager with temporary storage."""
        return BookManager(storage_path=str(tmp_path))
    
    @pytest.fixture
    def sample_text_content(self):
        """Sample educational text content."""
        return """
Chapter 1: Introduction to Biology

Biology is the scientific study of life and living organisms. This includes 
their physical structure, chemical processes, molecular interactions, 
physiological mechanisms, development, and evolution.

Section 1.1: What is Life?

Living organisms share several key characteristics:
1. Organization - Living things are highly organized
2. Metabolism - They process energy
3. Homeostasis - They maintain internal stability
4. Growth - They increase in size and complexity
5. Reproduction - They produce offspring
6. Response - They react to stimuli
7. Evolution - They change over generations

Section 1.2: The Scientific Method

The scientific method is a systematic approach to understanding the natural world:
1. Observation - Notice something interesting
2. Question - Ask why or how
3. Hypothesis - Propose an explanation
4. Experiment - Test the hypothesis
5. Analysis - Examine the results
6. Conclusion - Draw conclusions

Chapter 2: Cell Biology

The cell is the basic unit of life. All living organisms are composed of cells.

Section 2.1: Cell Structure

Cells contain various organelles:
- Nucleus: Contains genetic material (DNA)
- Mitochondria: Powerhouse of the cell, produces ATP
- Ribosomes: Protein synthesis
- Endoplasmic Reticulum: Protein and lipid processing
- Golgi Apparatus: Packaging and distribution

Section 2.2: Cell Division

Cells reproduce through division:
- Mitosis: Produces identical daughter cells
- Meiosis: Produces gametes with half the chromosomes
"""
    
    def test_upload_text_file(self, book_manager, sample_text_content, tmp_path):
        """Test uploading a text file."""
        # Create a text file
        file_path = tmp_path / "biology.txt"
        file_path.write_text(sample_text_content)
        
        # Upload - returns Book object
        book = book_manager.upload_book(
            user_id="test-user",
            file_path=str(file_path),
            title="Biology 101",
            author="Test Author"
        )
        
        # Verify
        assert book is not None
        assert book.id is not None
        
        # Retrieve by ID
        retrieved_book = book_manager.get_book(book.id)
        assert retrieved_book is not None
        assert retrieved_book.title == "Biology 101"
        assert retrieved_book.author == "Test Author"
        assert len(retrieved_book.content) > 0
    
    def test_upload_and_list_books(self, book_manager, sample_text_content, tmp_path):
        """Test uploading multiple books and listing them."""
        # Upload multiple books
        for i in range(3):
            file_path = tmp_path / f"book_{i}.txt"
            file_path.write_text(f"Content for book {i}\n\n{sample_text_content}")
            
            book_manager.upload_book(
                user_id="test-user",
                file_path=str(file_path),
                title=f"Book {i}"
            )
        
        # List books
        books = book_manager.list_books("test-user")
        
        assert len(books) == 3
        titles = [b.title for b in books]
        assert "Book 0" in titles
        assert "Book 1" in titles
        assert "Book 2" in titles
    
    def test_upload_and_delete_book(self, book_manager, sample_text_content, tmp_path):
        """Test uploading and deleting a book."""
        # Upload - returns Book object
        file_path = tmp_path / "temp_book.txt"
        file_path.write_text(sample_text_content)
        
        book = book_manager.upload_book(
            user_id="test-user",
            file_path=str(file_path),
            title="Temporary Book"
        )
        book_id = book.id
        
        # Verify exists
        assert book_manager.get_book(book_id) is not None
        
        # Delete
        success = book_manager.delete_book(book_id)
        assert success is True
        
        # Verify deleted - get_book raises FileNotFoundError for deleted books
        with pytest.raises(FileNotFoundError):
            book_manager.get_book(book_id)


class TestChapterExtractionWorkflow:
    """Integration tests for chapter extraction workflow."""
    
    @pytest.fixture
    def book_manager(self, tmp_path):
        """Create a BookManager with temporary storage."""
        return BookManager(storage_path=str(tmp_path))
    
    @pytest.fixture
    def multi_chapter_content(self):
        """Content with multiple chapters."""
        return """
Chapter 1: First Chapter

This is the content of the first chapter. It contains important information
about the topic at hand.

Chapter 2: Second Chapter

This is the content of the second chapter. It builds upon the concepts
introduced in the first chapter.

Chapter 3: Third Chapter

This is the content of the third chapter. It concludes the discussion
with advanced topics.
"""
    
    def test_extract_chapters(self, book_manager, multi_chapter_content, tmp_path):
        """Test chapter extraction from uploaded book."""
        # Upload book - returns Book object
        file_path = tmp_path / "chapters.txt"
        file_path.write_text(multi_chapter_content)
        
        book = book_manager.upload_book(
            user_id="test-user",
            file_path=str(file_path),
            title="Multi-Chapter Book"
        )
        
        # Get book with chapters by ID
        retrieved_book = book_manager.get_book(book.id)
        
        # Verify chapters were extracted
        assert retrieved_book.chapters is not None
        assert len(retrieved_book.chapters) >= 1  # At least one chapter


class TestRecursiveProcessingWorkflow:
    """Integration tests for recursive processing workflow."""
    
    @pytest.fixture
    def processor(self):
        """Create a RecursiveProcessor."""
        return RecursiveProcessor()
    
    def test_decompose_content(self, processor):
        """Test content decomposition into chunks."""
        content = """
This is a long piece of educational content that needs to be broken down
into smaller chunks for processing. The content discusses various topics
including biology, chemistry, and physics.

Biology is the study of life. It encompasses many sub-disciplines including
molecular biology, genetics, ecology, and evolution.

Chemistry is the study of matter and its interactions. It includes organic
chemistry, inorganic chemistry, and biochemistry.

Physics is the study of matter, energy, and their interactions. It includes
mechanics, thermodynamics, and quantum physics.
"""
        
        # Decompose
        tree = processor.decompose(
            content=content,
            max_chunk_size=200,
            min_chunk_size=50
        )
        
        # Verify tree structure
        assert tree is not None
        assert tree.root is not None
        assert len(tree.chunks) >= 1
        
        # Verify leaf chunks
        leaves = processor.get_leaf_chunks(tree)
        assert len(leaves) >= 1
        
        # Verify content coverage
        leaf_content = "".join(chunk.content for chunk in leaves)
        # Content should be preserved (allowing for whitespace differences)
        assert len(leaf_content.strip()) > 0


class TestQuestionGenerationWorkflow:
    """Integration tests for question generation workflow."""
    
    @pytest.fixture
    def assembler(self):
        """Create a QuestionPaperAssembler."""
        return QuestionPaperAssembler()
    
    @pytest.fixture
    def sample_questions(self):
        """Create sample questions for testing."""
        concept = Concept(
            text="Photosynthesis",
            relevance_score=0.9,
            concept_type=ConceptType.PROCESS,
            context="Biology",
            source_chunk_id="chunk-1"
        )
        
        return [
            Question(
                id="q1",
                text="What is photosynthesis?",
                question_type=QuestionType.MULTIPLE_CHOICE,
                difficulty=DifficultyLevel.EASY,
                source_concept=concept,
                options=["A process", "A structure", "A molecule", "A cell"],
                answer_key="A process"
            ),
            Question(
                id="q2",
                text="Explain the process of photosynthesis.",
                question_type=QuestionType.SHORT_ANSWER,
                difficulty=DifficultyLevel.MEDIUM,
                source_concept=concept,
                answer_key="Photosynthesis is the process by which plants convert light energy into chemical energy."
            ),
            Question(
                id="q3",
                text="Compare photosynthesis and cellular respiration.",
                question_type=QuestionType.ESSAY,
                difficulty=DifficultyLevel.HARD,
                source_concept=concept,
                answer_key="Both processes involve energy transformation..."
            )
        ]
    
    def test_assemble_question_paper(self, assembler, sample_questions):
        """Test assembling questions into a paper."""
        paper = assembler.assemble(
            questions=sample_questions,
            title="Biology Test",
            organization_strategy=OrganizationStrategy.BY_DIFFICULTY,
            include_answer_key=True
        )
        
        # Verify paper structure
        assert paper is not None
        assert paper.title == "Biology Test"
        assert paper.metadata.total_questions == 3
        assert len(paper.sections) >= 1
        assert paper.answer_key is not None
    
    def test_format_paper_as_text(self, assembler, sample_questions):
        """Test formatting paper as text."""
        paper = assembler.assemble(
            questions=sample_questions,
            title="Test Paper"
        )
        
        text_output = assembler.format_output(paper, OutputFormat.TEXT)
        
        # Verify text output
        assert "Test Paper" in text_output
        assert "1." in text_output  # Question numbering
        assert "ANSWER KEY" in text_output
    
    def test_format_paper_as_json(self, assembler, sample_questions):
        """Test formatting paper as JSON."""
        import json
        
        paper = assembler.assemble(
            questions=sample_questions,
            title="Test Paper"
        )
        
        json_output = assembler.format_output(paper, OutputFormat.JSON)
        
        # Verify valid JSON
        parsed = json.loads(json_output)
        assert parsed["title"] == "Test Paper"
        assert "sections" in parsed
        assert "answer_key" in parsed


class TestOrchestratorWorkflow:
    """Integration tests for the orchestrator workflow."""
    
    @pytest.fixture
    def mock_orchestrator(self, tmp_path):
        """Create an orchestrator with mocked LLM components."""
        book_manager = BookManager(storage_path=str(tmp_path))
        
        # Create mock content analyzer
        mock_analyzer = Mock(spec=ContentAnalyzer)
        mock_analyzer.analyze_chunk.return_value = [
            Concept(
                text="Test concept",
                relevance_score=0.8,
                concept_type=ConceptType.TERM,
                context="Test context",
                source_chunk_id="chunk-1"
            )
        ]
        mock_analyzer.aggregate_concepts.return_value = [
            Concept(
                text="Aggregated concept",
                relevance_score=0.9,
                concept_type=ConceptType.TERM,
                context="Test context",
                source_chunk_id="chunk-1"
            )
        ]
        
        # Create mock question generator
        mock_generator = Mock(spec=QuestionGenerator)
        mock_generator.generate_questions.return_value = [
            Question(
                id="q1",
                text="Test question?",
                question_type=QuestionType.MULTIPLE_CHOICE,
                difficulty=DifficultyLevel.EASY,
                options=["A", "B", "C", "D"],
                answer_key="A"
            )
        ]
        
        orchestrator = GenerationOrchestrator(
            book_manager=book_manager,
            content_analyzer=mock_analyzer,
            question_generator=mock_generator
        )
        
        return orchestrator, book_manager
    
    def test_job_creation_and_retrieval(self, mock_orchestrator):
        """Test creating and retrieving jobs."""
        orchestrator, _ = mock_orchestrator
        
        params = GenerationParams(
            difficulty_levels=[DifficultyLevel.EASY],
            question_types=[QuestionType.MULTIPLE_CHOICE],
            total_count=5
        )
        
        # Create job
        job = orchestrator.create_job(
            user_id="test-user",
            book_id="test-book",
            chapter_ids=["ch1"],
            params=params
        )
        
        # Verify job created
        assert job is not None
        assert job.status == JobStatus.PENDING
        
        # Retrieve job
        retrieved = orchestrator.get_job(job.id)
        assert retrieved is not None
        assert retrieved.id == job.id
    
    def test_job_cancellation(self, mock_orchestrator):
        """Test job cancellation."""
        orchestrator, _ = mock_orchestrator
        
        params = GenerationParams(
            difficulty_levels=[DifficultyLevel.EASY],
            question_types=[QuestionType.MULTIPLE_CHOICE],
            total_count=5
        )
        
        # Create job
        job = orchestrator.create_job(
            user_id="test-user",
            book_id="test-book",
            chapter_ids=["ch1"],
            params=params
        )
        
        # Cancel job
        success = orchestrator.cancel_job(job.id)
        assert success is True
        
        # Verify cancelled
        retrieved = orchestrator.get_job(job.id)
        assert retrieved.status == JobStatus.CANCELLED
    
    def test_parameter_validation(self, mock_orchestrator):
        """Test parameter validation."""
        orchestrator, _ = mock_orchestrator
        
        # Valid params
        valid_params = GenerationParams(
            difficulty_levels=[DifficultyLevel.EASY],
            question_types=[QuestionType.MULTIPLE_CHOICE],
            total_count=10
        )
        
        errors = orchestrator._validate_generation_params(valid_params)
        assert len(errors) == 0
        
        # Invalid params
        invalid_params = GenerationParams(
            difficulty_levels=[],
            question_types=[],
            total_count=-1
        )
        
        errors = orchestrator._validate_generation_params(invalid_params)
        assert len(errors) > 0


class TestEndToEndWorkflow:
    """End-to-end integration tests."""
    
    @pytest.fixture
    def setup_environment(self, tmp_path):
        """Set up test environment with all components."""
        book_manager = BookManager(storage_path=str(tmp_path))
        assembler = QuestionPaperAssembler()
        
        return {
            "book_manager": book_manager,
            "assembler": assembler,
            "tmp_path": tmp_path
        }
    
    def test_complete_workflow_with_mocked_llm(self, setup_environment):
        """Test complete workflow from upload to question paper."""
        env = setup_environment
        
        # 1. Create test content
        content = """
Chapter 1: Introduction

This chapter introduces the basic concepts of the subject.
Key terms include: definition, explanation, and understanding.

Chapter 2: Advanced Topics

This chapter covers more advanced material.
Important processes include: analysis, synthesis, and evaluation.
"""
        
        # 2. Upload book - returns Book object
        file_path = env["tmp_path"] / "test_book.txt"
        file_path.write_text(content)
        
        book = env["book_manager"].upload_book(
            user_id="test-user",
            file_path=str(file_path),
            title="Test Book"
        )
        book_id = book.id
        
        # 3. Verify book uploaded
        assert book is not None
        assert book.title == "Test Book"
        
        # 4. Create sample questions (simulating LLM output)
        questions = [
            Question(
                id="q1",
                text="What is the main topic of Chapter 1?",
                question_type=QuestionType.MULTIPLE_CHOICE,
                difficulty=DifficultyLevel.EASY,
                options=["Introduction", "Conclusion", "Summary", "Review"],
                answer_key="Introduction"
            ),
            Question(
                id="q2",
                text="Explain the key terms from Chapter 1.",
                question_type=QuestionType.SHORT_ANSWER,
                difficulty=DifficultyLevel.MEDIUM,
                answer_key="Definition, explanation, and understanding"
            ),
            Question(
                id="q3",
                text="Compare the topics in Chapter 1 and Chapter 2.",
                question_type=QuestionType.ESSAY,
                difficulty=DifficultyLevel.HARD,
                answer_key="Chapter 1 covers basics while Chapter 2 covers advanced topics."
            )
        ]
        
        # 5. Assemble question paper
        paper = env["assembler"].assemble(
            questions=questions,
            title=f"Test - {book.title}",
            organization_strategy=OrganizationStrategy.BY_DIFFICULTY,
            include_answer_key=True
        )
        
        # 6. Verify paper
        assert paper is not None
        assert paper.metadata.total_questions == 3
        assert paper.answer_key is not None
        
        # 7. Format output
        text_output = env["assembler"].format_output(paper, OutputFormat.TEXT)
        assert "Test - Test Book" in text_output
        assert "ANSWER KEY" in text_output
        
        # 8. Clean up
        env["book_manager"].delete_book(book_id)
        with pytest.raises(FileNotFoundError):
            env["book_manager"].get_book(book_id)
