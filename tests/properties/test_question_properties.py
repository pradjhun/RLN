"""Property-based tests for Question Generation using Hypothesis.

This module contains property-based tests that validate universal correctness
properties of the QuestionGenerator component for question generation.

Properties tested:
- Property 15: Generated Question Parameter Conformance
- Property 16: Generated Question Completeness
- Property 17: Question Count Conformance

Validates: Requirements 7.1, 7.2, 7.3, 7.4
"""

import json
import pytest
from hypothesis import given, strategies as st, settings, assume
from unittest.mock import Mock, patch
from typing import List, Dict, Any

from src.processing.question_generator import QuestionGenerator
from src.models.question import Question
from src.models.concept import Concept
from src.models.enums import QuestionType, DifficultyLevel, ConceptType
from src.utils.bedrock_client import BedrockClient


# =============================================================================
# Hypothesis Strategies for Test Data Generation
# =============================================================================

@st.composite
def concept_strategy(draw):
    """
    Generate a valid Concept object for testing question generation.
    
    Creates concepts with meaningful text and valid relevance scores.
    """
    # Generate concept text - meaningful educational content
    text = draw(st.text(
        min_size=5,
        max_size=100,
        alphabet=st.characters(min_codepoint=32, max_codepoint=126)  # Printable ASCII
    ))
    
    # Ensure text is not just whitespace
    assume(text.strip())

    # Generate valid relevance score in [0.0, 1.0]
    relevance_score = draw(st.floats(
        min_value=0.0,
        max_value=1.0,
        allow_nan=False,
        allow_infinity=False
    ))
    
    # Generate concept type
    concept_type = draw(st.sampled_from([
        ConceptType.TERM,
        ConceptType.DEFINITION,
        ConceptType.RELATIONSHIP,
        ConceptType.PROCESS
    ]))
    
    # Generate context
    context = draw(st.text(
        min_size=0,
        max_size=100,
        alphabet=st.characters(min_codepoint=32, max_codepoint=126)
    ))
    
    # Generate source chunk id
    source_chunk_id = draw(st.text(
        min_size=1,
        max_size=20,
        alphabet=st.characters(min_codepoint=97, max_codepoint=122)  # a-z
    ))
    
    return Concept(
        text=text.strip(),
        relevance_score=relevance_score,
        concept_type=concept_type,
        context=context,
        source_chunk_id=source_chunk_id
    )


@st.composite
def concept_list_strategy(draw, min_size=1, max_size=5):
    """Generate a list of Concept objects."""
    return draw(st.lists(concept_strategy(), min_size=min_size, max_size=max_size))


@st.composite
def question_type_strategy(draw):
    """Generate a random QuestionType."""
    return draw(st.sampled_from([
        QuestionType.MULTIPLE_CHOICE,
        QuestionType.SHORT_ANSWER,
        QuestionType.ESSAY
    ]))


@st.composite
def difficulty_level_strategy(draw):
    """Generate a random DifficultyLevel."""
    return draw(st.sampled_from([
        DifficultyLevel.EASY,
        DifficultyLevel.MEDIUM,
        DifficultyLevel.HARD
    ]))


# =============================================================================
# Mock Response Generators
# =============================================================================

def create_mcq_response(question_type: QuestionType, difficulty: DifficultyLevel) -> str:
    """
    Create a mock MCQ JSON response from the LLM.
    
    Args:
        question_type: The question type (should be MULTIPLE_CHOICE)
        difficulty: The difficulty level
    
    Returns:
        JSON string representing a valid MCQ response
    """
    return json.dumps({
        "question_text": f"What is the main concept being tested at {difficulty.value} level?",
        "options": {
            "A": "First option - the correct answer",
            "B": "Second option - a plausible distractor",
            "C": "Third option - another distractor",
            "D": "Fourth option - final distractor"
        },
        "correct_answer": "A",
        "explanation": "Option A is correct because it directly addresses the concept."
    })


def create_short_answer_response(question_type: QuestionType, difficulty: DifficultyLevel) -> str:
    """
    Create a mock short answer JSON response from the LLM.
    
    Args:
        question_type: The question type (should be SHORT_ANSWER)
        difficulty: The difficulty level
    
    Returns:
        JSON string representing a valid short answer response
    """
    return json.dumps({
        "question_text": f"Explain the key concept at {difficulty.value} difficulty level.",
        "answer": "The key concept involves understanding the fundamental principles.",
        "key_points": ["Understanding", "Application", "Analysis"],
        "explanation": "A good answer should cover all key points."
    })


