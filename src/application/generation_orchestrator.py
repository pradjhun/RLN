"""Generation Orchestrator for coordinating question paper generation workflow.

This module contains the GenerationOrchestrator class that coordinates all
components to generate question papers from books using the RLM approach.

Requirements: 1.1, 1.2, 3.1, 3.3, 5.1, 6.1, 7.1, 8.1, 9.1
"""

import logging
import uuid
from datetime import datetime
from typing import Dict, List, Optional, Callable, Tuple

from src.models.book import Book, Chapter
from src.models.chunk import Chunk, ChunkTree
from src.models.concept import Concept
from src.models.question import Question, QuestionPaper, GenerationParams
from src.models.job import GenerationJob
from src.models.enums import (
    JobStatus, DifficultyLevel, QuestionType, 
    OrganizationStrategy, OutputFormat
)
from src.storage.book_manager import BookManager
from src.processing.recursive_processor import RecursiveProcessor
from src.processing.content_analyzer import ContentAnalyzer
from src.processing.question_generator import QuestionGenerator
from src.processing.question_paper_assembler import QuestionPaperAssembler
from src.processing.rlm_processor import RLMProcessor


# Configure logging
logger = logging.getLogger(__name__)


class ValidationError(Exception):
    """Exception raised for parameter validation errors."""
    
    def __init__(self, message: str, field: Optional[str] = None, details: Optional[Dict] = None):
        """
        Initialize ValidationError.
        
        Args:
            message: Error message
            field: Optional field name that caused the error
            details: Optional additional details
        """
        super().__init__(message)
        self.message = message
        self.field = field
        self.details = details or {}
    
    def __str__(self) -> str:
        if self.field:
            return f"Validation error in '{self.field}': {self.message}"
        return f"Validation error: {self.message}"


