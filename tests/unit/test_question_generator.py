"""Unit tests for QuestionGenerator.

Tests for the QuestionGenerator class that generates questions from concepts
using AWS Bedrock Claude 3.5 Sonnet.

Requirements: 7.1, 7.2, 7.3, 7.4
"""

import json
import pytest
from unittest.mock import Mock, patch, MagicMock

from src.processing.question_generator import QuestionGenerator, QuestionGeneratorPrompts
from src.models.concept import Concept
from src.models.question import Question
from src.models.enums import QuestionType, DifficultyLevel, ConceptType
from src.utils.bedrock_client import (
    BedrockClient,
    BedrockError,
    BedrockThrottlingError,
    BedrockValidationError,
)


class TestQuestionGeneratorInit:
    """Tests for QuestionGenerator initialization."""
    
    def test_init_default_client(self):
        """Test initialization with default BedrockClient."""
        with patch('src.utils.bedrock_client.BedrockClient') as mock_client:
            mock_client.return_value = Mock()
            generator = QuestionGenerator()
            
            assert generator.bedrock_client is not None
            assert generator.temperature == QuestionGenerator.DEFAULT_TEMPERATURE
            assert generator.max_tokens == QuestionGenerator.DEFAULT_MAX_TOKENS
    
    def test_init_custom_client(self):
        """Test initialization with custom BedrockClient."""
        mock_client = Mock(spec=BedrockClient)
        generator = QuestionGenerator(bedrock_client=mock_client)
        
        assert generator.bedrock_client is mock_client
    
    def test_init_custom_parameters(self):
        """Test initialization with custom parameters."""
        mock_client = Mock(spec=BedrockClient)
        generator = QuestionGenerator(
            bedrock_client=mock_client,
            temperature=0.8,
            max_tokens=2048
        )
        
        assert generator.temperature == 0.8
        assert generator.max_tokens == 2048
    
    def test_default_temperature_is_0_7(self):
        """Test that default temperature is 0.7 for creative generation."""
        assert QuestionGenerator.DEFAULT_TEMPERATURE == 0.7


class TestGenerateQuestion:
    """Tests for generate_question method."""
    
    @pytest.fixture
    def mock_bedrock_client(self):
        """Create a mock BedrockClient."""
        return Mock(spec=BedrockClient)
    
    @pytest.fixture
    def sample_concept(self):
        """Create a sample concept for testing."""
        return Concept(
            text="Photosynthesis is the process by which plants convert light energy into chemical energy",
            relevance_score=0.95,
            concept_type=ConceptType.PROCESS,
            context="Core biological process for energy conversion in plants",
            source_chunk_id="chunk-123"
        )
    
    @pytest.fixture
    def mcq_response(self):
        """Sample MCQ response from Claude."""
        return json.dumps({
            "question_text": "What is photosynthesis?",
            "options": {
                "A": "The process by which plants convert light energy into chemical energy",
                "B": "The process by which animals digest food",
                "C": "The process by which water evaporates from leaves",
                "D": "The process by which plants absorb minerals from soil"
            },
            "correct_answer": "A",
            "explanation": "Photosynthesis is the process of converting light energy to chemical energy."
        })
    
    @pytest.fixture
    def short_answer_response(self):
        """Sample short answer response from Claude."""
        return json.dumps({
            "question_text": "Explain the primary function of photosynthesis in plants.",
            "answer": "Photosynthesis converts light energy into chemical energy stored in glucose.",
            "key_points": ["light energy conversion", "chemical energy", "glucose production"],
            "explanation": "A complete answer should mention energy conversion."
        })
    
    @pytest.fixture
    def essay_response(self):
        """Sample essay response from Claude."""
        return json.dumps({
            "question_text": "Analyze the importance of photosynthesis in the global ecosystem.",
            "answer": "Photosynthesis is fundamental to life on Earth...",
            "rubric": {
                "excellent": "Comprehensive analysis with multiple examples",
                "good": "Good analysis with some examples",
                "satisfactory": "Basic understanding shown",
                "needs_improvement": "Incomplete or inaccurate"
            },
            "key_points": ["oxygen production", "food chain", "carbon cycle"],
            "explanation": "Tests understanding of ecological importance."
        })
    
    def test_generate_mcq_success(
        self, mock_bedrock_client, sample_concept, mcq_response
    ):
        """Test successful MCQ generation."""
        mock_bedrock_client.invoke_with_text.return_value = mcq_response
        
        generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
        question = generator.generate_question(
            concept=sample_concept,
            question_type=QuestionType.MULTIPLE_CHOICE,
            difficulty=DifficultyLevel.EASY
        )
        
        assert question is not None
        assert isinstance(question, Question)
        assert question.text == "What is photosynthesis?"
        assert question.question_type == QuestionType.MULTIPLE_CHOICE
        assert question.difficulty == DifficultyLevel.EASY
        assert question.options is not None
        assert len(question.options) == 4
        assert question.answer_key is not None
        assert question.source_concept == sample_concept
    
    def test_generate_short_answer_success(
        self, mock_bedrock_client, sample_concept, short_answer_response
    ):
        """Test successful short answer generation."""
        mock_bedrock_client.invoke_with_text.return_value = short_answer_response
        
        generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
        question = generator.generate_question(
            concept=sample_concept,
            question_type=QuestionType.SHORT_ANSWER,
            difficulty=DifficultyLevel.MEDIUM
        )
        
        assert question is not None
        assert question.question_type == QuestionType.SHORT_ANSWER
        assert question.difficulty == DifficultyLevel.MEDIUM
        assert "photosynthesis" in question.text.lower()
        assert question.answer_key is not None
        assert question.options is None
    
    def test_generate_essay_success(
        self, mock_bedrock_client, sample_concept, essay_response
    ):
        """Test successful essay question generation."""
        mock_bedrock_client.invoke_with_text.return_value = essay_response
        
        generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
        question = generator.generate_question(
            concept=sample_concept,
            question_type=QuestionType.ESSAY,
            difficulty=DifficultyLevel.HARD
        )
        
        assert question is not None
        assert question.question_type == QuestionType.ESSAY
        assert question.difficulty == DifficultyLevel.HARD
        assert question.answer_key is not None
        assert question.options is None
    
    def test_generate_question_bedrock_error(
        self, mock_bedrock_client, sample_concept
    ):
        """Test graceful handling of BedrockError."""
        mock_bedrock_client.invoke_with_text.side_effect = BedrockError("API error")
        
        generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
        question = generator.generate_question(
            concept=sample_concept,
            question_type=QuestionType.MULTIPLE_CHOICE,
            difficulty=DifficultyLevel.EASY
        )
        
        assert question is None
    
    def test_generate_question_throttling_error(
        self, mock_bedrock_client, sample_concept
    ):
        """Test graceful handling of BedrockThrottlingError."""
        mock_bedrock_client.invoke_with_text.side_effect = BedrockThrottlingError(
            "Rate limit exceeded"
        )
        
        generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
        question = generator.generate_question(
            concept=sample_concept,
            question_type=QuestionType.MULTIPLE_CHOICE,
            difficulty=DifficultyLevel.EASY
        )
        
        assert question is None
    
    def test_generate_question_validation_error(
        self, mock_bedrock_client, sample_concept
    ):
        """Test graceful handling of BedrockValidationError."""
        mock_bedrock_client.invoke_with_text.side_effect = BedrockValidationError(
            "Invalid input"
        )
        
        generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
        question = generator.generate_question(
            concept=sample_concept,
            question_type=QuestionType.MULTIPLE_CHOICE,
            difficulty=DifficultyLevel.EASY
        )
        
        assert question is None
    
    def test_generate_question_uses_correct_temperature(
        self, mock_bedrock_client, sample_concept, mcq_response
    ):
        """Test that temperature=0.7 is used for creative generation."""
        mock_bedrock_client.invoke_with_text.return_value = mcq_response
        
        generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
        generator.generate_question(
            concept=sample_concept,
            question_type=QuestionType.MULTIPLE_CHOICE,
            difficulty=DifficultyLevel.EASY
        )
        
        # Verify invoke_with_text was called with temperature=0.7
        call_kwargs = mock_bedrock_client.invoke_with_text.call_args.kwargs
        assert call_kwargs.get("temperature") == 0.7
    
    def test_generate_question_custom_temperature(
        self, mock_bedrock_client, sample_concept, mcq_response
    ):
        """Test that custom temperature is used when specified."""
        mock_bedrock_client.invoke_with_text.return_value = mcq_response
        
        generator = QuestionGenerator(
            bedrock_client=mock_bedrock_client,
            temperature=0.9
        )
        generator.generate_question(
            concept=sample_concept,
            question_type=QuestionType.MULTIPLE_CHOICE,
            difficulty=DifficultyLevel.EASY
        )
        
        call_kwargs = mock_bedrock_client.invoke_with_text.call_args.kwargs
        assert call_kwargs.get("temperature") == 0.9