def create_essay_response(question_type: QuestionType, difficulty: DifficultyLevel) -> str:
    """
    Create a mock essay JSON response from the LLM.
    
    Args:
        question_type: The question type (should be ESSAY)
        difficulty: The difficulty level
    
    Returns:
        JSON string representing a valid essay response
    """
    return json.dumps({
        "question_text": f"Analyze and discuss the concept at {difficulty.value} level.",
        "answer": "A comprehensive analysis would cover multiple aspects of the concept.",
        "rubric": {
            "excellent": "Thorough analysis with examples",
            "good": "Good analysis with some examples",
            "satisfactory": "Basic analysis",
            "needs_improvement": "Incomplete analysis"
        },
        "key_points": ["Analysis", "Synthesis", "Evaluation"],
        "explanation": "This question tests higher-order thinking skills."
    })


def create_mock_response(question_type: QuestionType, difficulty: DifficultyLevel) -> str:
    """
    Create a mock JSON response based on question type.
    
    Args:
        question_type: The type of question
        difficulty: The difficulty level
    
    Returns:
        JSON string representing a valid response for the question type
    """
    if question_type == QuestionType.MULTIPLE_CHOICE:
        return create_mcq_response(question_type, difficulty)
    elif question_type == QuestionType.SHORT_ANSWER:
        return create_short_answer_response(question_type, difficulty)
    elif question_type == QuestionType.ESSAY:
        return create_essay_response(question_type, difficulty)
    else:
        raise ValueError(f"Unknown question type: {question_type}")


# =============================================================================
# Property 15: Generated Question Parameter Conformance
# =============================================================================

@pytest.mark.property
@given(
    concept=concept_strategy(),
    question_type=question_type_strategy(),
    difficulty=difficulty_level_strategy()
)
@settings(max_examples=20, deadline=None)
def test_generated_question_parameter_conformance(concept, question_type, difficulty):
    """
    **Feature: question-paper-generation, Property 15: Generated Question Parameter Conformance**
    
    **Validates: Requirements 7.1, 7.2**
    
    For any question generation request with specified difficulty levels and question types,
    all generated questions should have difficulty levels and types that match the specified
    parameters.
    
    This property verifies:
    1. The generated question has the exact question type that was requested
    2. The generated question has the exact difficulty level that was requested
    """
    # Create mock BedrockClient that returns appropriate JSON response
    mock_bedrock_client = Mock(spec=BedrockClient)
    mock_bedrock_client.invoke_with_text.return_value = create_mock_response(
        question_type, difficulty
    )
    
    # Create generator with mock client
    generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
    
    # Generate a question
    question = generator.generate_question(
        concept=concept,
        question_type=question_type,
        difficulty=difficulty
    )
    
    # Property: If a question was generated, it must match the requested parameters
    if question is not None:
        assert question.question_type == question_type, \
            f"Question type mismatch: expected {question_type}, got {question.question_type}"
        
        assert question.difficulty == difficulty, \
            f"Difficulty mismatch: expected {difficulty}, got {question.difficulty}"


@pytest.mark.property
@given(
    concepts=concept_list_strategy(min_size=1, max_size=3),
    question_type=question_type_strategy(),
    difficulty=difficulty_level_strategy(),
    count=st.integers(min_value=1, max_value=5)
)
@settings(max_examples=20, deadline=None)
def test_generated_questions_all_match_parameters(concepts, question_type, difficulty, count):
    """
    **Feature: question-paper-generation, Property 15: Generated Question Parameter Conformance (Batch)**
    
    **Validates: Requirements 7.1, 7.2**
    
    When generating multiple questions, ALL generated questions must match the
    specified question type and difficulty level.
    """
    # Create mock BedrockClient
    mock_bedrock_client = Mock(spec=BedrockClient)
    mock_bedrock_client.invoke_with_text.return_value = create_mock_response(
        question_type, difficulty
    )
    
    # Create generator with mock client
    generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
    
    # Generate multiple questions
    questions = generator.generate_questions(
        concepts=concepts,
        question_type=question_type,
        difficulty=difficulty,
        count=count
    )
    
    # Property: ALL generated questions must match the requested parameters
    for i, question in enumerate(questions):
        assert question.question_type == question_type, \
            f"Question {i} type mismatch: expected {question_type}, got {question.question_type}"
        
        assert question.difficulty == difficulty, \
            f"Question {i} difficulty mismatch: expected {difficulty}, got {question.difficulty}"


