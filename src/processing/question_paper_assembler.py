"""Question Paper Assembler component for aggregating and organizing questions.

This module contains the QuestionPaperAssembler class that aggregates questions
from multiple sources, deduplicates them, and organizes them into a coherent
question paper.

Requirements: 8.1, 8.2, 8.3, 8.4
"""

import logging
import random
from typing import Dict, List, Optional, Union

from src.models.question import Question
from src.models.enums import DifficultyLevel, QuestionType, OrganizationStrategy, OutputFormat


# Configure logging
logger = logging.getLogger(__name__)


class QuestionPaperAssembler:
    """
    Assembles questions from multiple sources into a coherent question paper.
    
    This class handles:
    - Aggregating questions from multiple chunks/sources
    - Deduplicating questions using text similarity (exact match for MVP)
    - Organizing questions by difficulty, type, or mixed strategy
    - Selecting questions to match requested distribution
    
    Requirements: 8.1, 8.2, 8.3, 8.4
    """
    
    # Define the order for difficulty levels (easy -> medium -> hard)
    DIFFICULTY_ORDER = {
        DifficultyLevel.EASY: 0,
        DifficultyLevel.MEDIUM: 1,
        DifficultyLevel.HARD: 2
    }
    
    # Define the order for question types (MCQ -> short answer -> essay)
    TYPE_ORDER = {
        QuestionType.MULTIPLE_CHOICE: 0,
        QuestionType.SHORT_ANSWER: 1,
        QuestionType.ESSAY: 2
    }
    
    def __init__(self):
        """Initialize the QuestionPaperAssembler."""
        logger.debug("Initialized QuestionPaperAssembler")
    
    def aggregate_questions(
        self,
        question_lists: List[List[Question]]
    ) -> List[Question]:
        """
        Aggregate questions from multiple sources into a single collection.
        
        This method combines questions from multiple lists (e.g., from different
        chunks or chapters) into a single flat list while preserving the order
        of questions within each source list.
        
        Args:
            question_lists: A list of question lists, where each inner list
                           contains questions from a single source (chunk/chapter)
        
        Returns:
            A single list containing all questions from all sources
        
        Requirements: 8.1 - Question aggregation from multiple sources
        
        Example:
            >>> assembler = QuestionPaperAssembler()
            >>> list1 = [question1, question2]
            >>> list2 = [question3, question4]
            >>> result = assembler.aggregate_questions([list1, list2])
            >>> len(result)
            4
        """
        if not question_lists:
            logger.debug("No question lists provided for aggregation")
            return []
        
        aggregated: List[Question] = []
        
        for i, question_list in enumerate(question_lists):
            if question_list:
                logger.debug(
                    f"Aggregating {len(question_list)} questions from source {i + 1}"
                )
                aggregated.extend(question_list)
        
        logger.info(
            f"Aggregated {len(aggregated)} questions from {len(question_lists)} sources"
        )
        
        return aggregated
    
    def deduplicate_questions(
        self,
        questions: List[Question]
    ) -> List[Question]:
        """
        Remove duplicate questions using exact text match.
        
        This method removes questions that have identical question text,
        keeping only the first occurrence of each unique question.
        For MVP, this uses exact string matching on the question text.
        
        Args:
            questions: A list of questions that may contain duplicates
        
        Returns:
            A list of questions with duplicates removed, preserving the
            order of first occurrences
        
        Requirements: 8.2 - Question deduplication
        
        Example:
            >>> assembler = QuestionPaperAssembler()
            >>> q1 = Question(id="1", text="What is X?", ...)
            >>> q2 = Question(id="2", text="What is X?", ...)  # duplicate
            >>> q3 = Question(id="3", text="What is Y?", ...)
            >>> result = assembler.deduplicate_questions([q1, q2, q3])
            >>> len(result)
            2
        """
        if not questions:
            logger.debug("No questions provided for deduplication")
            return []
        
        seen_texts: set = set()
        deduplicated: List[Question] = []
        duplicates_removed = 0
        
        for question in questions:
            # Normalize the question text for comparison
            # Strip whitespace and convert to lowercase for more robust matching
            normalized_text = question.text.strip().lower()
            
            if normalized_text not in seen_texts:
                seen_texts.add(normalized_text)
                deduplicated.append(question)
            else:
                duplicates_removed += 1
                logger.debug(
                    f"Removed duplicate question: '{question.text[:50]}...'"
                    if len(question.text) > 50
                    else f"Removed duplicate question: '{question.text}'"
                )
        
        logger.info(
            f"Deduplication complete: {len(deduplicated)} unique questions, "
            f"{duplicates_removed} duplicates removed"
        )
        
        return deduplicated
    
    def aggregate_and_deduplicate(
        self,
        question_lists: List[List[Question]]
    ) -> List[Question]:
        """
        Convenience method to aggregate and deduplicate questions in one step.
        
        This combines aggregate_questions and deduplicate_questions into a
        single operation for common use cases.
        
        Args:
            question_lists: A list of question lists from multiple sources
        
        Returns:
            A deduplicated list of all questions from all sources
        
        Requirements: 8.1, 8.2
        """
        aggregated = self.aggregate_questions(question_lists)
        return self.deduplicate_questions(aggregated)
    
    def organize_questions(
        self,
        questions: List[Question],
        strategy: Union[OrganizationStrategy, str]
    ) -> List[Question]:
        """
        Organize questions according to the specified strategy.
        
        This method arranges questions based on the organization strategy:
        - BY_DIFFICULTY: Groups questions by difficulty level (easy, medium, hard)
        - BY_TYPE: Groups questions by type (MCQ, short answer, essay)
        - MIXED: Interleaves questions of different types and difficulties
        
        Args:
            questions: A list of questions to organize
            strategy: The organization strategy to use (OrganizationStrategy enum or string)
        
        Returns:
            A list of questions organized according to the strategy
        
        Requirements: 8.3 - Question organization by type and difficulty
        
        Example:
            >>> assembler = QuestionPaperAssembler()
            >>> organized = assembler.organize_questions(questions, OrganizationStrategy.BY_DIFFICULTY)
        """
        if not questions:
            logger.debug("No questions provided for organization")
            return []
        
        # Convert string to enum if necessary
        if isinstance(strategy, str):
            try:
                strategy = OrganizationStrategy(strategy)
            except ValueError:
                logger.warning(f"Unknown strategy '{strategy}', defaulting to BY_DIFFICULTY")
                strategy = OrganizationStrategy.BY_DIFFICULTY
        
        logger.debug(f"Organizing {len(questions)} questions using strategy: {strategy.value}")
        
        if strategy == OrganizationStrategy.BY_DIFFICULTY:
            return self._organize_by_difficulty(questions)
        elif strategy == OrganizationStrategy.BY_TYPE:
            return self._organize_by_type(questions)
        elif strategy == OrganizationStrategy.MIXED:
            return self._organize_mixed(questions)
        elif strategy == OrganizationStrategy.BY_TOPIC:
            # BY_TOPIC falls back to BY_DIFFICULTY for MVP
            logger.debug("BY_TOPIC strategy not fully implemented, using BY_DIFFICULTY")
            return self._organize_by_difficulty(questions)
        else:
            logger.warning(f"Unknown strategy {strategy}, defaulting to BY_DIFFICULTY")
            return self._organize_by_difficulty(questions)
    
    def _organize_by_difficulty(self, questions: List[Question]) -> List[Question]:
        """
        Organize questions by difficulty level (easy -> medium -> hard).
        
        Questions are grouped by difficulty level, with all EASY questions first,
        followed by MEDIUM, then HARD. Within each difficulty level, the original
        order is preserved.
        
        Args:
            questions: List of questions to organize
        
        Returns:
            Questions sorted by difficulty level
        """
        # Sort by difficulty level using the defined order
        sorted_questions = sorted(
            questions,
            key=lambda q: self.DIFFICULTY_ORDER.get(q.difficulty, 99)
        )
        
        logger.debug(
            f"Organized by difficulty: "
            f"EASY={sum(1 for q in sorted_questions if q.difficulty == DifficultyLevel.EASY)}, "
            f"MEDIUM={sum(1 for q in sorted_questions if q.difficulty == DifficultyLevel.MEDIUM)}, "
            f"HARD={sum(1 for q in sorted_questions if q.difficulty == DifficultyLevel.HARD)}"
        )
        
        return sorted_questions
    
    def _organize_by_type(self, questions: List[Question]) -> List[Question]:
        """
        Organize questions by type (MCQ -> short answer -> essay).
        
        Questions are grouped by question type, with all MULTIPLE_CHOICE questions
        first, followed by SHORT_ANSWER, then ESSAY. Within each type, the original
        order is preserved.
        
        Args:
            questions: List of questions to organize
        
        Returns:
            Questions sorted by question type
        """
        # Sort by question type using the defined order
        sorted_questions = sorted(
            questions,
            key=lambda q: self.TYPE_ORDER.get(q.question_type, 99)
        )
        
        logger.debug(
            f"Organized by type: "
            f"MCQ={sum(1 for q in sorted_questions if q.question_type == QuestionType.MULTIPLE_CHOICE)}, "
            f"SHORT={sum(1 for q in sorted_questions if q.question_type == QuestionType.SHORT_ANSWER)}, "
            f"ESSAY={sum(1 for q in sorted_questions if q.question_type == QuestionType.ESSAY)}"
        )
        
        return sorted_questions
    
    def _organize_mixed(self, questions: List[Question]) -> List[Question]:
        """
        Organize questions in a mixed/interleaved pattern.
        
        This strategy interleaves questions of different types and difficulties
        to create variety throughout the question paper. Questions are distributed
        to avoid clustering of similar questions.
        
        The algorithm:
        1. Group questions by (difficulty, type) pairs
        2. Interleave from each group in round-robin fashion
        
        Args:
            questions: List of questions to organize
        
        Returns:
            Questions interleaved by type and difficulty
        """
        if len(questions) <= 1:
            return list(questions)
        
        # Group questions by (difficulty, type) pairs
        groups: Dict[tuple, List[Question]] = {}
        for question in questions:
            key = (question.difficulty, question.question_type)
            if key not in groups:
                groups[key] = []
            groups[key].append(question)
        
        # Sort group keys for consistent ordering
        sorted_keys = sorted(
            groups.keys(),
            key=lambda k: (self.DIFFICULTY_ORDER.get(k[0], 99), self.TYPE_ORDER.get(k[1], 99))
        )
        
        # Interleave questions from each group in round-robin fashion
        result: List[Question] = []
        group_indices = {key: 0 for key in sorted_keys}
        
        while len(result) < len(questions):
            added_this_round = False
            for key in sorted_keys:
                idx = group_indices[key]
                if idx < len(groups[key]):
                    result.append(groups[key][idx])
                    group_indices[key] += 1
                    added_this_round = True
            
            if not added_this_round:
                break
        
        logger.debug(f"Organized {len(result)} questions using mixed strategy")
        
        return result
    
    def select_questions(
        self,
        questions: List[Question],
        distribution: Dict[str, int]
    ) -> List[Question]:
        """
        Select questions to match a requested distribution.
        
        This method selects questions from the available pool to match the
        specified distribution. The distribution can specify counts by:
        - Difficulty level (e.g., {"easy": 5, "medium": 3, "hard": 2})
        - Question type (e.g., {"multiple_choice": 4, "short_answer": 3, "essay": 3})
        
        If there aren't enough questions of a particular category, all available
        questions of that category are included.
        
        Args:
            questions: A list of available questions to select from
            distribution: A dictionary mapping category names to desired counts.
                         Keys can be difficulty levels (easy, medium, hard) or
                         question types (multiple_choice, short_answer, essay).
        
        Returns:
            A list of selected questions matching the distribution as closely
            as possible
        
        Requirements: 8.4 - Question selection to match requested distribution
        
        Example:
            >>> assembler = QuestionPaperAssembler()
            >>> distribution = {"easy": 5, "medium": 3, "hard": 2}
            >>> selected = assembler.select_questions(questions, distribution)
        """
        if not questions:
            logger.debug("No questions provided for selection")
            return []
        
        if not distribution:
            logger.debug("No distribution specified, returning all questions")
            return list(questions)
        
        # Determine if distribution is by difficulty or by type
        distribution_type = self._detect_distribution_type(distribution)
        
        logger.debug(
            f"Selecting questions with distribution type: {distribution_type}, "
            f"distribution: {distribution}"
        )
        
        if distribution_type == "difficulty":
            return self._select_by_difficulty(questions, distribution)
        elif distribution_type == "type":
            return self._select_by_type(questions, distribution)
        else:
            # Mixed or unknown distribution - try both approaches
            logger.debug("Mixed distribution detected, attempting combined selection")
            return self._select_mixed(questions, distribution)
    
    def _detect_distribution_type(self, distribution: Dict[str, int]) -> str:
        """
        Detect whether the distribution is by difficulty, type, or mixed.
        
        Args:
            distribution: The distribution dictionary
        
        Returns:
            "difficulty", "type", or "mixed"
        """
        difficulty_keys = {"easy", "medium", "hard"}
        type_keys = {"multiple_choice", "short_answer", "essay"}
        
        dist_keys = set(k.lower() for k in distribution.keys())
        
        has_difficulty = bool(dist_keys & difficulty_keys)
        has_type = bool(dist_keys & type_keys)
        
        if has_difficulty and not has_type:
            return "difficulty"
        elif has_type and not has_difficulty:
            return "type"
        else:
            return "mixed"
    
    def _select_by_difficulty(
        self,
        questions: List[Question],
        distribution: Dict[str, int]
    ) -> List[Question]:
        """
        Select questions based on difficulty distribution.
        
        If there aren't enough questions of a particular difficulty,
        it will try to fill the gap from other difficulty levels.
        
        Args:
            questions: Available questions
            distribution: Mapping of difficulty level to count
        
        Returns:
            Selected questions matching the difficulty distribution
        """
        # Group questions by difficulty
        by_difficulty: Dict[DifficultyLevel, List[Question]] = {
            DifficultyLevel.EASY: [],
            DifficultyLevel.MEDIUM: [],
            DifficultyLevel.HARD: []
        }
        
        for question in questions:
            by_difficulty[question.difficulty].append(question)
        
        # Calculate total requested
        total_requested = sum(distribution.values())
        
        # Select from each difficulty level
        selected: List[Question] = []
        used_ids = set()
        
        for level in [DifficultyLevel.EASY, DifficultyLevel.MEDIUM, DifficultyLevel.HARD]:
            level_key = level.value.lower()
            requested_count = distribution.get(level_key, 0)
            
            available = [q for q in by_difficulty[level] if q.id not in used_ids]
            to_select = min(requested_count, len(available))
            
            if to_select > 0:
                for q in available[:to_select]:
                    selected.append(q)
                    used_ids.add(q.id)
                logger.debug(
                    f"Selected {to_select}/{requested_count} {level_key} questions "
                    f"(available: {len(available)})"
                )
        
        # If we haven't reached the target, fill from remaining questions
        if len(selected) < total_requested:
            remaining_needed = total_requested - len(selected)
            remaining_questions = [q for q in questions if q.id not in used_ids]
            
            for q in remaining_questions[:remaining_needed]:
                selected.append(q)
                used_ids.add(q.id)
            
            if remaining_questions:
                logger.debug(
                    f"Filled {min(remaining_needed, len(remaining_questions))} additional "
                    f"questions to reach target count"
                )
        
        logger.info(
            f"Selected {len(selected)} questions by difficulty distribution "
            f"(target: {total_requested})"
        )
        
        return selected
    
    def _select_by_type(
        self,
        questions: List[Question],
        distribution: Dict[str, int]
    ) -> List[Question]:
        """
        Select questions based on question type distribution.
        
        Args:
            questions: Available questions
            distribution: Mapping of question type to count
        
        Returns:
            Selected questions matching the type distribution
        """
        # Group questions by type
        by_type: Dict[QuestionType, List[Question]] = {
            QuestionType.MULTIPLE_CHOICE: [],
            QuestionType.SHORT_ANSWER: [],
            QuestionType.ESSAY: []
        }
        
        for question in questions:
            by_type[question.question_type].append(question)
        
        # Select from each question type
        selected: List[Question] = []
        
        for qtype in [QuestionType.MULTIPLE_CHOICE, QuestionType.SHORT_ANSWER, QuestionType.ESSAY]:
            type_key = qtype.value.lower()
            requested_count = distribution.get(type_key, 0)
            
            available = by_type[qtype]
            to_select = min(requested_count, len(available))
            
            if to_select > 0:
                selected.extend(available[:to_select])
                logger.debug(
                    f"Selected {to_select}/{requested_count} {type_key} questions "
                    f"(available: {len(available)})"
                )
        
        logger.info(
            f"Selected {len(selected)} questions by type distribution"
        )
        
        return selected
    
    def _select_mixed(
        self,
        questions: List[Question],
        distribution: Dict[str, int]
    ) -> List[Question]:
        """
        Select questions based on a mixed distribution (both difficulty and type).
        
        This handles cases where the distribution specifies both difficulty levels
        and question types.
        
        Args:
            questions: Available questions
            distribution: Mixed distribution dictionary
        
        Returns:
            Selected questions
        """
        # Separate difficulty and type distributions
        difficulty_dist: Dict[str, int] = {}
        type_dist: Dict[str, int] = {}
        
        difficulty_keys = {"easy", "medium", "hard"}
        type_keys = {"multiple_choice", "short_answer", "essay"}
        
        for key, count in distribution.items():
            key_lower = key.lower()
            if key_lower in difficulty_keys:
                difficulty_dist[key_lower] = count
            elif key_lower in type_keys:
                type_dist[key_lower] = count
        
        # If we have both, apply difficulty first, then type
        if difficulty_dist and type_dist:
            # First select by difficulty
            difficulty_selected = self._select_by_difficulty(questions, difficulty_dist)
            # Then filter by type from the difficulty-selected questions
            return self._select_by_type(difficulty_selected, type_dist)
        elif difficulty_dist:
            return self._select_by_difficulty(questions, difficulty_dist)
        elif type_dist:
            return self._select_by_type(questions, type_dist)
        else:
            # No valid distribution keys found
            logger.warning("No valid distribution keys found, returning all questions")
            return list(questions)

    def assemble(
        self,
        questions: List[Question],
        title: str = "Question Paper",
        organization_strategy: Union[OrganizationStrategy, str] = OrganizationStrategy.BY_DIFFICULTY,
        include_answer_key: bool = True
    ) -> 'QuestionPaper':
        """
        Assemble questions into a complete question paper.
        
        This method takes a list of questions and creates a structured
        QuestionPaper object with sections, metadata, and optional answer key.
        
        Args:
            questions: List of questions to include in the paper
            title: Title for the question paper
            organization_strategy: How to organize questions (by difficulty, type, or mixed)
            include_answer_key: Whether to include an answer key
        
        Returns:
            A complete QuestionPaper object
        
        Requirements: 8.3, 9.1, 9.2, 9.4
        """
        from src.models.question import QuestionPaper, QuestionSection, PaperMetadata, AnswerKey
        from datetime import datetime
        
        if not questions:
            # Return empty paper
            metadata = PaperMetadata(
                title=title,
                created_at=datetime.now(),
                total_questions=0,
                total_points=0
            )
            return QuestionPaper(
                title=title,
                metadata=metadata,
                sections=[],
                answer_key=AnswerKey() if include_answer_key else None
            )
        
        # Organize questions
        organized = self.organize_questions(questions, organization_strategy)
        
        # Convert strategy to enum if string
        if isinstance(organization_strategy, str):
            try:
                organization_strategy = OrganizationStrategy(organization_strategy)
            except ValueError:
                organization_strategy = OrganizationStrategy.BY_DIFFICULTY
        
        # Create sections based on organization strategy
        sections = self._create_sections(organized, organization_strategy)
        
        # Calculate totals
        total_questions = len(organized)
        total_points = sum(q.points for q in organized)
        
        # Create metadata
        metadata = PaperMetadata(
            title=title,
            created_at=datetime.now(),
            total_questions=total_questions,
            total_points=total_points,
            additional_info={
                "organization_strategy": organization_strategy.value,
                "difficulty_distribution": self._count_by_difficulty(organized),
                "type_distribution": self._count_by_type(organized)
            }
        )
        
        # Create answer key if requested
        answer_key = None
        if include_answer_key:
            answers = {}
            for q in organized:
                if q.answer_key:
                    answers[q.id] = q.answer_key
            answer_key = AnswerKey(answers=answers)
        
        return QuestionPaper(
            title=title,
            metadata=metadata,
            sections=sections,
            answer_key=answer_key
        )
    
    def _create_sections(
        self,
        questions: List[Question],
        strategy: OrganizationStrategy
    ) -> List['QuestionSection']:
        """
        Create sections based on organization strategy.
        
        Args:
            questions: Organized list of questions
            strategy: Organization strategy used
        
        Returns:
            List of QuestionSection objects
        """
        from src.models.question import QuestionSection
        
        if not questions:
            return []
        
        if strategy == OrganizationStrategy.BY_DIFFICULTY:
            return self._create_difficulty_sections(questions)
        elif strategy == OrganizationStrategy.BY_TYPE:
            return self._create_type_sections(questions)
        else:
            # MIXED or BY_TOPIC - single section
            return [QuestionSection(
                title="Questions",
                instructions="Answer all questions.",
                questions=questions
            )]
    
    def _create_difficulty_sections(
        self,
        questions: List[Question]
    ) -> List['QuestionSection']:
        """Create sections grouped by difficulty level."""
        from src.models.question import QuestionSection
        
        sections = []
        
        # Group by difficulty
        easy = [q for q in questions if q.difficulty == DifficultyLevel.EASY]
        medium = [q for q in questions if q.difficulty == DifficultyLevel.MEDIUM]
        hard = [q for q in questions if q.difficulty == DifficultyLevel.HARD]
        
        if easy:
            sections.append(QuestionSection(
                title="Section A: Easy Questions",
                instructions="Answer the following basic questions.",
                questions=easy
            ))
        
        if medium:
            sections.append(QuestionSection(
                title="Section B: Medium Questions",
                instructions="Answer the following intermediate questions.",
                questions=medium
            ))
        
        if hard:
            sections.append(QuestionSection(
                title="Section C: Hard Questions",
                instructions="Answer the following advanced questions.",
                questions=hard
            ))
        
        return sections
    
    def _create_type_sections(
        self,
        questions: List[Question]
    ) -> List['QuestionSection']:
        """Create sections grouped by question type."""
        from src.models.question import QuestionSection
        
        sections = []
        
        # Group by type
        mcq = [q for q in questions if q.question_type == QuestionType.MULTIPLE_CHOICE]
        short = [q for q in questions if q.question_type == QuestionType.SHORT_ANSWER]
        essay = [q for q in questions if q.question_type == QuestionType.ESSAY]
        
        if mcq:
            sections.append(QuestionSection(
                title="Section A: Multiple Choice Questions",
                instructions="Choose the best answer for each question.",
                questions=mcq
            ))
        
        if short:
            sections.append(QuestionSection(
                title="Section B: Short Answer Questions",
                instructions="Provide brief answers to the following questions.",
                questions=short
            ))
        
        if essay:
            sections.append(QuestionSection(
                title="Section C: Essay Questions",
                instructions="Write detailed responses to the following questions.",
                questions=essay
            ))
        
        return sections
    
    def _count_by_difficulty(self, questions: List[Question]) -> Dict[str, int]:
        """Count questions by difficulty level."""
        return {
            "easy": sum(1 for q in questions if q.difficulty == DifficultyLevel.EASY),
            "medium": sum(1 for q in questions if q.difficulty == DifficultyLevel.MEDIUM),
            "hard": sum(1 for q in questions if q.difficulty == DifficultyLevel.HARD)
        }
    
    def _count_by_type(self, questions: List[Question]) -> Dict[str, int]:
        """Count questions by type."""
        return {
            "multiple_choice": sum(1 for q in questions if q.question_type == QuestionType.MULTIPLE_CHOICE),
            "short_answer": sum(1 for q in questions if q.question_type == QuestionType.SHORT_ANSWER),
            "essay": sum(1 for q in questions if q.question_type == QuestionType.ESSAY)
        }
    
    def format_output(
        self,
        paper: 'QuestionPaper',
        output_format: Union[OutputFormat, str] = OutputFormat.TEXT
    ) -> str:
        """
        Format a question paper for output.
        
        This method converts a QuestionPaper object into a formatted string
        in the specified format (text or JSON for MVP).
        
        Args:
            paper: The QuestionPaper to format
            output_format: The output format (TEXT or JSON)
        
        Returns:
            Formatted string representation of the question paper
        
        Requirements: 9.1, 9.2, 9.3, 9.4
        """
        from src.models.enums import OutputFormat
        
        # Convert string to enum if necessary
        if isinstance(output_format, str):
            try:
                output_format = OutputFormat(output_format)
            except ValueError:
                logger.warning(f"Unknown format '{output_format}', defaulting to TEXT")
                output_format = OutputFormat.TEXT
        
        if output_format == OutputFormat.JSON:
            return self._format_as_json(paper)
        else:
            return self._format_as_text(paper)
    
    def _format_as_text(self, paper: 'QuestionPaper') -> str:
        """
        Format question paper as plain text.
        
        Args:
            paper: The QuestionPaper to format
        
        Returns:
            Plain text representation
        """
        lines = []
        
        # Title
        lines.append("=" * 60)
        lines.append(paper.title.center(60))
        lines.append("=" * 60)
        lines.append("")
        
        # Metadata
        lines.append(f"Total Questions: {paper.metadata.total_questions}")
        lines.append(f"Total Points: {paper.metadata.total_points}")
        lines.append(f"Date: {paper.metadata.created_at.strftime('%Y-%m-%d')}")
        lines.append("")
        lines.append("-" * 60)
        lines.append("")
        
        # Questions by section
        question_number = 1
        for section in paper.sections:
            lines.append(section.title)
            lines.append("-" * len(section.title))
            if section.instructions:
                lines.append(f"Instructions: {section.instructions}")
            lines.append("")
            
            for question in section.questions:
                lines.append(f"{question_number}. {question.text}")
                lines.append(f"   [Difficulty: {question.difficulty.value}, Points: {question.points}]")
                
                # Add options for MCQ
                if question.question_type == QuestionType.MULTIPLE_CHOICE and question.options:
                    for i, option in enumerate(question.options):
                        option_letter = chr(65 + i)  # A, B, C, D...
                        lines.append(f"   {option_letter}) {option}")
                
                lines.append("")
                question_number += 1
            
            lines.append("")
        
        # Answer key (separate section)
        if paper.answer_key and paper.answer_key.answers:
            lines.append("=" * 60)
            lines.append("ANSWER KEY".center(60))
            lines.append("=" * 60)
            lines.append("")
            
            question_number = 1
            for section in paper.sections:
                for question in section.questions:
                    answer = paper.answer_key.answers.get(question.id, "N/A")
                    # Format answer with proper line breaks for readability
                    lines.append(f"Q{question_number}.")
                    # Split long answers into multiple lines
                    if len(answer) > 80:
                        # Wrap text at ~80 characters
                        words = answer.split()
                        current_line = "   "
                        for word in words:
                            if len(current_line) + len(word) + 1 > 80:
                                lines.append(current_line)
                                current_line = "   " + word
                            else:
                                current_line += " " + word if current_line.strip() else "   " + word
                        if current_line.strip():
                            lines.append(current_line)
                    else:
                        lines.append(f"   {answer}")
                    lines.append("")
                    question_number += 1
            
            lines.append("")
        
        return "\n".join(lines)
    
    def _format_as_json(self, paper: 'QuestionPaper') -> str:
        """
        Format question paper as JSON.
        
        Args:
            paper: The QuestionPaper to format
        
        Returns:
            JSON string representation
        """
        import json
        
        # Build JSON structure
        output = {
            "title": paper.title,
            "metadata": {
                "total_questions": paper.metadata.total_questions,
                "total_points": paper.metadata.total_points,
                "created_at": paper.metadata.created_at.isoformat(),
                "additional_info": paper.metadata.additional_info
            },
            "sections": []
        }
        
        question_number = 1
        for section in paper.sections:
            section_data = {
                "title": section.title,
                "instructions": section.instructions,
                "questions": []
            }
            
            for question in section.questions:
                q_data = {
                    "number": question_number,
                    "id": question.id,
                    "text": question.text,
                    "type": question.question_type.value,
                    "difficulty": question.difficulty.value,
                    "points": question.points
                }
                
                if question.options:
                    q_data["options"] = question.options
                
                section_data["questions"].append(q_data)
                question_number += 1
            
            output["sections"].append(section_data)
        
        # Add answer key separately
        if paper.answer_key and paper.answer_key.answers:
            output["answer_key"] = {}
            question_number = 1
            for section in paper.sections:
                for question in section.questions:
                    answer = paper.answer_key.answers.get(question.id)
                    if answer:
                        output["answer_key"][str(question_number)] = answer
                    question_number += 1
        
        return json.dumps(output, indent=2)