class TestGenerateQuestions:
    """Tests for generate_questions method (batch generation)."""
    
    @pytest.fixture
    def mock_bedrock_client(self):
        """Create a mock BedrockClient."""
        return Mock(spec=BedrockClient)
    
    @pytest.fixture
    def sample_concepts(self):
        """Create sample concepts for batch testing."""
        return [
            Concept(
                text="Photosynthesis converts light to chemical energy",
                relevance_score=0.95,
                concept_type=ConceptType.PROCESS,
                context="Energy conversion in plants",
                source_chunk_id="chunk-1"
            ),
            Concept(
                text="Chloroplasts are the site of photosynthesis",
                relevance_score=0.90,
                concept_type=ConceptType.TERM,
                context="Cellular organelles",
                source_chunk_id="chunk-2"
            ),
            Concept(
                text="ATP is the energy currency of cells",
                relevance_score=0.85,
                concept_type=ConceptType.DEFINITION,
                context="Cellular energy",
                source_chunk_id="chunk-3"
            )
        ]
    
    def test_generate_questions_success(
        self, mock_bedrock_client, sample_concepts
    ):
        """Test successful batch question generation."""
        # Return different questions for each call
        responses = [
            json.dumps({
                "question_text": f"Question {i+1}?",
                "options": {"A": "A", "B": "B", "C": "C", "D": "D"},
                "correct_answer": "A",
                "explanation": "Explanation"
            })
            for i in range(3)
        ]
        mock_bedrock_client.invoke_with_text.side_effect = responses
        
        generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
        questions = generator.generate_questions(
            concepts=sample_concepts,
            question_type=QuestionType.MULTIPLE_CHOICE,
            difficulty=DifficultyLevel.MEDIUM,
            count=3
        )
        
        assert len(questions) == 3
        assert all(isinstance(q, Question) for q in questions)
        assert all(q.question_type == QuestionType.MULTIPLE_CHOICE for q in questions)
        assert all(q.difficulty == DifficultyLevel.MEDIUM for q in questions)
    
    def test_generate_questions_empty_concepts(self, mock_bedrock_client):
        """Test that empty concepts list returns empty list."""
        generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
        questions = generator.generate_questions(
            concepts=[],
            question_type=QuestionType.MULTIPLE_CHOICE,
            difficulty=DifficultyLevel.EASY,
            count=5
        )
        
        assert questions == []
        mock_bedrock_client.invoke_with_text.assert_not_called()
    
    def test_generate_questions_zero_count(
        self, mock_bedrock_client, sample_concepts
    ):
        """Test that count=0 returns empty list."""
        generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
        questions = generator.generate_questions(
            concepts=sample_concepts,
            question_type=QuestionType.MULTIPLE_CHOICE,
            difficulty=DifficultyLevel.EASY,
            count=0
        )
        
        assert questions == []
        mock_bedrock_client.invoke_with_text.assert_not_called()
    
    def test_generate_questions_negative_count(
        self, mock_bedrock_client, sample_concepts
    ):
        """Test that negative count returns empty list."""
        generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
        questions = generator.generate_questions(
            concepts=sample_concepts,
            question_type=QuestionType.MULTIPLE_CHOICE,
            difficulty=DifficultyLevel.EASY,
            count=-5
        )
        
        assert questions == []
    
    def test_generate_questions_partial_failure(
        self, mock_bedrock_client, sample_concepts
    ):
        """Test batch generation when some questions fail."""
        # First succeeds, second fails, third succeeds
        mock_bedrock_client.invoke_with_text.side_effect = [
            json.dumps({
                "question_text": "Question 1?",
                "options": {"A": "A", "B": "B", "C": "C", "D": "D"},
                "correct_answer": "A",
                "explanation": "Explanation"
            }),
            BedrockError("API error"),
            json.dumps({
                "question_text": "Question 3?",
                "options": {"A": "A", "B": "B", "C": "C", "D": "D"},
                "correct_answer": "A",
                "explanation": "Explanation"
            }),
            json.dumps({
                "question_text": "Question 4?",
                "options": {"A": "A", "B": "B", "C": "C", "D": "D"},
                "correct_answer": "A",
                "explanation": "Explanation"
            })
        ]
        
        generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
        questions = generator.generate_questions(
            concepts=sample_concepts,
            question_type=QuestionType.MULTIPLE_CHOICE,
            difficulty=DifficultyLevel.EASY,
            count=3
        )
        
        # Should still get 3 questions (retries on failure)
        assert len(questions) == 3
    
    def test_generate_questions_cycles_through_concepts(
        self, mock_bedrock_client, sample_concepts
    ):
        """Test that generation cycles through concepts when count > len(concepts)."""
        responses = [
            json.dumps({
                "question_text": f"Question {i+1}?",
                "options": {"A": "A", "B": "B", "C": "C", "D": "D"},
                "correct_answer": "A",
                "explanation": "Explanation"
            })
            for i in range(5)
        ]
        mock_bedrock_client.invoke_with_text.side_effect = responses
        
        generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
        questions = generator.generate_questions(
            concepts=sample_concepts,  # Only 3 concepts
            question_type=QuestionType.MULTIPLE_CHOICE,
            difficulty=DifficultyLevel.EASY,
            count=5  # Request 5 questions
        )
        
        assert len(questions) == 5