@pytest.mark.property
@given(
    concept=concept_strategy(),
    question_types=st.lists(question_type_strategy(), min_size=1, max_size=3, unique=True),
    difficulty=difficulty_level_strategy()
)
@settings(max_examples=20, deadline=None)
def test_generate_by_type_parameter_conformance(concept, question_types, difficulty):
    """
    **Feature: question-paper-generation, Property 15: Generated Question Parameter Conformance (By Type)**
    
    **Validates: Requirements 7.1, 7.2**
    
    When generating questions of multiple types from a single concept,
    each question must match its respective requested type and the common difficulty.
    """
    # Create mock BedrockClient that returns appropriate response based on call
    mock_bedrock_client = Mock(spec=BedrockClient)
    
    # Track which question type is being generated
    call_count = [0]
    
    def mock_invoke(*args, **kwargs):
        idx = call_count[0] % len(question_types)
        call_count[0] += 1
        return create_mock_response(question_types[idx], difficulty)
    
    mock_bedrock_client.invoke_with_text.side_effect = mock_invoke
    
    # Create generator with mock client
    generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
    
    # Generate questions of multiple types
    questions = generator.generate_by_type(
        concept=concept,
        question_types=question_types,
        difficulty=difficulty
    )
    
    # Property: All questions must have the correct difficulty
    for question in questions:
        assert question.difficulty == difficulty, \
            f"Difficulty mismatch: expected {difficulty}, got {question.difficulty}"
        
        # Question type should be one of the requested types
        assert question.question_type in question_types, \
            f"Question type {question.question_type} not in requested types {question_types}"


# =============================================================================
# Property 16: Generated Question Completeness
# =============================================================================

@pytest.mark.property
@given(
    concept=concept_strategy(),
    question_type=question_type_strategy(),
    difficulty=difficulty_level_strategy()
)
@settings(max_examples=20, deadline=None)
def test_generated_question_completeness(concept, question_type, difficulty):
    """
    **Feature: question-paper-generation, Property 16: Generated Question Completeness**
    
    **Validates: Requirements 7.3**
    
    For any generated question:
    - It should have non-empty question text
    - If it's a multiple choice question, it should have at least 2 options
    - If it has an answer key, the answer key should be non-empty
    
    This property verifies that all generated questions have the required fields
    populated correctly.
    """
    # Create mock BedrockClient
    mock_bedrock_client = Mock(spec=BedrockClient)
    mock_bedrock_client.invoke_with_text.return_value = create_mock_response(
        question_type, difficulty
    )
    
    # Create generator with mock client
    generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
    
    # Generate a question
    question = generator.generate_question(
        concept=concept,
        question_type=question_type,
        difficulty=difficulty
    )
    
    # Property: If a question was generated, it must be complete
    if question is not None:
        # Property 1: Question text must be non-empty
        assert question.text is not None, "Question text should not be None"
        assert question.text.strip(), "Question text should not be empty or whitespace"
        
        # Property 2: MCQ must have at least 2 options
        if question.question_type == QuestionType.MULTIPLE_CHOICE:
            assert question.options is not None, \
                "MCQ should have options"
            assert len(question.options) >= 2, \
                f"MCQ should have at least 2 options, got {len(question.options)}"
        
        # Property 3: If answer_key exists, it should be non-empty
        if question.answer_key is not None:
            assert question.answer_key.strip(), \
                "Answer key should not be empty or whitespace"


@pytest.mark.property
@given(
    concept=concept_strategy(),
    difficulty=difficulty_level_strategy()
)
@settings(max_examples=20, deadline=None)
def test_mcq_completeness_specific(concept, difficulty):
    """
    **Feature: question-paper-generation, Property 16: Generated Question Completeness (MCQ Specific)**
    
    **Validates: Requirements 7.3**
    
    Multiple choice questions must have:
    - Non-empty question text
    - At least 2 options (preferably 4)
    - All options should be non-empty strings
    """
    question_type = QuestionType.MULTIPLE_CHOICE
    
    # Create mock BedrockClient
    mock_bedrock_client = Mock(spec=BedrockClient)
    mock_bedrock_client.invoke_with_text.return_value = create_mock_response(
        question_type, difficulty
    )
    
    # Create generator with mock client
    generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
    
    # Generate an MCQ
    question = generator.generate_question(
        concept=concept,
        question_type=question_type,
        difficulty=difficulty
    )
    
    if question is not None:
        # MCQ-specific completeness checks
        assert question.text.strip(), "MCQ text should not be empty"
        assert question.options is not None, "MCQ must have options"
        assert len(question.options) >= 2, \
            f"MCQ must have at least 2 options, got {len(question.options)}"
        
        # All options should be non-empty
        for i, option in enumerate(question.options):
            assert option is not None, f"Option {i} should not be None"
            assert isinstance(option, str), f"Option {i} should be a string"
            assert option.strip(), f"Option {i} should not be empty"


