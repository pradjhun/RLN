"""Unit tests for QuestionPaperAssembler.

Tests for the QuestionPaperAssembler class that aggregates questions from
multiple sources and deduplicates them.

Requirements: 8.1, 8.2
"""

import pytest
import uuid

from src.processing.question_paper_assembler import QuestionPaperAssembler
from src.models.question import Question
from src.models.concept import Concept
from src.models.enums import QuestionType, DifficultyLevel, ConceptType


class TestQuestionPaperAssemblerInit:
    """Tests for QuestionPaperAssembler initialization."""
    
    def test_init_creates_instance(self):
        """Test that QuestionPaperAssembler can be instantiated."""
        assembler = QuestionPaperAssembler()
        assert assembler is not None
    
    def test_init_multiple_instances_independent(self):
        """Test that multiple instances are independent."""
        assembler1 = QuestionPaperAssembler()
        assembler2 = QuestionPaperAssembler()
        assert assembler1 is not assembler2


class TestAggregateQuestions:
    """Tests for aggregate_questions method."""
    
    @pytest.fixture
    def assembler(self):
        """Create a QuestionPaperAssembler instance."""
        return QuestionPaperAssembler()
    
    @pytest.fixture
    def sample_concept(self):
        """Create a sample concept for testing."""
        return Concept(
            text="Photosynthesis is the process of converting light to energy",
            relevance_score=0.9,
            concept_type=ConceptType.PROCESS,
            context="Biology chapter on plant processes",
            source_chunk_id="chunk-1"
        )
    
    def create_question(
        self,
        text: str,
        question_type: QuestionType = QuestionType.MULTIPLE_CHOICE,
        difficulty: DifficultyLevel = DifficultyLevel.MEDIUM,
        concept: Concept = None
    ) -> Question:
        """Helper to create a question for testing."""
        return Question(
            id=str(uuid.uuid4()),
            text=text,
            question_type=question_type,
            difficulty=difficulty,
            source_concept=concept,
            options=["A", "B", "C", "D"] if question_type == QuestionType.MULTIPLE_CHOICE else None,
            answer_key="A" if question_type == QuestionType.MULTIPLE_CHOICE else "Sample answer"
        )
    
    def test_aggregate_empty_list(self, assembler):
        """Test aggregation with empty list returns empty list."""
        result = assembler.aggregate_questions([])
        assert result == []
    
    def test_aggregate_single_list(self, assembler, sample_concept):
        """Test aggregation with a single list of questions."""
        questions = [
            self.create_question("What is photosynthesis?", concept=sample_concept),
            self.create_question("Where does photosynthesis occur?", concept=sample_concept)
        ]
        
        result = assembler.aggregate_questions([questions])
        
        assert len(result) == 2
        assert result[0].text == "What is photosynthesis?"
        assert result[1].text == "Where does photosynthesis occur?"
    
    def test_aggregate_multiple_lists(self, assembler, sample_concept):
        """Test aggregation with multiple lists of questions."""
        list1 = [
            self.create_question("Question 1", concept=sample_concept),
            self.create_question("Question 2", concept=sample_concept)
        ]
        list2 = [
            self.create_question("Question 3", concept=sample_concept),
            self.create_question("Question 4", concept=sample_concept)
        ]
        list3 = [
            self.create_question("Question 5", concept=sample_concept)
        ]
        
        result = assembler.aggregate_questions([list1, list2, list3])
        
        assert len(result) == 5
        assert result[0].text == "Question 1"
        assert result[1].text == "Question 2"
        assert result[2].text == "Question 3"
        assert result[3].text == "Question 4"
        assert result[4].text == "Question 5"
    
    def test_aggregate_preserves_order(self, assembler, sample_concept):
        """Test that aggregation preserves order within and across lists."""
        list1 = [
            self.create_question("First", concept=sample_concept),
            self.create_question("Second", concept=sample_concept)
        ]
        list2 = [
            self.create_question("Third", concept=sample_concept),
            self.create_question("Fourth", concept=sample_concept)
        ]
        
        result = assembler.aggregate_questions([list1, list2])
        
        texts = [q.text for q in result]
        assert texts == ["First", "Second", "Third", "Fourth"]
    
    def test_aggregate_with_empty_inner_lists(self, assembler, sample_concept):
        """Test aggregation handles empty inner lists."""
        list1 = [self.create_question("Question 1", concept=sample_concept)]
        list2 = []  # Empty list
        list3 = [self.create_question("Question 2", concept=sample_concept)]
        
        result = assembler.aggregate_questions([list1, list2, list3])
        
        assert len(result) == 2
        assert result[0].text == "Question 1"
        assert result[1].text == "Question 2"
    
    def test_aggregate_all_empty_inner_lists(self, assembler):
        """Test aggregation with all empty inner lists."""
        result = assembler.aggregate_questions([[], [], []])
        assert result == []
    
    def test_aggregate_preserves_question_attributes(self, assembler, sample_concept):
        """Test that aggregation preserves all question attributes."""
        original = Question(
            id="test-id-123",
            text="What is the answer?",
            question_type=QuestionType.SHORT_ANSWER,
            difficulty=DifficultyLevel.HARD,
            source_concept=sample_concept,
            options=None,
            answer_key="The answer is 42",
            points=5
        )
        
        result = assembler.aggregate_questions([[original]])
        
        assert len(result) == 1
        aggregated = result[0]
        assert aggregated.id == "test-id-123"
        assert aggregated.text == "What is the answer?"
        assert aggregated.question_type == QuestionType.SHORT_ANSWER
        assert aggregated.difficulty == DifficultyLevel.HARD
        assert aggregated.source_concept == sample_concept
        assert aggregated.answer_key == "The answer is 42"
        assert aggregated.points == 5
    
    def test_aggregate_mixed_question_types(self, assembler, sample_concept):
        """Test aggregation with different question types."""
        mcq = self.create_question(
            "MCQ Question",
            question_type=QuestionType.MULTIPLE_CHOICE,
            concept=sample_concept
        )
        short = self.create_question(
            "Short Answer Question",
            question_type=QuestionType.SHORT_ANSWER,
            concept=sample_concept
        )
        essay = self.create_question(
            "Essay Question",
            question_type=QuestionType.ESSAY,
            concept=sample_concept
        )
        
        result = assembler.aggregate_questions([[mcq], [short], [essay]])
        
        assert len(result) == 3
        types = [q.question_type for q in result]
        assert QuestionType.MULTIPLE_CHOICE in types
        assert QuestionType.SHORT_ANSWER in types
        assert QuestionType.ESSAY in types
    
    def test_aggregate_mixed_difficulty_levels(self, assembler, sample_concept):
        """Test aggregation with different difficulty levels."""
        easy = self.create_question(
            "Easy Question",
            difficulty=DifficultyLevel.EASY,
            concept=sample_concept
        )
        medium = self.create_question(
            "Medium Question",
            difficulty=DifficultyLevel.MEDIUM,
            concept=sample_concept
        )
        hard = self.create_question(
            "Hard Question",
            difficulty=DifficultyLevel.HARD,
            concept=sample_concept
        )
        
        result = assembler.aggregate_questions([[easy, medium], [hard]])
        
        assert len(result) == 3
        difficulties = [q.difficulty for q in result]
        assert DifficultyLevel.EASY in difficulties
        assert DifficultyLevel.MEDIUM in difficulties
        assert DifficultyLevel.HARD in difficulties