class TestGenerateByType:
    """Tests for generate_by_type method."""
    
    @pytest.fixture
    def mock_bedrock_client(self):
        """Create a mock BedrockClient."""
        return Mock(spec=BedrockClient)
    
    @pytest.fixture
    def sample_concept(self):
        """Create a sample concept."""
        return Concept(
            text="Mitochondria are the powerhouses of the cell",
            relevance_score=0.90,
            concept_type=ConceptType.DEFINITION,
            context="Cellular biology",
            source_chunk_id="chunk-1"
        )
    
    def test_generate_by_type_multiple_types(
        self, mock_bedrock_client, sample_concept
    ):
        """Test generating questions of multiple types from one concept."""
        mock_bedrock_client.invoke_with_text.side_effect = [
            json.dumps({
                "question_text": "MCQ about mitochondria?",
                "options": {"A": "A", "B": "B", "C": "C", "D": "D"},
                "correct_answer": "A",
                "explanation": "Explanation"
            }),
            json.dumps({
                "question_text": "Short answer about mitochondria?",
                "answer": "Mitochondria produce ATP.",
                "key_points": ["ATP production"],
                "explanation": "Explanation"
            }),
            json.dumps({
                "question_text": "Essay about mitochondria?",
                "answer": "Model answer...",
                "rubric": {"excellent": "Great", "good": "Good", "satisfactory": "OK", "needs_improvement": "Poor"},
                "key_points": ["ATP", "energy"],
                "explanation": "Explanation"
            })
        ]
        
        generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
        questions = generator.generate_by_type(
            concept=sample_concept,
            question_types=[
                QuestionType.MULTIPLE_CHOICE,
                QuestionType.SHORT_ANSWER,
                QuestionType.ESSAY
            ],
            difficulty=DifficultyLevel.MEDIUM
        )
        
        assert len(questions) == 3
        
        # Verify each question type
        types = [q.question_type for q in questions]
        assert QuestionType.MULTIPLE_CHOICE in types
        assert QuestionType.SHORT_ANSWER in types
        assert QuestionType.ESSAY in types
    
    def test_generate_by_type_empty_types(
        self, mock_bedrock_client, sample_concept
    ):
        """Test that empty question types list returns empty list."""
        generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
        questions = generator.generate_by_type(
            concept=sample_concept,
            question_types=[],
            difficulty=DifficultyLevel.EASY
        )
        
        assert questions == []
        mock_bedrock_client.invoke_with_text.assert_not_called()
    
    def test_generate_by_type_partial_failure(
        self, mock_bedrock_client, sample_concept
    ):
        """Test that partial failures still return successful questions."""
        mock_bedrock_client.invoke_with_text.side_effect = [
            json.dumps({
                "question_text": "MCQ question?",
                "options": {"A": "A", "B": "B", "C": "C", "D": "D"},
                "correct_answer": "A",
                "explanation": "Explanation"
            }),
            BedrockError("API error"),  # Short answer fails
            json.dumps({
                "question_text": "Essay question?",
                "answer": "Model answer",
                "rubric": {"excellent": "Great", "good": "Good", "satisfactory": "OK", "needs_improvement": "Poor"},
                "key_points": ["point"],
                "explanation": "Explanation"
            })
        ]
        
        generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
        questions = generator.generate_by_type(
            concept=sample_concept,
            question_types=[
                QuestionType.MULTIPLE_CHOICE,
                QuestionType.SHORT_ANSWER,
                QuestionType.ESSAY
            ],
            difficulty=DifficultyLevel.MEDIUM
        )
        
        # Should get 2 questions (MCQ and Essay succeeded)
        assert len(questions) == 2
        types = [q.question_type for q in questions]
        assert QuestionType.MULTIPLE_CHOICE in types
        assert QuestionType.ESSAY in types
        assert QuestionType.SHORT_ANSWER not in types
    
    def test_generate_by_type_single_type(
        self, mock_bedrock_client, sample_concept
    ):
        """Test generating a single question type."""
        mock_bedrock_client.invoke_with_text.return_value = json.dumps({
            "question_text": "Short answer question?",
            "answer": "The answer",
            "key_points": ["key point"],
            "explanation": "Explanation"
        })
        
        generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
        questions = generator.generate_by_type(
            concept=sample_concept,
            question_types=[QuestionType.SHORT_ANSWER],
            difficulty=DifficultyLevel.HARD
        )
        
        assert len(questions) == 1
        assert questions[0].question_type == QuestionType.SHORT_ANSWER
        assert questions[0].difficulty == DifficultyLevel.HARD