@pytest.mark.property
@given(
    concept=concept_strategy(),
    difficulty=difficulty_level_strategy()
)
@settings(max_examples=20, deadline=None)
def test_short_answer_completeness_specific(concept, difficulty):
    """
    **Feature: question-paper-generation, Property 16: Generated Question Completeness (Short Answer)**
    
    **Validates: Requirements 7.3**
    
    Short answer questions must have:
    - Non-empty question text
    - Options should be None (not applicable for short answer)
    """
    question_type = QuestionType.SHORT_ANSWER
    
    # Create mock BedrockClient
    mock_bedrock_client = Mock(spec=BedrockClient)
    mock_bedrock_client.invoke_with_text.return_value = create_mock_response(
        question_type, difficulty
    )
    
    # Create generator with mock client
    generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
    
    # Generate a short answer question
    question = generator.generate_question(
        concept=concept,
        question_type=question_type,
        difficulty=difficulty
    )
    
    if question is not None:
        # Short answer specific completeness checks
        assert question.text.strip(), "Short answer text should not be empty"
        assert question.options is None, \
            "Short answer questions should not have options"


@pytest.mark.property
@given(
    concept=concept_strategy(),
    difficulty=difficulty_level_strategy()
)
@settings(max_examples=20, deadline=None)
def test_essay_completeness_specific(concept, difficulty):
    """
    **Feature: question-paper-generation, Property 16: Generated Question Completeness (Essay)**
    
    **Validates: Requirements 7.3**
    
    Essay questions must have:
    - Non-empty question text
    - Options should be None (not applicable for essays)
    """
    question_type = QuestionType.ESSAY
    
    # Create mock BedrockClient
    mock_bedrock_client = Mock(spec=BedrockClient)
    mock_bedrock_client.invoke_with_text.return_value = create_mock_response(
        question_type, difficulty
    )
    
    # Create generator with mock client
    generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
    
    # Generate an essay question
    question = generator.generate_question(
        concept=concept,
        question_type=question_type,
        difficulty=difficulty
    )
    
    if question is not None:
        # Essay specific completeness checks
        assert question.text.strip(), "Essay text should not be empty"
        assert question.options is None, \
            "Essay questions should not have options"


@pytest.mark.property
@given(
    concepts=concept_list_strategy(min_size=1, max_size=3),
    question_type=question_type_strategy(),
    difficulty=difficulty_level_strategy(),
    count=st.integers(min_value=1, max_value=5)
)
@settings(max_examples=20, deadline=None)
def test_all_generated_questions_complete(concepts, question_type, difficulty, count):
    """
    **Feature: question-paper-generation, Property 16: Generated Question Completeness (Batch)**
    
    **Validates: Requirements 7.3**
    
    When generating multiple questions, ALL questions must be complete
    (have all required fields).
    """
    # Create mock BedrockClient
    mock_bedrock_client = Mock(spec=BedrockClient)
    mock_bedrock_client.invoke_with_text.return_value = create_mock_response(
        question_type, difficulty
    )
    
    # Create generator with mock client
    generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
    
    # Generate multiple questions
    questions = generator.generate_questions(
        concepts=concepts,
        question_type=question_type,
        difficulty=difficulty,
        count=count
    )
    
    # Property: ALL generated questions must be complete
    for i, question in enumerate(questions):
        # Check text is non-empty
        assert question.text is not None, f"Question {i} text should not be None"
        assert question.text.strip(), f"Question {i} text should not be empty"
        
        # Check MCQ has options
        if question.question_type == QuestionType.MULTIPLE_CHOICE:
            assert question.options is not None, \
                f"MCQ {i} should have options"
            assert len(question.options) >= 2, \
                f"MCQ {i} should have at least 2 options"
        
        # Check answer_key if present
        if question.answer_key is not None:
            assert question.answer_key.strip(), \
                f"Question {i} answer_key should not be empty"


# =============================================================================
# Property 17: Question Count Conformance
# =============================================================================

@pytest.mark.property
@given(
    concepts=concept_list_strategy(min_size=1, max_size=10),
    question_type=question_type_strategy(),
    difficulty=difficulty_level_strategy(),
    requested_count=st.integers(min_value=1, max_value=10)
)
@settings(max_examples=20, deadline=None)
def test_question_count_conformance(concepts, question_type, difficulty, requested_count):
    """
    **Feature: question-paper-generation, Property 17: Question Count Conformance**
    
    **Validates: Requirements 7.4**
    
    For any question generation request specifying N questions, the result should
    contain exactly N questions, or fewer only if there are insufficient concepts
    to generate N distinct questions.
    
    This property verifies:
    1. The number of generated questions is <= requested count
    2. If generation succeeds, we get the requested count (with successful mocking)
    """
    # Create mock BedrockClient that always succeeds
    mock_bedrock_client = Mock(spec=BedrockClient)
    mock_bedrock_client.invoke_with_text.return_value = create_mock_response(
        question_type, difficulty
    )
    
    # Create generator with mock client
    generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
    
    # Generate questions
    questions = generator.generate_questions(
        concepts=concepts,
        question_type=question_type,
        difficulty=difficulty,
        count=requested_count
    )
    
    # Property 1: Number of questions should not exceed requested count
    assert len(questions) <= requested_count, \
        f"Generated {len(questions)} questions, but only {requested_count} were requested"
    
    # Property 2: With successful mocking, we should get exactly the requested count
    # (since our mock always returns valid responses)
    assert len(questions) == requested_count, \
        f"Expected {requested_count} questions, got {len(questions)}"