class TestDeduplicateQuestions:
    """Tests for deduplicate_questions method."""
    
    @pytest.fixture
    def assembler(self):
        """Create a QuestionPaperAssembler instance."""
        return QuestionPaperAssembler()
    
    @pytest.fixture
    def sample_concept(self):
        """Create a sample concept for testing."""
        return Concept(
            text="Test concept",
            relevance_score=0.8,
            concept_type=ConceptType.TERM,
            context="Test context",
            source_chunk_id="chunk-1"
        )
    
    def create_question(
        self,
        text: str,
        question_id: str = None,
        question_type: QuestionType = QuestionType.MULTIPLE_CHOICE,
        difficulty: DifficultyLevel = DifficultyLevel.MEDIUM,
        concept: Concept = None
    ) -> Question:
        """Helper to create a question for testing."""
        return Question(
            id=question_id or str(uuid.uuid4()),
            text=text,
            question_type=question_type,
            difficulty=difficulty,
            source_concept=concept,
            options=["A", "B", "C", "D"] if question_type == QuestionType.MULTIPLE_CHOICE else None,
            answer_key="A" if question_type == QuestionType.MULTIPLE_CHOICE else "Sample answer"
        )
    
    def test_deduplicate_empty_list(self, assembler):
        """Test deduplication with empty list returns empty list."""
        result = assembler.deduplicate_questions([])
        assert result == []
    
    def test_deduplicate_no_duplicates(self, assembler, sample_concept):
        """Test deduplication with no duplicates returns all questions."""
        questions = [
            self.create_question("Question 1", concept=sample_concept),
            self.create_question("Question 2", concept=sample_concept),
            self.create_question("Question 3", concept=sample_concept)
        ]
        
        result = assembler.deduplicate_questions(questions)
        
        assert len(result) == 3
    
    def test_deduplicate_exact_duplicates(self, assembler, sample_concept):
        """Test deduplication removes exact duplicate texts."""
        questions = [
            self.create_question("What is X?", question_id="q1", concept=sample_concept),
            self.create_question("What is X?", question_id="q2", concept=sample_concept),
            self.create_question("What is Y?", question_id="q3", concept=sample_concept)
        ]
        
        result = assembler.deduplicate_questions(questions)
        
        assert len(result) == 2
        texts = [q.text for q in result]
        assert "What is X?" in texts
        assert "What is Y?" in texts
    
    def test_deduplicate_keeps_first_occurrence(self, assembler, sample_concept):
        """Test that deduplication keeps the first occurrence of duplicates."""
        questions = [
            self.create_question("Duplicate", question_id="first", concept=sample_concept),
            self.create_question("Duplicate", question_id="second", concept=sample_concept),
            self.create_question("Duplicate", question_id="third", concept=sample_concept)
        ]
        
        result = assembler.deduplicate_questions(questions)
        
        assert len(result) == 1
        assert result[0].id == "first"
    
    def test_deduplicate_case_insensitive(self, assembler, sample_concept):
        """Test that deduplication is case-insensitive."""
        questions = [
            self.create_question("What is photosynthesis?", question_id="q1", concept=sample_concept),
            self.create_question("WHAT IS PHOTOSYNTHESIS?", question_id="q2", concept=sample_concept),
            self.create_question("what is photosynthesis?", question_id="q3", concept=sample_concept)
        ]
        
        result = assembler.deduplicate_questions(questions)
        
        assert len(result) == 1
        assert result[0].id == "q1"
    
    def test_deduplicate_whitespace_normalized(self, assembler, sample_concept):
        """Test that deduplication normalizes whitespace."""
        questions = [
            self.create_question("What is X?", question_id="q1", concept=sample_concept),
            self.create_question("  What is X?  ", question_id="q2", concept=sample_concept),
            self.create_question("What is X?", question_id="q3", concept=sample_concept)
        ]
        
        result = assembler.deduplicate_questions(questions)
        
        assert len(result) == 1
    
    def test_deduplicate_preserves_order(self, assembler, sample_concept):
        """Test that deduplication preserves order of first occurrences."""
        questions = [
            self.create_question("First unique", concept=sample_concept),
            self.create_question("Second unique", concept=sample_concept),
            self.create_question("First unique", concept=sample_concept),  # duplicate
            self.create_question("Third unique", concept=sample_concept),
            self.create_question("Second unique", concept=sample_concept)  # duplicate
        ]
        
        result = assembler.deduplicate_questions(questions)
        
        assert len(result) == 3
        texts = [q.text for q in result]
        assert texts == ["First unique", "Second unique", "Third unique"]
    
    def test_deduplicate_single_question(self, assembler, sample_concept):
        """Test deduplication with a single question."""
        questions = [self.create_question("Only question", concept=sample_concept)]
        
        result = assembler.deduplicate_questions(questions)
        
        assert len(result) == 1
        assert result[0].text == "Only question"
    
    def test_deduplicate_all_duplicates(self, assembler, sample_concept):
        """Test deduplication when all questions are duplicates."""
        questions = [
            self.create_question("Same question", question_id="q1", concept=sample_concept),
            self.create_question("Same question", question_id="q2", concept=sample_concept),
            self.create_question("Same question", question_id="q3", concept=sample_concept)
        ]
        
        result = assembler.deduplicate_questions(questions)
        
        assert len(result) == 1
        assert result[0].id == "q1"
    
    def test_deduplicate_preserves_question_attributes(self, assembler, sample_concept):
        """Test that deduplication preserves all question attributes."""
        original = Question(
            id="original-id",
            text="Unique question",
            question_type=QuestionType.ESSAY,
            difficulty=DifficultyLevel.HARD,
            source_concept=sample_concept,
            options=None,
            answer_key="Detailed answer",
            points=10
        )
        
        result = assembler.deduplicate_questions([original])
        
        assert len(result) == 1
        deduplicated = result[0]
        assert deduplicated.id == "original-id"
        assert deduplicated.text == "Unique question"
        assert deduplicated.question_type == QuestionType.ESSAY
        assert deduplicated.difficulty == DifficultyLevel.HARD
        assert deduplicated.answer_key == "Detailed answer"
        assert deduplicated.points == 10
    
    def test_deduplicate_different_types_same_text(self, assembler, sample_concept):
        """Test that questions with same text but different types are still deduplicated."""
        questions = [
            self.create_question(
                "What is X?",
                question_type=QuestionType.MULTIPLE_CHOICE,
                question_id="mcq",
                concept=sample_concept
            ),
            self.create_question(
                "What is X?",
                question_type=QuestionType.SHORT_ANSWER,
                question_id="short",
                concept=sample_concept
            )
        ]
        
        result = assembler.deduplicate_questions(questions)
        
        # Same text = duplicate, even if different type
        assert len(result) == 1
        assert result[0].id == "mcq"
    
    def test_deduplicate_different_difficulty_same_text(self, assembler, sample_concept):
        """Test that questions with same text but different difficulty are deduplicated."""
        questions = [
            self.create_question(
                "What is X?",
                difficulty=DifficultyLevel.EASY,
                question_id="easy",
                concept=sample_concept
            ),
            self.create_question(
                "What is X?",
                difficulty=DifficultyLevel.HARD,
                question_id="hard",
                concept=sample_concept
            )
        ]
        
        result = assembler.deduplicate_questions(questions)
        
        # Same text = duplicate, even if different difficulty
        assert len(result) == 1
        assert result[0].id == "easy"