class TestJSONParsing:
    """Tests for JSON parsing and malformed response handling."""
    
    @pytest.fixture
    def mock_bedrock_client(self):
        """Create a mock BedrockClient."""
        return Mock(spec=BedrockClient)
    
    @pytest.fixture
    def sample_concept(self):
        """Create a sample concept."""
        return Concept(
            text="Test concept",
            relevance_score=0.8,
            concept_type=ConceptType.TERM,
            context="Test context",
            source_chunk_id="chunk-1"
        )
    
    def test_parse_json_with_markdown_code_block(
        self, mock_bedrock_client, sample_concept
    ):
        """Test parsing JSON wrapped in markdown code blocks."""
        response = '''```json
{
    "question_text": "What is the test concept?",
    "options": {"A": "Option A", "B": "Option B", "C": "Option C", "D": "Option D"},
    "correct_answer": "A",
    "explanation": "Explanation"
}
```'''
        mock_bedrock_client.invoke_with_text.return_value = response
        
        generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
        question = generator.generate_question(
            concept=sample_concept,
            question_type=QuestionType.MULTIPLE_CHOICE,
            difficulty=DifficultyLevel.EASY
        )
        
        assert question is not None
        assert question.text == "What is the test concept?"
    
    def test_parse_json_with_extra_text(
        self, mock_bedrock_client, sample_concept
    ):
        """Test parsing JSON with extra text before/after."""
        response = '''Here is the question:
{
    "question_text": "What is the test concept?",
    "options": {"A": "Option A", "B": "Option B", "C": "Option C", "D": "Option D"},
    "correct_answer": "A",
    "explanation": "Explanation"
}
I hope this helps!'''
        mock_bedrock_client.invoke_with_text.return_value = response
        
        generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
        question = generator.generate_question(
            concept=sample_concept,
            question_type=QuestionType.MULTIPLE_CHOICE,
            difficulty=DifficultyLevel.EASY
        )
        
        assert question is not None
        assert question.text == "What is the test concept?"
    
    def test_parse_malformed_json_fallback(
        self, mock_bedrock_client, sample_concept
    ):
        """Test fallback parsing for malformed JSON."""
        response = '''The question is:
"question_text": "What is the test concept?"
Options:
A) First option
B) Second option
C) Third option
D) Fourth option
Correct Answer: A'''
        mock_bedrock_client.invoke_with_text.return_value = response
        
        generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
        question = generator.generate_question(
            concept=sample_concept,
            question_type=QuestionType.MULTIPLE_CHOICE,
            difficulty=DifficultyLevel.EASY
        )
        
        # Fallback parsing should extract the question
        assert question is not None
        assert "test concept" in question.text.lower()
    
    def test_parse_options_as_list(
        self, mock_bedrock_client, sample_concept
    ):
        """Test parsing options provided as a list instead of dict."""
        response = json.dumps({
            "question_text": "What is the test?",
            "options": ["Option A", "Option B", "Option C", "Option D"],
            "correct_answer": "Option A",
            "explanation": "Explanation"
        })
        mock_bedrock_client.invoke_with_text.return_value = response
        
        generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
        question = generator.generate_question(
            concept=sample_concept,
            question_type=QuestionType.MULTIPLE_CHOICE,
            difficulty=DifficultyLevel.EASY
        )
        
        assert question is not None
        assert question.options is not None
        assert len(question.options) == 4
    
    def test_parse_missing_question_text_returns_none(
        self, mock_bedrock_client, sample_concept
    ):
        """Test that missing question_text returns None."""
        response = json.dumps({
            "options": {"A": "A", "B": "B", "C": "C", "D": "D"},
            "correct_answer": "A",
            "explanation": "Explanation"
        })
        mock_bedrock_client.invoke_with_text.return_value = response
        
        generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
        question = generator.generate_question(
            concept=sample_concept,
            question_type=QuestionType.MULTIPLE_CHOICE,
            difficulty=DifficultyLevel.EASY
        )
        
        # Should return None due to missing question_text
        assert question is None
    
    def test_parse_empty_question_text_returns_none(
        self, mock_bedrock_client, sample_concept
    ):
        """Test that empty question_text returns None."""
        response = json.dumps({
            "question_text": "",
            "options": {"A": "A", "B": "B", "C": "C", "D": "D"},
            "correct_answer": "A",
            "explanation": "Explanation"
        })
        mock_bedrock_client.invoke_with_text.return_value = response
        
        generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
        question = generator.generate_question(
            concept=sample_concept,
            question_type=QuestionType.MULTIPLE_CHOICE,
            difficulty=DifficultyLevel.EASY
        )
        
        assert question is None
    
    def test_parse_mcq_insufficient_options(
        self, mock_bedrock_client, sample_concept
    ):
        """Test that MCQ with insufficient options returns None."""
        response = json.dumps({
            "question_text": "What is the test?",
            "options": {"A": "Only one option"},
            "correct_answer": "A",
            "explanation": "Explanation"
        })
        mock_bedrock_client.invoke_with_text.return_value = response
        
        generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
        question = generator.generate_question(
            concept=sample_concept,
            question_type=QuestionType.MULTIPLE_CHOICE,
            difficulty=DifficultyLevel.EASY
        )
        
        assert question is None
    
    def test_parse_completely_invalid_response(
        self, mock_bedrock_client, sample_concept
    ):
        """Test handling of completely invalid response."""
        response = "This is not JSON at all and has no question structure."
        mock_bedrock_client.invoke_with_text.return_value = response
        
        generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
        question = generator.generate_question(
            concept=sample_concept,
            question_type=QuestionType.MULTIPLE_CHOICE,
            difficulty=DifficultyLevel.EASY
        )
        
        # Should return None for completely invalid response
        assert question is None