@pytest.mark.property
@given(
    concepts=concept_list_strategy(min_size=1, max_size=5),
    question_type=question_type_strategy(),
    difficulty=difficulty_level_strategy()
)
@settings(max_examples=20, deadline=None)
def test_question_count_zero_request(concepts, question_type, difficulty):
    """
    **Feature: question-paper-generation, Property 17: Question Count Conformance (Zero)**
    
    **Validates: Requirements 7.4**
    
    When requesting 0 questions, the result should be an empty list.
    """
    # Create mock BedrockClient
    mock_bedrock_client = Mock(spec=BedrockClient)
    mock_bedrock_client.invoke_with_text.return_value = create_mock_response(
        question_type, difficulty
    )
    
    # Create generator with mock client
    generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
    
    # Request 0 questions
    questions = generator.generate_questions(
        concepts=concepts,
        question_type=question_type,
        difficulty=difficulty,
        count=0
    )
    
    # Property: Should return empty list for count=0
    assert questions == [], \
        f"Expected empty list for count=0, got {len(questions)} questions"


@pytest.mark.property
@given(
    question_type=question_type_strategy(),
    difficulty=difficulty_level_strategy(),
    count=st.integers(min_value=1, max_value=5)
)
@settings(max_examples=20, deadline=None)
def test_question_count_empty_concepts(question_type, difficulty, count):
    """
    **Feature: question-paper-generation, Property 17: Question Count Conformance (Empty Concepts)**
    
    **Validates: Requirements 7.4**
    
    When no concepts are provided, the result should be an empty list
    regardless of the requested count.
    """
    # Create mock BedrockClient
    mock_bedrock_client = Mock(spec=BedrockClient)
    mock_bedrock_client.invoke_with_text.return_value = create_mock_response(
        question_type, difficulty
    )
    
    # Create generator with mock client
    generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
    
    # Request questions with empty concept list
    questions = generator.generate_questions(
        concepts=[],
        question_type=question_type,
        difficulty=difficulty,
        count=count
    )
    
    # Property: Should return empty list when no concepts provided
    assert questions == [], \
        f"Expected empty list for empty concepts, got {len(questions)} questions"


@pytest.mark.property
@given(
    concepts=concept_list_strategy(min_size=1, max_size=3),
    question_type=question_type_strategy(),
    difficulty=difficulty_level_strategy(),
    requested_count=st.integers(min_value=1, max_value=10)
)
@settings(max_examples=20, deadline=None)
def test_question_count_with_failures(concepts, question_type, difficulty, requested_count):
    """
    **Feature: question-paper-generation, Property 17: Question Count Conformance (With Failures)**
    
    **Validates: Requirements 7.4**
    
    When some question generation attempts fail, the result should contain
    fewer questions than requested, but never more.
    """
    # Create mock BedrockClient that fails every other call
    mock_bedrock_client = Mock(spec=BedrockClient)
    call_count = [0]
    
    def mock_invoke(*args, **kwargs):
        call_count[0] += 1
        if call_count[0] % 2 == 0:
            # Fail every other call by returning invalid JSON
            return "Invalid response that cannot be parsed"
        return create_mock_response(question_type, difficulty)
    
    mock_bedrock_client.invoke_with_text.side_effect = mock_invoke
    
    # Create generator with mock client
    generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
    
    # Generate questions
    questions = generator.generate_questions(
        concepts=concepts,
        question_type=question_type,
        difficulty=difficulty,
        count=requested_count
    )
    
    # Property: Number of questions should never exceed requested count
    assert len(questions) <= requested_count, \
        f"Generated {len(questions)} questions, but only {requested_count} were requested"


@pytest.mark.property
@given(
    concepts=concept_list_strategy(min_size=1, max_size=5),
    question_type=question_type_strategy(),
    difficulty=difficulty_level_strategy(),
    requested_count=st.integers(min_value=1, max_value=20)
)
@settings(max_examples=20, deadline=None)
def test_question_count_upper_bound(concepts, question_type, difficulty, requested_count):
    """
    **Feature: question-paper-generation, Property 17: Question Count Conformance (Upper Bound)**
    
    **Validates: Requirements 7.4**
    
    The number of generated questions should NEVER exceed the requested count,
    regardless of how many concepts are available.
    """
    # Create mock BedrockClient
    mock_bedrock_client = Mock(spec=BedrockClient)
    mock_bedrock_client.invoke_with_text.return_value = create_mock_response(
        question_type, difficulty
    )
    
    # Create generator with mock client
    generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
    
    # Generate questions
    questions = generator.generate_questions(
        concepts=concepts,
        question_type=question_type,
        difficulty=difficulty,
        count=requested_count
    )
    
    # Property: STRICT upper bound - never exceed requested count
    assert len(questions) <= requested_count, \
        f"VIOLATION: Generated {len(questions)} questions exceeds requested {requested_count}"