class GenerationOrchestrator:
    """
    Orchestrates the complete question paper generation workflow.
    
    This class coordinates all components following the RLM workflow:
    1. Decompose chapters into hierarchical chunks
    2. Process recursively (bottom-up concept extraction and question generation)
    3. Merge and deduplicate questions
    4. Refine and format into final question paper
    
    Requirements: 1.1, 1.2, 3.1, 3.3, 5.1, 6.1, 7.1, 8.1, 9.1
    """
    
    def __init__(
        self,
        book_manager: Optional[BookManager] = None,
        recursive_processor: Optional[RecursiveProcessor] = None,
        content_analyzer: Optional[ContentAnalyzer] = None,
        question_generator: Optional[QuestionGenerator] = None,
        assembler: Optional[QuestionPaperAssembler] = None,
        rlm_processor: Optional[RLMProcessor] = None
    ):
        """
        Initialize the GenerationOrchestrator.
        
        Args:
            book_manager: BookManager instance (created if not provided)
            recursive_processor: RecursiveProcessor instance (created if not provided)
            content_analyzer: ContentAnalyzer instance (created if not provided)
            question_generator: QuestionGenerator instance (created if not provided)
            assembler: QuestionPaperAssembler instance (created if not provided)
            rlm_processor: RLMProcessor instance (created if not provided)
        """
        self.book_manager = book_manager or BookManager()
        self.recursive_processor = recursive_processor or RecursiveProcessor()
        self.content_analyzer = content_analyzer or ContentAnalyzer()
        self.question_generator = question_generator or QuestionGenerator()
        self.assembler = assembler or QuestionPaperAssembler()
        self.rlm_processor = rlm_processor or RLMProcessor(
            content_analyzer=self.content_analyzer,
            question_generator=self.question_generator
        )
        
        # Job storage (in-memory for MVP)
        self._jobs: Dict[str, GenerationJob] = {}
        
        # Cancellation flags
        self._cancelled_jobs: set = set()
        
        logger.debug("Initialized GenerationOrchestrator")
    
    def generate_question_paper(
        self,
        book_id: str,
        chapter_ids: List[str],
        params: GenerationParams,
        user_id: str = "default",
        title: Optional[str] = None,
        progress_callback: Optional[Callable[[float], None]] = None
    ) -> QuestionPaper:
        """
        Generate a question paper from specified chapters.
        
        This method coordinates the complete RLM workflow:
        1. Retrieve chapters from book
        2. Decompose each chapter into chunks
        3. Process recursively to extract concepts and generate questions
        4. Aggregate and deduplicate questions
        5. Select and organize questions
        6. Format into final question paper
        
        Args:
            book_id: ID of the book to generate questions from
            chapter_ids: List of chapter IDs to include
            params: Generation parameters (difficulty, types, count, etc.)
            user_id: User ID for book access
            title: Optional title for the question paper
            progress_callback: Optional callback for progress updates
        
        Returns:
            Generated QuestionPaper
        
        Raises:
            ValueError: If book or chapters not found, or invalid parameters
        
        Requirements: 1.1, 1.2, 3.1, 3.3, 5.1, 6.1, 7.1, 8.1, 9.1
        """
        logger.info(f"Starting question paper generation for book {book_id}")
        
        # Create job for tracking
        job_id = str(uuid.uuid4())
        job = GenerationJob(
            id=job_id,
            user_id=user_id,
            book_id=book_id,
            chapter_ids=chapter_ids,
            params=params,
            status=JobStatus.PROCESSING
        )
        self._jobs[job_id] = job
        
        try:
            # Phase 1: Retrieve book and chapters (10% progress)
            self._update_progress(job, 0.05, progress_callback)
            book = self.book_manager.get_book(book_id)
            if not book:
                raise ValueError(f"Book not found: {book_id}")
            
            chapters = self._get_chapters(book, chapter_ids)
            if not chapters:
                raise ValueError(f"No chapters found for IDs: {chapter_ids}")
            
            # Ensure chapters have content
            chapters_with_content = self.book_manager.get_chapters(book_id, [ch.id for ch in chapters])
            
            self._update_progress(job, 0.20, progress_callback)
            logger.debug(f"Retrieved {len(chapters_with_content)} chapters with content")
            
            # Phase 2: Process chapters using RLM - extract concepts and generate questions (70% progress)
            all_questions = self._process_chapters_rlm(
                chapters_with_content, params, job, progress_callback
            )
            self._update_progress(job, 0.70, progress_callback)
            logger.debug(f"Generated {len(all_questions)} raw questions")
            
            # Phase 4: Aggregate and deduplicate (80% progress)
            deduplicated = self.assembler.deduplicate_questions(all_questions)
            self._update_progress(job, 0.80, progress_callback)
            logger.debug(f"Deduplicated to {len(deduplicated)} questions")
            
            # Phase 5: Select questions based on distribution (90% progress)
            selected = self._select_questions(deduplicated, params)
            self._update_progress(job, 0.90, progress_callback)
            logger.debug(f"Selected {len(selected)} questions")
            
            # Phase 6: Assemble and format question paper (100% progress)
            paper_title = title or f"Question Paper - {book.title}"
            paper = self.assembler.assemble(
                questions=selected,
                title=paper_title,
                organization_strategy=params.organization_strategy,
                include_answer_key=True
            )
            
            # Mark job complete
            job.mark_completed(paper)
            self._update_progress(job, 1.0, progress_callback)
            
            logger.info(f"Question paper generation complete: {paper.metadata.total_questions} questions")
            return paper
            
        except Exception as e:
            logger.error(f"Question paper generation failed: {e}")
            job.mark_failed(str(e))
            raise
    
    def _get_chapters(self, book: Book, chapter_ids: List[str]) -> List[Chapter]:
        """Get chapters from book by IDs."""
        if not chapter_ids:
            # Return all chapters if none specified
            return book.chapters
        
        chapters = []
        for chapter in book.chapters:
            if chapter.id in chapter_ids:
                chapters.append(chapter)
        
        return chapters
    
    def _decompose_chapters(
        self,
        chapters: List[Chapter],
        job: GenerationJob,
        progress_callback: Optional[Callable[[float], None]]
    ) -> List[ChunkTree]:
        """Decompose chapters into chunk trees."""
        chunk_trees = []
        
        for i, chapter in enumerate(chapters):
            # Check for cancellation
            if job.id in self._cancelled_jobs:
                raise RuntimeError("Job cancelled")
            
            tree = self.recursive_processor.decompose(
                content=chapter.content,
                max_chunk_size=2000,
                min_chunk_size=200
            )
            chunk_trees.append(tree)
            
            # Update progress within decomposition phase (10% to 20%)
            progress = 0.10 + (0.10 * (i + 1) / len(chapters))
            self._update_progress(job, progress, progress_callback)
        
        return chunk_trees
    
    def _process_chapters_rlm(
        self,
        chapters: List[Chapter],
        params: GenerationParams,
        job: GenerationJob,
        progress_callback: Optional[Callable[[float], None]]
    ) -> List[Question]:
        """Process chapters using RLM approach to generate questions."""
        all_questions = []
        
        # Generate more questions than needed to account for deduplication
        # Request 50% more to ensure we have enough after deduplication
        target_count = int(params.total_count * 1.5)
        questions_per_chapter = max(2, target_count // len(chapters))
        
        for i, chapter in enumerate(chapters):
            # Check for cancellation
            if job.id in self._cancelled_jobs:
                raise RuntimeError("Job cancelled")
            
            # Skip chapters with no content
            if not chapter.content or not chapter.content.strip():
                logger.warning(f"Skipping empty chapter: {chapter.id}")
                continue
            
            # Process this chapter using RLM processor
            # Use the first difficulty level and question types from params
            difficulty = params.difficulty_levels[0] if params.difficulty_levels else DifficultyLevel.MEDIUM
            
            # Use FAST MODE for better performance (2-3 LLM calls vs 10-20+)
            questions = self.rlm_processor.process_chapter_fast(
                chapter_content=chapter.content,
                question_types=params.question_types,
                difficulty=difficulty,
                count=questions_per_chapter
            )
            all_questions.extend(questions)
            
            # Update progress within processing phase (20% to 70%)
            progress = 0.20 + (0.50 * (i + 1) / len(chapters))
            self._update_progress(job, progress, progress_callback)
        
        return all_questions
    
    def _select_questions(
        self,
        questions: List[Question],
        params: GenerationParams
    ) -> List[Question]:
        """Select questions based on parameters."""
        if not questions:
            return []
        
        # Build distribution from params
        distribution = params.distribution.copy() if params.distribution else {}
        
        # If no distribution specified, use difficulty levels from params
        if not distribution and params.difficulty_levels:
            # Distribute evenly across requested difficulty levels
            count_per_level = params.total_count // len(params.difficulty_levels)
            remainder = params.total_count % len(params.difficulty_levels)
            
            for i, level in enumerate(params.difficulty_levels):
                count = count_per_level + (1 if i < remainder else 0)
                distribution[level.value.lower()] = count
        
        # Select based on distribution
        if distribution:
            selected = self.assembler.select_questions(questions, distribution)
        else:
            # No distribution - take first N questions
            selected = questions[:params.total_count]
        
        return selected
    
    def _update_progress(
        self,
        job: GenerationJob,
        progress: float,
        callback: Optional[Callable[[float], None]]
    ) -> None:
        """Update job progress and call callback if provided."""
        try:
            job.update_progress(progress)
        except ValueError:
            # Progress can't decrease, ignore
            pass
        
        if callback:
            callback(progress)
    
    # Job Management Methods
    
    def create_job(
        self,
        user_id: str,
        book_id: str,
        chapter_ids: List[str],
        params: GenerationParams
    ) -> GenerationJob:
        """
        Create a new generation job without starting it.
        
        Args:
            user_id: User ID
            book_id: Book ID
            chapter_ids: Chapter IDs to process
            params: Generation parameters
        
        Returns:
            Created GenerationJob
        """
        job_id = str(uuid.uuid4())
        job = GenerationJob(
            id=job_id,
            user_id=user_id,
            book_id=book_id,
            chapter_ids=chapter_ids,
            params=params,
            status=JobStatus.PENDING
        )
        self._jobs[job_id] = job
        logger.debug(f"Created job {job_id}")
        return job
    
    def get_job(self, job_id: str) -> Optional[GenerationJob]:
        """
        Get a job by ID.
        
        Args:
            job_id: Job ID
        
        Returns:
            GenerationJob if found, None otherwise
        """
        return self._jobs.get(job_id)
    
    def get_progress(self, job_id: str) -> float:
        """
        Get the progress of a job.
        
        Args:
            job_id: Job ID
        
        Returns:
            Progress value between 0.0 and 1.0
        
        Raises:
            ValueError: If job not found
        
        Requirements: 10.1
        """
        job = self._jobs.get(job_id)
        if not job:
            raise ValueError(f"Job not found: {job_id}")
        return job.progress
    
    def cancel_job(self, job_id: str) -> bool:
        """
        Cancel a running job.
        
        Args:
            job_id: Job ID to cancel
        
        Returns:
            True if job was cancelled, False if not found or already complete
        
        Requirements: 10.4
        """
        job = self._jobs.get(job_id)
        if not job:
            logger.warning(f"Cannot cancel: job not found {job_id}")
            return False
        
        if job.status in [JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.CANCELLED]:
            logger.warning(f"Cannot cancel: job already in terminal state {job.status}")
            return False
        
        # Mark for cancellation
        self._cancelled_jobs.add(job_id)
        job.mark_cancelled()
        logger.info(f"Cancelled job {job_id}")
        return True
    
    def list_jobs(self, user_id: Optional[str] = None) -> List[GenerationJob]:
        """
        List all jobs, optionally filtered by user.
        
        Args:
            user_id: Optional user ID to filter by
        
        Returns:
            List of GenerationJob objects
        """
        if user_id:
            return [j for j in self._jobs.values() if j.user_id == user_id]
        return list(self._jobs.values())

    # Parameter Validation Methods
    
    def validate_params(
        self,
        book_id: str,
        chapter_ids: List[str],
        params: GenerationParams,
        user_id: str = "default"
    ) -> Tuple[bool, List[str]]:
        """
        Validate generation parameters.
        
        This method validates all input parameters and returns a tuple of
        (is_valid, error_messages). If is_valid is True, error_messages is empty.
        
        Args:
            book_id: Book ID to validate
            chapter_ids: Chapter IDs to validate
            params: Generation parameters to validate
            user_id: User ID for book access
        
        Returns:
            Tuple of (is_valid: bool, error_messages: List[str])
        
        Requirements: 4.1, 4.2
        """
        errors = []
        
        # Validate book_id
        if not book_id:
            errors.append("book_id is required")
        elif not isinstance(book_id, str):
            errors.append("book_id must be a string")
        
        # Validate chapter_ids
        if chapter_ids is None:
            errors.append("chapter_ids is required")
        elif not isinstance(chapter_ids, list):
            errors.append("chapter_ids must be a list")
        
        # Validate params
        param_errors = self._validate_generation_params(params)
        errors.extend(param_errors)
        
        # Validate book exists (if book_id is valid)
        if book_id and isinstance(book_id, str):
            try:
                book = self.book_manager.get_book(book_id)
                if not book:
                    errors.append(f"Book not found: {book_id}")
                elif chapter_ids and isinstance(chapter_ids, list):
                    # Validate chapter_ids exist in book
                    book_chapter_ids = {ch.id for ch in book.chapters}
                    invalid_chapters = [cid for cid in chapter_ids if cid not in book_chapter_ids]
                    if invalid_chapters:
                        errors.append(f"Invalid chapter IDs: {invalid_chapters}")
            except Exception as e:
                errors.append(f"Error accessing book: {str(e)}")
        
        return (len(errors) == 0, errors)
    
    def _validate_generation_params(self, params: GenerationParams) -> List[str]:
        """
        Validate GenerationParams object.
        
        Args:
            params: GenerationParams to validate
        
        Returns:
            List of error messages (empty if valid)
        """
        errors = []
        
        if params is None:
            errors.append("params is required")
            return errors
        
        # Validate difficulty_levels
        if not params.difficulty_levels:
            errors.append("At least one difficulty level is required")
        else:
            valid_difficulties = {DifficultyLevel.EASY, DifficultyLevel.MEDIUM, DifficultyLevel.HARD}
            for level in params.difficulty_levels:
                if level not in valid_difficulties:
                    errors.append(f"Invalid difficulty level: {level}")
        
        # Validate question_types
        if not params.question_types:
            errors.append("At least one question type is required")
        else:
            valid_types = {QuestionType.MULTIPLE_CHOICE, QuestionType.SHORT_ANSWER, QuestionType.ESSAY}
            for qtype in params.question_types:
                if qtype not in valid_types:
                    errors.append(f"Invalid question type: {qtype}")
        
        # Validate total_count
        if params.total_count is None:
            errors.append("total_count is required")
        elif not isinstance(params.total_count, int):
            errors.append("total_count must be an integer")
        elif params.total_count < 0:
            errors.append("total_count must be non-negative")
        elif params.total_count > 1000:
            errors.append("total_count cannot exceed 1000")
        
        # Validate distribution if provided
        if params.distribution:
            total_in_dist = sum(params.distribution.values())
            if total_in_dist > params.total_count:
                errors.append(
                    f"Distribution total ({total_in_dist}) exceeds total_count ({params.total_count})"
                )
            
            # Validate distribution keys
            valid_dist_keys = {
                "easy", "medium", "hard",
                "multiple_choice", "short_answer", "essay"
            }
            for key in params.distribution.keys():
                if key.lower() not in valid_dist_keys:
                    errors.append(f"Invalid distribution key: {key}")
            
            # Validate distribution values
            for key, value in params.distribution.items():
                if not isinstance(value, int) or value < 0:
                    errors.append(f"Distribution value for '{key}' must be a non-negative integer")
        
        return errors
    
    def validate_and_raise(
        self,
        book_id: str,
        chapter_ids: List[str],
        params: GenerationParams,
        user_id: str = "default"
    ) -> None:
        """
        Validate parameters and raise ValidationError if invalid.
        
        This is a convenience method that calls validate_params and raises
        a ValidationError if validation fails.
        
        Args:
            book_id: Book ID to validate
            chapter_ids: Chapter IDs to validate
            params: Generation parameters to validate
            user_id: User ID for book access
        
        Raises:
            ValidationError: If any parameter is invalid
        
        Requirements: 4.1, 4.2
        """
        is_valid, errors = self.validate_params(book_id, chapter_ids, params, user_id)
        
        if not is_valid:
            raise ValidationError(
                message="; ".join(errors),
                details={"errors": errors}
            )