class TestPointsCalculation:
    """Tests for question points calculation."""
    
    @pytest.fixture
    def mock_bedrock_client(self):
        """Create a mock BedrockClient."""
        return Mock(spec=BedrockClient)
    
    @pytest.fixture
    def sample_concept(self):
        """Create a sample concept."""
        return Concept(
            text="Test concept",
            relevance_score=0.8,
            concept_type=ConceptType.TERM,
            context="Test context",
            source_chunk_id="chunk-1"
        )
    
    def test_easy_question_points(
        self, mock_bedrock_client, sample_concept
    ):
        """Test that easy questions get 1 point."""
        response = json.dumps({
            "question_text": "Easy question?",
            "answer": "Answer",
            "key_points": ["point"],
            "explanation": "Explanation"
        })
        mock_bedrock_client.invoke_with_text.return_value = response
        
        generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
        question = generator.generate_question(
            concept=sample_concept,
            question_type=QuestionType.SHORT_ANSWER,
            difficulty=DifficultyLevel.EASY
        )
        
        assert question.points == 1
    
    def test_medium_question_points(
        self, mock_bedrock_client, sample_concept
    ):
        """Test that medium questions get 2 points."""
        response = json.dumps({
            "question_text": "Medium question?",
            "answer": "Answer",
            "key_points": ["point"],
            "explanation": "Explanation"
        })
        mock_bedrock_client.invoke_with_text.return_value = response
        
        generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
        question = generator.generate_question(
            concept=sample_concept,
            question_type=QuestionType.SHORT_ANSWER,
            difficulty=DifficultyLevel.MEDIUM
        )
        
        assert question.points == 2
    
    def test_hard_question_points(
        self, mock_bedrock_client, sample_concept
    ):
        """Test that hard questions get 3 points."""
        response = json.dumps({
            "question_text": "Hard question?",
            "answer": "Answer",
            "key_points": ["point"],
            "explanation": "Explanation"
        })
        mock_bedrock_client.invoke_with_text.return_value = response
        
        generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
        question = generator.generate_question(
            concept=sample_concept,
            question_type=QuestionType.SHORT_ANSWER,
            difficulty=DifficultyLevel.HARD
        )
        
        assert question.points == 3
    
    def test_essay_questions_get_double_points(
        self, mock_bedrock_client, sample_concept
    ):
        """Test that essay questions get double points."""
        response = json.dumps({
            "question_text": "Essay question?",
            "answer": "Model answer",
            "rubric": {"excellent": "Great", "good": "Good", "satisfactory": "OK", "needs_improvement": "Poor"},
            "key_points": ["point"],
            "explanation": "Explanation"
        })
        mock_bedrock_client.invoke_with_text.return_value = response
        
        generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
        
        # Easy essay = 1 * 2 = 2 points
        question = generator.generate_question(
            concept=sample_concept,
            question_type=QuestionType.ESSAY,
            difficulty=DifficultyLevel.EASY
        )
        assert question.points == 2
        
        # Medium essay = 2 * 2 = 4 points
        question = generator.generate_question(
            concept=sample_concept,
            question_type=QuestionType.ESSAY,
            difficulty=DifficultyLevel.MEDIUM
        )
        assert question.points == 4
        
        # Hard essay = 3 * 2 = 6 points
        question = generator.generate_question(
            concept=sample_concept,
            question_type=QuestionType.ESSAY,
            difficulty=DifficultyLevel.HARD
        )
        assert question.points == 6