@pytest.mark.property
@given(
    concept=concept_strategy(),
    question_types=st.lists(question_type_strategy(), min_size=1, max_size=3, unique=True),
    difficulty=difficulty_level_strategy()
)
@settings(max_examples=20, deadline=None)
def test_generate_by_type_count(concept, question_types, difficulty):
    """
    **Feature: question-paper-generation, Property 17: Question Count Conformance (By Type)**
    
    **Validates: Requirements 7.4**
    
    When generating questions of multiple types from a single concept,
    the number of questions should not exceed the number of requested types.
    """
    # Create mock BedrockClient
    mock_bedrock_client = Mock(spec=BedrockClient)
    
    # Return appropriate response for each question type
    call_count = [0]
    
    def mock_invoke(*args, **kwargs):
        idx = call_count[0] % len(question_types)
        call_count[0] += 1
        return create_mock_response(question_types[idx], difficulty)
    
    mock_bedrock_client.invoke_with_text.side_effect = mock_invoke
    
    # Create generator with mock client
    generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
    
    # Generate questions of multiple types
    questions = generator.generate_by_type(
        concept=concept,
        question_types=question_types,
        difficulty=difficulty
    )
    
    # Property: Number of questions should not exceed number of types requested
    assert len(questions) <= len(question_types), \
        f"Generated {len(questions)} questions for {len(question_types)} types"


# =============================================================================
# Property 18: Multiple Choice Option Validity
# =============================================================================

def create_mcq_response_with_options(
    difficulty: DifficultyLevel,
    options: Dict[str, str],
    correct_answer: str
) -> str:
    """
    Create a mock MCQ JSON response with specific options.
    
    Args:
        difficulty: The difficulty level
        options: Dictionary of options (A, B, C, D -> option text)
        correct_answer: The correct answer letter (A, B, C, or D)
    
    Returns:
        JSON string representing a valid MCQ response
    """
    return json.dumps({
        "question_text": f"What is the main concept being tested at {difficulty.value} level?",
        "options": options,
        "correct_answer": correct_answer,
        "explanation": "This is the explanation for the correct answer."
    })


@pytest.mark.property
@given(
    concept=concept_strategy(),
    difficulty=difficulty_level_strategy()
)
@settings(max_examples=20, deadline=None)
def test_mcq_options_all_distinct(concept, difficulty):
    """
    **Feature: question-paper-generation, Property 18: Multiple Choice Option Validity**
    
    **Validates: Requirements 7.5**
    
    For any MCQ generated, all options must be distinct (no duplicates).
    This ensures that students have clear, unambiguous choices.
    """
    question_type = QuestionType.MULTIPLE_CHOICE
    
    # Create mock BedrockClient with valid MCQ response
    mock_bedrock_client = Mock(spec=BedrockClient)
    mock_bedrock_client.invoke_with_text.return_value = create_mcq_response(
        question_type, difficulty
    )
    
    # Create generator with mock client
    generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
    
    # Generate an MCQ
    question = generator.generate_question(
        concept=concept,
        question_type=question_type,
        difficulty=difficulty
    )
    
    # Property: If MCQ was generated, all options must be distinct
    if question is not None and question.options is not None:
        # Check that all options are distinct
        options_set = set(question.options)
        assert len(options_set) == len(question.options), \
            f"MCQ has duplicate options: {question.options}"


@pytest.mark.property
@given(
    concept=concept_strategy(),
    difficulty=difficulty_level_strategy()
)
@settings(max_examples=20, deadline=None)
def test_mcq_correct_answer_in_options(concept, difficulty):
    """
    **Feature: question-paper-generation, Property 18: Multiple Choice Option Validity**
    
    **Validates: Requirements 7.5**
    
    For any MCQ generated, the correct answer must be one of the options.
    This ensures that the question has a valid, selectable correct answer.
    """
    question_type = QuestionType.MULTIPLE_CHOICE
    
    # Create mock BedrockClient with valid MCQ response
    mock_bedrock_client = Mock(spec=BedrockClient)
    mock_bedrock_client.invoke_with_text.return_value = create_mcq_response(
        question_type, difficulty
    )
    
    # Create generator with mock client
    generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
    
    # Generate an MCQ
    question = generator.generate_question(
        concept=concept,
        question_type=question_type,
        difficulty=difficulty
    )
    
    # Property: If MCQ was generated with answer_key, it must be in options
    if question is not None and question.options is not None and question.answer_key is not None:
        # The answer_key should be one of the options
        assert question.answer_key in question.options, \
            f"Correct answer '{question.answer_key}' not found in options: {question.options}"