class TestAggregateAndDeduplicate:
    """Tests for aggregate_and_deduplicate convenience method."""
    
    @pytest.fixture
    def assembler(self):
        """Create a QuestionPaperAssembler instance."""
        return QuestionPaperAssembler()
    
    @pytest.fixture
    def sample_concept(self):
        """Create a sample concept for testing."""
        return Concept(
            text="Test concept",
            relevance_score=0.8,
            concept_type=ConceptType.TERM,
            context="Test context",
            source_chunk_id="chunk-1"
        )
    
    def create_question(
        self,
        text: str,
        question_id: str = None,
        concept: Concept = None
    ) -> Question:
        """Helper to create a question for testing."""
        return Question(
            id=question_id or str(uuid.uuid4()),
            text=text,
            question_type=QuestionType.MULTIPLE_CHOICE,
            difficulty=DifficultyLevel.MEDIUM,
            source_concept=concept,
            options=["A", "B", "C", "D"],
            answer_key="A"
        )
    
    def test_aggregate_and_deduplicate_empty(self, assembler):
        """Test with empty input."""
        result = assembler.aggregate_and_deduplicate([])
        assert result == []
    
    def test_aggregate_and_deduplicate_no_duplicates(self, assembler, sample_concept):
        """Test with no duplicates across lists."""
        list1 = [
            self.create_question("Question 1", concept=sample_concept),
            self.create_question("Question 2", concept=sample_concept)
        ]
        list2 = [
            self.create_question("Question 3", concept=sample_concept),
            self.create_question("Question 4", concept=sample_concept)
        ]
        
        result = assembler.aggregate_and_deduplicate([list1, list2])
        
        assert len(result) == 4
    
    def test_aggregate_and_deduplicate_with_duplicates(self, assembler, sample_concept):
        """Test with duplicates across lists."""
        list1 = [
            self.create_question("Question A", question_id="a1", concept=sample_concept),
            self.create_question("Question B", question_id="b1", concept=sample_concept)
        ]
        list2 = [
            self.create_question("Question A", question_id="a2", concept=sample_concept),  # duplicate
            self.create_question("Question C", question_id="c1", concept=sample_concept)
        ]
        list3 = [
            self.create_question("Question B", question_id="b2", concept=sample_concept),  # duplicate
            self.create_question("Question D", question_id="d1", concept=sample_concept)
        ]
        
        result = assembler.aggregate_and_deduplicate([list1, list2, list3])
        
        assert len(result) == 4
        texts = [q.text for q in result]
        assert "Question A" in texts
        assert "Question B" in texts
        assert "Question C" in texts
        assert "Question D" in texts
        
        # Verify first occurrences are kept
        ids = [q.id for q in result]
        assert "a1" in ids
        assert "b1" in ids
        assert "a2" not in ids
        assert "b2" not in ids
    
    def test_aggregate_and_deduplicate_preserves_order(self, assembler, sample_concept):
        """Test that order is preserved after aggregation and deduplication."""
        list1 = [
            self.create_question("First", concept=sample_concept),
            self.create_question("Second", concept=sample_concept)
        ]
        list2 = [
            self.create_question("Third", concept=sample_concept),
            self.create_question("First", concept=sample_concept)  # duplicate
        ]
        
        result = assembler.aggregate_and_deduplicate([list1, list2])
        
        texts = [q.text for q in result]
        assert texts == ["First", "Second", "Third"]