class TestQuestionCompleteness:
    """Tests for question completeness validation."""
    
    @pytest.fixture
    def mock_bedrock_client(self):
        """Create a mock BedrockClient."""
        return Mock(spec=BedrockClient)
    
    @pytest.fixture
    def sample_concept(self):
        """Create a sample concept."""
        return Concept(
            text="Test concept",
            relevance_score=0.8,
            concept_type=ConceptType.TERM,
            context="Test context",
            source_chunk_id="chunk-1"
        )
    
    def test_mcq_is_complete(
        self, mock_bedrock_client, sample_concept
    ):
        """Test that generated MCQ is complete."""
        response = json.dumps({
            "question_text": "What is the test?",
            "options": {"A": "A", "B": "B", "C": "C", "D": "D"},
            "correct_answer": "A",
            "explanation": "Explanation"
        })
        mock_bedrock_client.invoke_with_text.return_value = response
        
        generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
        question = generator.generate_question(
            concept=sample_concept,
            question_type=QuestionType.MULTIPLE_CHOICE,
            difficulty=DifficultyLevel.EASY
        )
        
        assert question is not None
        assert question.is_complete()
    
    def test_short_answer_is_complete(
        self, mock_bedrock_client, sample_concept
    ):
        """Test that generated short answer is complete."""
        response = json.dumps({
            "question_text": "What is the test?",
            "answer": "The answer",
            "key_points": ["point"],
            "explanation": "Explanation"
        })
        mock_bedrock_client.invoke_with_text.return_value = response
        
        generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
        question = generator.generate_question(
            concept=sample_concept,
            question_type=QuestionType.SHORT_ANSWER,
            difficulty=DifficultyLevel.MEDIUM
        )
        
        assert question is not None
        assert question.is_complete()
    
    def test_essay_is_complete(
        self, mock_bedrock_client, sample_concept
    ):
        """Test that generated essay question is complete."""
        response = json.dumps({
            "question_text": "Analyze the test concept.",
            "answer": "Model answer",
            "rubric": {"excellent": "Great", "good": "Good", "satisfactory": "OK", "needs_improvement": "Poor"},
            "key_points": ["point"],
            "explanation": "Explanation"
        })
        mock_bedrock_client.invoke_with_text.return_value = response
        
        generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
        question = generator.generate_question(
            concept=sample_concept,
            question_type=QuestionType.ESSAY,
            difficulty=DifficultyLevel.HARD
        )
        
        assert question is not None
        assert question.is_complete()
    
    def test_question_has_unique_id(
        self, mock_bedrock_client, sample_concept
    ):
        """Test that each generated question has a unique ID."""
        response = json.dumps({
            "question_text": "What is the test?",
            "answer": "Answer",
            "key_points": ["point"],
            "explanation": "Explanation"
        })
        mock_bedrock_client.invoke_with_text.return_value = response
        
        generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
        
        questions = []
        for _ in range(5):
            question = generator.generate_question(
                concept=sample_concept,
                question_type=QuestionType.SHORT_ANSWER,
                difficulty=DifficultyLevel.EASY
            )
            questions.append(question)
        
        # All IDs should be unique
        ids = [q.id for q in questions]
        assert len(ids) == len(set(ids))
    
    def test_question_has_source_concept(
        self, mock_bedrock_client, sample_concept
    ):
        """Test that generated question has source concept attached."""
        response = json.dumps({
            "question_text": "What is the test?",
            "answer": "Answer",
            "key_points": ["point"],
            "explanation": "Explanation"
        })
        mock_bedrock_client.invoke_with_text.return_value = response
        
        generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
        question = generator.generate_question(
            concept=sample_concept,
            question_type=QuestionType.SHORT_ANSWER,
            difficulty=DifficultyLevel.EASY
        )
        
        assert question.source_concept is not None
        assert question.source_concept == sample_concept