@pytest.mark.property
@given(
    concept=concept_strategy(),
    difficulty=difficulty_level_strategy()
)
@settings(max_examples=20, deadline=None)
def test_mcq_minimum_options_count(concept, difficulty):
    """
    **Feature: question-paper-generation, Property 18: Multiple Choice Option Validity**
    
    **Validates: Requirements 7.5**
    
    For any MCQ generated, there must be at least 2 options (preferably 4).
    This ensures that MCQs provide meaningful choices for students.
    """
    question_type = QuestionType.MULTIPLE_CHOICE
    
    # Create mock BedrockClient with valid MCQ response
    mock_bedrock_client = Mock(spec=BedrockClient)
    mock_bedrock_client.invoke_with_text.return_value = create_mcq_response(
        question_type, difficulty
    )
    
    # Create generator with mock client
    generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
    
    # Generate an MCQ
    question = generator.generate_question(
        concept=concept,
        question_type=question_type,
        difficulty=difficulty
    )
    
    # Property: If MCQ was generated, it must have at least 2 options
    if question is not None:
        assert question.options is not None, \
            "MCQ must have options"
        assert len(question.options) >= 2, \
            f"MCQ must have at least 2 options, got {len(question.options)}"


@pytest.mark.property
@given(
    concept=concept_strategy(),
    difficulty=difficulty_level_strategy()
)
@settings(max_examples=20, deadline=None)
def test_mcq_options_non_empty_strings(concept, difficulty):
    """
    **Feature: question-paper-generation, Property 18: Multiple Choice Option Validity**
    
    **Validates: Requirements 7.5**
    
    For any MCQ generated, all options must be non-empty strings.
    This ensures that each option provides meaningful content for students.
    """
    question_type = QuestionType.MULTIPLE_CHOICE
    
    # Create mock BedrockClient with valid MCQ response
    mock_bedrock_client = Mock(spec=BedrockClient)
    mock_bedrock_client.invoke_with_text.return_value = create_mcq_response(
        question_type, difficulty
    )
    
    # Create generator with mock client
    generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
    
    # Generate an MCQ
    question = generator.generate_question(
        concept=concept,
        question_type=question_type,
        difficulty=difficulty
    )
    
    # Property: If MCQ was generated, all options must be non-empty strings
    if question is not None and question.options is not None:
        for i, option in enumerate(question.options):
            assert option is not None, \
                f"Option {i} should not be None"
            assert isinstance(option, str), \
                f"Option {i} should be a string, got {type(option)}"
            assert option.strip(), \
                f"Option {i} should not be empty or whitespace"


@pytest.mark.property
@given(
    concept=concept_strategy(),
    difficulty=difficulty_level_strategy()
)
@settings(max_examples=20, deadline=None)
def test_mcq_options_comprehensive_validity(concept, difficulty):
    """
    **Feature: question-paper-generation, Property 18: Multiple Choice Option Validity (Comprehensive)**
    
    **Validates: Requirements 7.5**
    
    Comprehensive test that validates ALL MCQ option requirements:
    1. All options must be distinct (no duplicates)
    2. The correct answer must be one of the options
    3. There must be at least 2 options (preferably 4)
    4. All options must be non-empty strings
    
    This test combines all MCQ validity checks into a single comprehensive property.
    """
    question_type = QuestionType.MULTIPLE_CHOICE
    
    # Create mock BedrockClient with valid MCQ response
    mock_bedrock_client = Mock(spec=BedrockClient)
    mock_bedrock_client.invoke_with_text.return_value = create_mcq_response(
        question_type, difficulty
    )
    
    # Create generator with mock client
    generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
    
    # Generate an MCQ
    question = generator.generate_question(
        concept=concept,
        question_type=question_type,
        difficulty=difficulty
    )
    
    # Property: If MCQ was generated, validate all option requirements
    if question is not None:
        # Requirement 1: Must have options
        assert question.options is not None, \
            "MCQ must have options"
        
        # Requirement 2: At least 2 options (preferably 4)
        assert len(question.options) >= 2, \
            f"MCQ must have at least 2 options, got {len(question.options)}"
        
        # Requirement 3: All options must be non-empty strings
        for i, option in enumerate(question.options):
            assert option is not None, \
                f"Option {i} should not be None"
            assert isinstance(option, str), \
                f"Option {i} should be a string, got {type(option)}"
            assert option.strip(), \
                f"Option {i} should not be empty or whitespace"
        
        # Requirement 4: All options must be distinct
        options_set = set(question.options)
        assert len(options_set) == len(question.options), \
            f"MCQ has duplicate options: {question.options}"
        
        # Requirement 5: If answer_key exists, it must be in options
        if question.answer_key is not None:
            assert question.answer_key in question.options, \
                f"Correct answer '{question.answer_key}' not found in options: {question.options}"