class TestCreateDistractors:
    """Tests for create_distractors method.
    
    Requirements: 7.5
    """
    
    @pytest.fixture
    def mock_bedrock_client(self):
        """Create a mock BedrockClient."""
        return Mock(spec=BedrockClient)
    
    @pytest.fixture
    def sample_concept(self):
        """Create a sample concept for testing."""
        return Concept(
            text="Photosynthesis is the process by which plants convert light energy into chemical energy",
            relevance_score=0.95,
            concept_type=ConceptType.PROCESS,
            context="Core biological process for energy conversion in plants",
            source_chunk_id="chunk-123"
        )
    
    @pytest.fixture
    def related_concepts(self):
        """Create related concepts for testing."""
        return [
            Concept(
                text="Chloroplasts are the site of photosynthesis",
                relevance_score=0.90,
                concept_type=ConceptType.TERM,
                context="Cellular organelles",
                source_chunk_id="chunk-124"
            ),
            Concept(
                text="ATP is the energy currency of cells",
                relevance_score=0.85,
                concept_type=ConceptType.DEFINITION,
                context="Cellular energy",
                source_chunk_id="chunk-125"
            )
        ]
    
    @pytest.fixture
    def distractor_response(self):
        """Sample distractor response from Claude."""
        return json.dumps({
            "distractors": [
                "The process by which animals digest food",
                "The process by which water evaporates from leaves",
                "The process by which plants absorb minerals from soil"
            ],
            "explanations": [
                "This describes digestion, not photosynthesis",
                "This describes transpiration, not photosynthesis",
                "This describes mineral absorption, not photosynthesis"
            ]
        })
    
    def test_create_distractors_success(
        self, mock_bedrock_client, sample_concept, related_concepts, distractor_response
    ):
        """Test successful distractor generation."""
        mock_bedrock_client.invoke_with_text.return_value = distractor_response
        
        generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
        distractors = generator.create_distractors(
            question_text="What is photosynthesis?",
            correct_answer="The process by which plants convert light energy into chemical energy",
            concept=sample_concept,
            related_concepts=related_concepts,
            count=3
        )
        
        assert len(distractors) == 3
        assert all(isinstance(d, str) for d in distractors)
        assert all(len(d) > 0 for d in distractors)
    
    def test_create_distractors_uses_temperature_0_8(
        self, mock_bedrock_client, sample_concept, related_concepts, distractor_response
    ):
        """Test that temperature=0.8 is used for diverse distractor generation."""
        mock_bedrock_client.invoke_with_text.return_value = distractor_response
        
        generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
        generator.create_distractors(
            question_text="What is photosynthesis?",
            correct_answer="The correct answer",
            concept=sample_concept,
            related_concepts=related_concepts,
            count=3
        )
        
        # Verify invoke_with_text was called with temperature=0.8
        call_kwargs = mock_bedrock_client.invoke_with_text.call_args.kwargs
        assert call_kwargs.get("temperature") == 0.8
    
    def test_create_distractors_distinct_from_correct_answer(
        self, mock_bedrock_client, sample_concept, related_concepts
    ):
        """Test that distractors are distinct from the correct answer."""
        # Response includes the correct answer as a distractor (should be filtered)
        response = json.dumps({
            "distractors": [
                "The correct answer",  # Same as correct answer
                "A different wrong answer",
                "Another wrong answer",
                "Yet another wrong answer"
            ],
            "explanations": ["", "", "", ""]
        })
        mock_bedrock_client.invoke_with_text.return_value = response
        
        generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
        distractors = generator.create_distractors(
            question_text="What is the test?",
            correct_answer="The correct answer",
            concept=sample_concept,
            related_concepts=related_concepts,
            count=3
        )
        
        # Should not include the correct answer
        assert "The correct answer" not in distractors
        assert len(distractors) == 3
    
    def test_create_distractors_distinct_from_each_other(
        self, mock_bedrock_client, sample_concept, related_concepts
    ):
        """Test that distractors are distinct from each other."""
        # Response includes duplicate distractors
        response = json.dumps({
            "distractors": [
                "First distractor",
                "First distractor",  # Duplicate
                "Second distractor",
                "Third distractor"
            ],
            "explanations": ["", "", "", ""]
        })
        mock_bedrock_client.invoke_with_text.return_value = response
        
        generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
        distractors = generator.create_distractors(
            question_text="What is the test?",
            correct_answer="The correct answer",
            concept=sample_concept,
            related_concepts=related_concepts,
            count=3
        )
        
        # All distractors should be unique
        assert len(distractors) == len(set(distractors))
        assert len(distractors) == 3
    
    def test_create_distractors_case_insensitive_dedup(
        self, mock_bedrock_client, sample_concept, related_concepts
    ):
        """Test that deduplication is case-insensitive."""
        response = json.dumps({
            "distractors": [
                "First Distractor",
                "first distractor",  # Same as above, different case
                "FIRST DISTRACTOR",  # Same as above, different case
                "Second distractor",
                "Third distractor"
            ],
            "explanations": ["", "", "", "", ""]
        })
        mock_bedrock_client.invoke_with_text.return_value = response
        
        generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
        distractors = generator.create_distractors(
            question_text="What is the test?",
            correct_answer="The correct answer",
            concept=sample_concept,
            related_concepts=related_concepts,
            count=3
        )
        
        # Should only have 3 unique distractors (case-insensitive)
        assert len(distractors) == 3
        # First one should be preserved with original case
        assert distractors[0] == "First Distractor"
    
    def test_create_distractors_empty_on_api_error(
        self, mock_bedrock_client, sample_concept, related_concepts
    ):
        """Test that empty list is returned on API error."""
        mock_bedrock_client.invoke_with_text.side_effect = BedrockError("API error")
        
        generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
        distractors = generator.create_distractors(
            question_text="What is the test?",
            correct_answer="The correct answer",
            concept=sample_concept,
            related_concepts=related_concepts,
            count=3
        )
        
        assert distractors == []
    
    def test_create_distractors_empty_on_throttling_error(
        self, mock_bedrock_client, sample_concept, related_concepts
    ):
        """Test that empty list is returned on throttling error."""
        mock_bedrock_client.invoke_with_text.side_effect = BedrockThrottlingError(
            "Rate limit exceeded"
        )
        
        generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
        distractors = generator.create_distractors(
            question_text="What is the test?",
            correct_answer="The correct answer",
            concept=sample_concept,
            related_concepts=related_concepts,
            count=3
        )
        
        assert distractors == []
    
    def test_create_distractors_zero_count(
        self, mock_bedrock_client, sample_concept, related_concepts
    ):
        """Test that zero count returns empty list."""
        generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
        distractors = generator.create_distractors(
            question_text="What is the test?",
            correct_answer="The correct answer",
            concept=sample_concept,
            related_concepts=related_concepts,
            count=0
        )
        
        assert distractors == []
        mock_bedrock_client.invoke_with_text.assert_not_called()
    
    def test_create_distractors_negative_count(
        self, mock_bedrock_client, sample_concept, related_concepts
    ):
        """Test that negative count returns empty list."""
        generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
        distractors = generator.create_distractors(
            question_text="What is the test?",
            correct_answer="The correct answer",
            concept=sample_concept,
            related_concepts=related_concepts,
            count=-5
        )
        
        assert distractors == []
        mock_bedrock_client.invoke_with_text.assert_not_called()
    
    def test_create_distractors_empty_question_text(
        self, mock_bedrock_client, sample_concept, related_concepts
    ):
        """Test that empty question text returns empty list."""
        generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
        distractors = generator.create_distractors(
            question_text="",
            correct_answer="The correct answer",
            concept=sample_concept,
            related_concepts=related_concepts,
            count=3
        )
        
        assert distractors == []
        mock_bedrock_client.invoke_with_text.assert_not_called()
    
    def test_create_distractors_empty_correct_answer(
        self, mock_bedrock_client, sample_concept, related_concepts
    ):
        """Test that empty correct answer returns empty list."""
        generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
        distractors = generator.create_distractors(
            question_text="What is the test?",
            correct_answer="",
            concept=sample_concept,
            related_concepts=related_concepts,
            count=3
        )
        
        assert distractors == []
        mock_bedrock_client.invoke_with_text.assert_not_called()
    
    def test_create_distractors_empty_related_concepts(
        self, mock_bedrock_client, sample_concept, distractor_response
    ):
        """Test distractor generation with empty related concepts."""
        mock_bedrock_client.invoke_with_text.return_value = distractor_response
        
        generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
        distractors = generator.create_distractors(
            question_text="What is photosynthesis?",
            correct_answer="The correct answer",
            concept=sample_concept,
            related_concepts=[],  # Empty list
            count=3
        )
        
        assert len(distractors) == 3
    
    def test_create_distractors_none_related_concepts(
        self, mock_bedrock_client, sample_concept, distractor_response
    ):
        """Test distractor generation with None related concepts."""
        mock_bedrock_client.invoke_with_text.return_value = distractor_response
        
        generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
        distractors = generator.create_distractors(
            question_text="What is photosynthesis?",
            correct_answer="The correct answer",
            concept=sample_concept,
            related_concepts=None,  # None
            count=3
        )
        
        assert len(distractors) == 3
    
    def test_create_distractors_custom_count(
        self, mock_bedrock_client, sample_concept, related_concepts
    ):
        """Test distractor generation with custom count."""
        response = json.dumps({
            "distractors": [
                "Distractor 1",
                "Distractor 2",
                "Distractor 3",
                "Distractor 4",
                "Distractor 5"
            ],
            "explanations": ["", "", "", "", ""]
        })
        mock_bedrock_client.invoke_with_text.return_value = response
        
        generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
        distractors = generator.create_distractors(
            question_text="What is the test?",
            correct_answer="The correct answer",
            concept=sample_concept,
            related_concepts=related_concepts,
            count=5
        )
        
        assert len(distractors) == 5
    
    def test_create_distractors_fewer_than_requested(
        self, mock_bedrock_client, sample_concept, related_concepts
    ):
        """Test when fewer distractors are returned than requested."""
        response = json.dumps({
            "distractors": [
                "Only one distractor"
            ],
            "explanations": [""]
        })
        mock_bedrock_client.invoke_with_text.return_value = response
        
        generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
        distractors = generator.create_distractors(
            question_text="What is the test?",
            correct_answer="The correct answer",
            concept=sample_concept,
            related_concepts=related_concepts,
            count=3
        )
        
        # Should return what's available
        assert len(distractors) == 1
    
    def test_create_distractors_filters_empty_strings(
        self, mock_bedrock_client, sample_concept, related_concepts
    ):
        """Test that empty strings are filtered out."""
        response = json.dumps({
            "distractors": [
                "Valid distractor",
                "",  # Empty
                "   ",  # Whitespace only
                "Another valid distractor",
                "Third valid distractor"
            ],
            "explanations": ["", "", "", "", ""]
        })
        mock_bedrock_client.invoke_with_text.return_value = response
        
        generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
        distractors = generator.create_distractors(
            question_text="What is the test?",
            correct_answer="The correct answer",
            concept=sample_concept,
            related_concepts=related_concepts,
            count=3
        )
        
        assert len(distractors) == 3
        assert "" not in distractors
        assert "   " not in distractors
    
    def test_create_distractors_with_markdown_code_block(
        self, mock_bedrock_client, sample_concept, related_concepts
    ):
        """Test parsing distractors from markdown code block response."""
        response = '''```json
{
    "distractors": [
        "First distractor",
        "Second distractor",
        "Third distractor"
    ],
    "explanations": [
        "Why first is wrong",
        "Why second is wrong",
        "Why third is wrong"
    ]
}
```'''
        mock_bedrock_client.invoke_with_text.return_value = response
        
        generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
        distractors = generator.create_distractors(
            question_text="What is the test?",
            correct_answer="The correct answer",
            concept=sample_concept,
            related_concepts=related_concepts,
            count=3
        )
        
        assert len(distractors) == 3
        assert distractors[0] == "First distractor"
    
    def test_create_distractors_fallback_parsing(
        self, mock_bedrock_client, sample_concept, related_concepts
    ):
        """Test fallback parsing for malformed JSON response."""
        response = '''Here are the distractors:
1. First wrong answer
2. Second wrong answer
3. Third wrong answer'''
        mock_bedrock_client.invoke_with_text.return_value = response
        
        generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
        distractors = generator.create_distractors(
            question_text="What is the test?",
            correct_answer="The correct answer",
            concept=sample_concept,
            related_concepts=related_concepts,
            count=3
        )
        
        # Fallback parsing should extract distractors
        assert len(distractors) >= 1  # At least some should be extracted
    
    def test_create_distractors_uses_distractor_prompts(
        self, mock_bedrock_client, sample_concept, related_concepts, distractor_response
    ):
        """Test that the correct prompt templates are used."""
        mock_bedrock_client.invoke_with_text.return_value = distractor_response
        
        generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
        generator.create_distractors(
            question_text="What is photosynthesis?",
            correct_answer="The correct answer",
            concept=sample_concept,
            related_concepts=related_concepts,
            count=3
        )
        
        # Verify the system prompt contains distractor-specific content
        call_kwargs = mock_bedrock_client.invoke_with_text.call_args.kwargs
        system_prompt = call_kwargs.get("system", "")
        assert "distractor" in system_prompt.lower() or "wrong answer" in system_prompt.lower()
    
    def test_create_distractors_non_string_values_filtered(
        self, mock_bedrock_client, sample_concept, related_concepts
    ):
        """Test that non-string values in distractors array are filtered."""
        response = json.dumps({
            "distractors": [
                "Valid string distractor",
                123,  # Number
                None,  # None
                {"key": "value"},  # Dict
                "Another valid distractor",
                ["list"],  # List
                "Third valid distractor"
            ],
            "explanations": []
        })
        mock_bedrock_client.invoke_with_text.return_value = response
        
        generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
        distractors = generator.create_distractors(
            question_text="What is the test?",
            correct_answer="The correct answer",
            concept=sample_concept,
            related_concepts=related_concepts,
            count=3
        )
        
        # Should only have valid string distractors
        assert len(distractors) == 3
        assert all(isinstance(d, str) for d in distractors)


class TestDistractorTemperatureConstant:
    """Tests for distractor temperature constant."""
    
    def test_distractor_temperature_is_0_8(self):
        """Test that DISTRACTOR_TEMPERATURE constant is 0.8."""
        assert QuestionGenerator.DISTRACTOR_TEMPERATURE == 0.8
    
    def test_distractor_temperature_higher_than_default(self):
        """Test that distractor temperature is higher than default for diversity."""
        assert QuestionGenerator.DISTRACTOR_TEMPERATURE > QuestionGenerator.DEFAULT_TEMPERATURE