@pytest.mark.property
@given(
    concepts=concept_list_strategy(min_size=1, max_size=3),
    difficulty=difficulty_level_strategy(),
    count=st.integers(min_value=1, max_value=5)
)
@settings(max_examples=20, deadline=None)
def test_mcq_options_validity_batch(concepts, difficulty, count):
    """
    **Feature: question-paper-generation, Property 18: Multiple Choice Option Validity (Batch)**
    
    **Validates: Requirements 7.5**
    
    When generating multiple MCQs, ALL generated questions must have valid options:
    1. All options must be distinct (no duplicates)
    2. The correct answer must be one of the options
    3. There must be at least 2 options (preferably 4)
    4. All options must be non-empty strings
    """
    question_type = QuestionType.MULTIPLE_CHOICE
    
    # Create mock BedrockClient with valid MCQ response
    mock_bedrock_client = Mock(spec=BedrockClient)
    mock_bedrock_client.invoke_with_text.return_value = create_mcq_response(
        question_type, difficulty
    )
    
    # Create generator with mock client
    generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
    
    # Generate multiple MCQs
    questions = generator.generate_questions(
        concepts=concepts,
        question_type=question_type,
        difficulty=difficulty,
        count=count
    )
    
    # Property: ALL generated MCQs must have valid options
    for i, question in enumerate(questions):
        # Must have options
        assert question.options is not None, \
            f"MCQ {i} must have options"
        
        # At least 2 options
        assert len(question.options) >= 2, \
            f"MCQ {i} must have at least 2 options, got {len(question.options)}"
        
        # All options must be non-empty strings
        for j, option in enumerate(question.options):
            assert option is not None, \
                f"MCQ {i} option {j} should not be None"
            assert isinstance(option, str), \
                f"MCQ {i} option {j} should be a string"
            assert option.strip(), \
                f"MCQ {i} option {j} should not be empty"
        
        # All options must be distinct
        options_set = set(question.options)
        assert len(options_set) == len(question.options), \
            f"MCQ {i} has duplicate options: {question.options}"
        
        # If answer_key exists, it must be in options
        if question.answer_key is not None:
            assert question.answer_key in question.options, \
                f"MCQ {i} correct answer '{question.answer_key}' not in options"


@pytest.mark.property
@given(
    concept=concept_strategy(),
    difficulty=difficulty_level_strategy()
)
@settings(max_examples=20, deadline=None)
def test_mcq_distractor_validity(concept, difficulty):
    """
    **Feature: question-paper-generation, Property 18: Multiple Choice Option Validity (Distractors)**
    
    **Validates: Requirements 7.5**
    
    When generating distractors for MCQs:
    1. All distractors must be distinct from each other
    2. All distractors must be distinct from the correct answer
    3. All distractors must be non-empty strings
    
    This tests the create_distractors method specifically.
    """
    # Create mock BedrockClient that returns valid distractor response
    mock_bedrock_client = Mock(spec=BedrockClient)
    
    distractor_response = json.dumps({
        "distractors": [
            "First distractor - a plausible wrong answer",
            "Second distractor - another wrong answer",
            "Third distractor - final wrong answer"
        ],
        "explanations": [
            "Why distractor 1 is wrong",
            "Why distractor 2 is wrong",
            "Why distractor 3 is wrong"
        ]
    })
    
    mock_bedrock_client.invoke_with_text.return_value = distractor_response
    
    # Create generator with mock client
    generator = QuestionGenerator(bedrock_client=mock_bedrock_client)
    
    # Generate distractors
    question_text = "What is the main concept?"
    correct_answer = "The correct answer text"
    
    distractors = generator.create_distractors(
        question_text=question_text,
        correct_answer=correct_answer,
        concept=concept,
        related_concepts=[],
        count=3
    )
    
    # Property: All distractors must be valid
    if distractors:
        # All distractors must be non-empty strings
        for i, distractor in enumerate(distractors):
            assert distractor is not None, \
                f"Distractor {i} should not be None"
            assert isinstance(distractor, str), \
                f"Distractor {i} should be a string"
            assert distractor.strip(), \
                f"Distractor {i} should not be empty"
        
        # All distractors must be distinct from each other
        distractors_set = set(distractors)
        assert len(distractors_set) == len(distractors), \
            f"Distractors have duplicates: {distractors}"
        
        # All distractors must be distinct from correct answer
        for distractor in distractors:
            assert distractor.lower() != correct_answer.lower(), \
                f"Distractor '{distractor}' matches correct answer '{correct_answer}'"
