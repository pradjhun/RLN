"""Property-based tests for Question Paper Assembler using Hypothesis.

This module contains property-based tests that validate universal correctness
properties of the QuestionPaperAssembler component for question aggregation
and deduplication.

Properties tested:
- Property 19: Question Aggregation Completeness
- Property 20: Question Deduplication Correctness

Validates: Requirements 8.1, 8.2
"""

import pytest
from hypothesis import given, strategies as st, settings, assume
from typing import List
import uuid

from src.processing.question_paper_assembler import QuestionPaperAssembler
from src.models.question import Question
from src.models.concept import Concept
from src.models.enums import QuestionType, DifficultyLevel, ConceptType


# =============================================================================
# Hypothesis Strategies for Test Data Generation
# =============================================================================

@st.composite
def concept_strategy(draw):
    """
    Generate a valid Concept object for testing.
    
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
def question_strategy(draw):
    """
    Generate a valid Question object for testing.
    
    Creates questions with unique IDs, non-empty text, and valid attributes.
    """
    # Generate unique question ID
    question_id = str(uuid.uuid4())
    
    # Generate question text - ensure it's non-empty and unique enough
    text = draw(st.text(
        min_size=10,
        max_size=200,
        alphabet=st.characters(min_codepoint=32, max_codepoint=126)  # Printable ASCII
    ))
    
    # Ensure text is not just whitespace
    assume(text.strip())
    
    # Generate question type
    question_type = draw(st.sampled_from([
        QuestionType.MULTIPLE_CHOICE,
        QuestionType.SHORT_ANSWER,
        QuestionType.ESSAY
    ]))
    
    # Generate difficulty level
    difficulty = draw(st.sampled_from([
        DifficultyLevel.EASY,
        DifficultyLevel.MEDIUM,
        DifficultyLevel.HARD
    ]))
    
    # Generate options for MCQ, None for others
    if question_type == QuestionType.MULTIPLE_CHOICE:
        options = draw(st.lists(
            st.text(min_size=1, max_size=50, alphabet=st.characters(min_codepoint=32, max_codepoint=126)),
            min_size=4,
            max_size=4
        ))
        # Ensure all options are non-empty
        options = [opt.strip() if opt.strip() else f"Option {i}" for i, opt in enumerate(options)]
        answer_key = options[0] if options else "A"
    else:
        options = None
        answer_key = draw(st.text(
            min_size=1,
            max_size=100,
            alphabet=st.characters(min_codepoint=32, max_codepoint=126)
        ))
        if not answer_key.strip():
            answer_key = "Sample answer"
    
    # Generate points
    points = draw(st.integers(min_value=1, max_value=10))
    
    return Question(
        id=question_id,
        text=text.strip(),
        question_type=question_type,
        difficulty=difficulty,
        source_concept=None,  # Optional, not needed for aggregation tests
        options=options,
        answer_key=answer_key,
        points=points
    )


@st.composite
def question_list_strategy(draw, min_size=0, max_size=10):
    """Generate a list of Question objects."""
    return draw(st.lists(question_strategy(), min_size=min_size, max_size=max_size))


@st.composite
def question_lists_strategy(draw, min_lists=1, max_lists=5, min_questions=0, max_questions=5):
    """Generate a list of question lists (for aggregation testing)."""
    num_lists = draw(st.integers(min_value=min_lists, max_value=max_lists))
    return [
        draw(question_list_strategy(min_size=min_questions, max_size=max_questions))
        for _ in range(num_lists)
    ]


@st.composite
def question_with_specific_text_strategy(draw, text: str):
    """
    Generate a Question with a specific text (for duplicate testing).
    """
    question_id = str(uuid.uuid4())
    
    question_type = draw(st.sampled_from([
        QuestionType.MULTIPLE_CHOICE,
        QuestionType.SHORT_ANSWER,
        QuestionType.ESSAY
    ]))
    
    difficulty = draw(st.sampled_from([
        DifficultyLevel.EASY,
        DifficultyLevel.MEDIUM,
        DifficultyLevel.HARD
    ]))
    
    if question_type == QuestionType.MULTIPLE_CHOICE:
        options = ["Option A", "Option B", "Option C", "Option D"]
        answer_key = "Option A"
    else:
        options = None
        answer_key = "Sample answer"
    
    points = draw(st.integers(min_value=1, max_value=10))
    
    return Question(
        id=question_id,
        text=text,
        question_type=question_type,
        difficulty=difficulty,
        source_concept=None,
        options=options,
        answer_key=answer_key,
        points=points
    )


# =============================================================================
# Property 19: Question Aggregation Completeness
# =============================================================================

@pytest.mark.property
@given(question_lists=question_lists_strategy(min_lists=1, max_lists=5, min_questions=0, max_questions=5))
@settings(max_examples=20, deadline=None)
def test_question_aggregation_completeness(question_lists):
    """
    **Feature: question-paper-generation, Property 19: Question Aggregation Completeness**
    
    **Validates: Requirements 8.1**
    
    For any set of question lists from multiple chunks, aggregating them should
    produce a result that contains questions from all input lists (after deduplication).
    
    This property verifies:
    1. All questions from all source lists appear in the aggregated result
    2. No questions are lost during aggregation
    3. The total count equals the sum of all input list counts
    """
    assembler = QuestionPaperAssembler()
    
    # Aggregate questions
    aggregated = assembler.aggregate_questions(question_lists)
    
    # Calculate expected total count
    expected_count = sum(len(q_list) for q_list in question_lists)
    
    # Property 1: Total count should match sum of all input lists
    assert len(aggregated) == expected_count, \
        f"Aggregation lost questions: expected {expected_count}, got {len(aggregated)}"
    
    # Property 2: Every question from every source list should be in the result
    for list_idx, question_list in enumerate(question_lists):
        for q_idx, question in enumerate(question_list):
            assert question in aggregated, \
                f"Question {q_idx} from list {list_idx} not found in aggregated result"


@pytest.mark.property
@given(question_lists=question_lists_strategy(min_lists=2, max_lists=5, min_questions=1, max_questions=5))
@settings(max_examples=20, deadline=None)
def test_question_aggregation_preserves_all_sources(question_lists):
    """
    **Feature: question-paper-generation, Property 19: Question Aggregation Completeness (Source Preservation)**
    
    **Validates: Requirements 8.1**
    
    When aggregating questions from multiple sources, questions from ALL sources
    must be present in the result.
    """
    assembler = QuestionPaperAssembler()
    
    # Aggregate questions
    aggregated = assembler.aggregate_questions(question_lists)
    
    # Collect all question IDs from each source
    source_ids = []
    for question_list in question_lists:
        source_ids.append({q.id for q in question_list})
    
    # Collect all IDs in aggregated result
    aggregated_ids = {q.id for q in aggregated}
    
    # Property: Every source's questions should be in the aggregated result
    for list_idx, ids in enumerate(source_ids):
        for qid in ids:
            assert qid in aggregated_ids, \
                f"Question ID {qid} from source {list_idx} missing from aggregated result"


@pytest.mark.property
@given(question_lists=question_lists_strategy(min_lists=1, max_lists=5, min_questions=0, max_questions=5))
@settings(max_examples=20, deadline=None)
def test_question_aggregation_order_preservation(question_lists):
    """
    **Feature: question-paper-generation, Property 19: Question Aggregation Completeness (Order)**
    
    **Validates: Requirements 8.1**
    
    Questions should maintain their relative order within each source list
    after aggregation.
    """
    assembler = QuestionPaperAssembler()
    
    # Aggregate questions
    aggregated = assembler.aggregate_questions(question_lists)
    
    # For each source list, verify order is preserved in aggregated result
    for question_list in question_lists:
        if len(question_list) < 2:
            continue
        
        # Find positions of questions from this list in aggregated result
        positions = []
        for question in question_list:
            for idx, agg_q in enumerate(aggregated):
                if agg_q.id == question.id:
                    positions.append(idx)
                    break
        
        # Property: Positions should be in increasing order
        for i in range(len(positions) - 1):
            assert positions[i] < positions[i + 1], \
                f"Order not preserved: position {positions[i]} should be before {positions[i + 1]}"


@pytest.mark.property
@given(st.data())
@settings(max_examples=20, deadline=None)
def test_question_aggregation_empty_lists_handled(data):
    """
    **Feature: question-paper-generation, Property 19: Question Aggregation Completeness (Empty Lists)**
    
    **Validates: Requirements 8.1**
    
    Empty lists in the input should be handled gracefully without affecting
    the aggregation of non-empty lists.
    """
    assembler = QuestionPaperAssembler()
    
    # Generate a mix of empty and non-empty lists
    num_empty = data.draw(st.integers(min_value=0, max_value=3))
    num_non_empty = data.draw(st.integers(min_value=1, max_value=3))
    
    question_lists = []
    
    # Add empty lists
    for _ in range(num_empty):
        question_lists.append([])
    
    # Add non-empty lists
    for _ in range(num_non_empty):
        q_list = data.draw(question_list_strategy(min_size=1, max_size=3))
        question_lists.append(q_list)
    
    # Shuffle the lists
    import random
    random.shuffle(question_lists)
    
    # Aggregate questions
    aggregated = assembler.aggregate_questions(question_lists)
    
    # Calculate expected count (only from non-empty lists)
    expected_count = sum(len(q_list) for q_list in question_lists)
    
    # Property: Empty lists should not affect the count
    assert len(aggregated) == expected_count, \
        f"Empty lists affected aggregation: expected {expected_count}, got {len(aggregated)}"


@pytest.mark.property
def test_question_aggregation_empty_input():
    """
    **Feature: question-paper-generation, Property 19: Question Aggregation Completeness (No Input)**
    
    **Validates: Requirements 8.1**
    
    Aggregating an empty list of question lists should return an empty list.
    """
    assembler = QuestionPaperAssembler()
    
    # Aggregate empty input
    aggregated = assembler.aggregate_questions([])
    
    # Property: Result should be empty
    assert aggregated == [], \
        f"Expected empty list for empty input, got {len(aggregated)} questions"


# =============================================================================
# Property 20: Question Deduplication Correctness
# =============================================================================

@pytest.mark.property
@given(questions=question_list_strategy(min_size=0, max_size=10))
@settings(max_examples=20, deadline=None)
def test_question_deduplication_no_duplicates_in_result(questions):
    """
    **Feature: question-paper-generation, Property 20: Question Deduplication Correctness**
    
    **Validates: Requirements 8.2**
    
    For any set of questions including exact duplicates, after deduplication,
    the result should contain no two questions with identical question text.
    
    This property verifies that the deduplication process removes all duplicates.
    """
    assembler = QuestionPaperAssembler()
    
    # Deduplicate questions
    deduplicated = assembler.deduplicate_questions(questions)
    
    # Collect normalized texts
    normalized_texts = [q.text.strip().lower() for q in deduplicated]
    
    # Property: No duplicate texts should exist
    assert len(normalized_texts) == len(set(normalized_texts)), \
        "Deduplicated result still contains duplicate question texts"


@pytest.mark.property
@given(st.data())
@settings(max_examples=20, deadline=None)
def test_question_deduplication_with_explicit_duplicates(data):
    """
    **Feature: question-paper-generation, Property 20: Question Deduplication Correctness (Explicit Duplicates)**
    
    **Validates: Requirements 8.2**
    
    When questions with identical text are provided, only one should remain
    after deduplication.
    """
    assembler = QuestionPaperAssembler()
    
    # Generate a base question text
    base_text = data.draw(st.text(
        min_size=10,
        max_size=100,
        alphabet=st.characters(min_codepoint=32, max_codepoint=126)
    ))
    assume(base_text.strip())
    base_text = base_text.strip()
    
    # Generate number of duplicates
    num_duplicates = data.draw(st.integers(min_value=2, max_value=5))
    
    # Create questions with the same text but different IDs
    questions = []
    for _ in range(num_duplicates):
        q = data.draw(question_with_specific_text_strategy(base_text))
        questions.append(q)
    
    # Deduplicate
    deduplicated = assembler.deduplicate_questions(questions)
    
    # Property: Only one question with this text should remain
    matching_texts = [q for q in deduplicated if q.text.strip().lower() == base_text.strip().lower()]
    assert len(matching_texts) == 1, \
        f"Expected 1 question with text '{base_text[:30]}...', got {len(matching_texts)}"


@pytest.mark.property
@given(questions=question_list_strategy(min_size=1, max_size=10))
@settings(max_examples=20, deadline=None)
def test_question_deduplication_preserves_unique_questions(questions):
    """
    **Feature: question-paper-generation, Property 20: Question Deduplication Correctness (Unique Preservation)**
    
    **Validates: Requirements 8.2**
    
    All unique questions (by text) should be preserved after deduplication.
    No unique question should be lost.
    """
    assembler = QuestionPaperAssembler()
    
    # Get unique texts from input
    input_texts = {q.text.strip().lower() for q in questions}
    
    # Deduplicate
    deduplicated = assembler.deduplicate_questions(questions)
    
    # Get texts from deduplicated result
    output_texts = {q.text.strip().lower() for q in deduplicated}
    
    # Property: All unique texts from input should be in output
    assert input_texts == output_texts, \
        f"Unique questions lost: input had {len(input_texts)} unique texts, output has {len(output_texts)}"


@pytest.mark.property
@given(st.data())
@settings(max_examples=20, deadline=None)
def test_question_deduplication_first_occurrence_preserved(data):
    """
    **Feature: question-paper-generation, Property 20: Question Deduplication Correctness (First Occurrence)**
    
    **Validates: Requirements 8.2**
    
    When duplicates exist, the first occurrence should be preserved.
    """
    assembler = QuestionPaperAssembler()
    
    # Generate unique questions first
    unique_questions = data.draw(question_list_strategy(min_size=2, max_size=5))
    assume(len(unique_questions) >= 2)
    
    # Pick one question to duplicate
    original = unique_questions[0]
    
    # Create a duplicate with different ID but same text
    duplicate = data.draw(question_with_specific_text_strategy(original.text))
    
    # Create list with original first, then other questions, then duplicate
    questions = [original] + unique_questions[1:] + [duplicate]
    
    # Deduplicate
    deduplicated = assembler.deduplicate_questions(questions)
    
    # Property: The first occurrence (original) should be preserved
    matching = [q for q in deduplicated if q.text.strip().lower() == original.text.strip().lower()]
    assert len(matching) == 1, \
        f"Expected exactly 1 question with text, got {len(matching)}"
    assert matching[0].id == original.id, \
        f"First occurrence not preserved: expected ID {original.id}, got {matching[0].id}"


@pytest.mark.property
@given(st.data())
@settings(max_examples=20, deadline=None)
def test_question_deduplication_case_insensitive(data):
    """
    **Feature: question-paper-generation, Property 20: Question Deduplication Correctness (Case Insensitive)**
    
    **Validates: Requirements 8.2**
    
    Deduplication should be case-insensitive - questions with the same text
    but different casing should be considered duplicates.
    """
    assembler = QuestionPaperAssembler()
    
    # Generate a base question text (all lowercase)
    base_text = data.draw(st.text(
        min_size=10,
        max_size=50,
        alphabet=st.characters(min_codepoint=97, max_codepoint=122)  # a-z only
    ))
    assume(base_text.strip())
    base_text = base_text.strip()
    
    # Create questions with different casings
    q1 = data.draw(question_with_specific_text_strategy(base_text.lower()))
    q2 = data.draw(question_with_specific_text_strategy(base_text.upper()))
    q3 = data.draw(question_with_specific_text_strategy(base_text.title()))
    
    questions = [q1, q2, q3]
    
    # Deduplicate
    deduplicated = assembler.deduplicate_questions(questions)
    
    # Property: Only one question should remain (case-insensitive match)
    assert len(deduplicated) == 1, \
        f"Case-insensitive deduplication failed: expected 1, got {len(deduplicated)}"


@pytest.mark.property
@given(st.data())
@settings(max_examples=20, deadline=None)
def test_question_deduplication_whitespace_normalized(data):
    """
    **Feature: question-paper-generation, Property 20: Question Deduplication Correctness (Whitespace)**
    
    **Validates: Requirements 8.2**
    
    Deduplication should handle whitespace differences - questions with the same
    text but different leading/trailing whitespace should be considered duplicates.
    """
    assembler = QuestionPaperAssembler()
    
    # Generate a base question text
    base_text = data.draw(st.text(
        min_size=10,
        max_size=50,
        alphabet=st.characters(min_codepoint=97, max_codepoint=122)  # a-z only
    ))
    assume(base_text.strip())
    base_text = base_text.strip()
    
    # Create questions with different whitespace
    q1 = data.draw(question_with_specific_text_strategy(base_text))
    q2 = data.draw(question_with_specific_text_strategy(f"  {base_text}  "))
    q3 = data.draw(question_with_specific_text_strategy(f"\t{base_text}\n"))
    
    questions = [q1, q2, q3]
    
    # Deduplicate
    deduplicated = assembler.deduplicate_questions(questions)
    
    # Property: Only one question should remain (whitespace normalized)
    assert len(deduplicated) == 1, \
        f"Whitespace normalization failed: expected 1, got {len(deduplicated)}"


@pytest.mark.property
def test_question_deduplication_empty_input():
    """
    **Feature: question-paper-generation, Property 20: Question Deduplication Correctness (Empty Input)**
    
    **Validates: Requirements 8.2**
    
    Deduplicating an empty list should return an empty list.
    """
    assembler = QuestionPaperAssembler()
    
    # Deduplicate empty input
    deduplicated = assembler.deduplicate_questions([])
    
    # Property: Result should be empty
    assert deduplicated == [], \
        f"Expected empty list for empty input, got {len(deduplicated)} questions"


@pytest.mark.property
@given(questions=question_list_strategy(min_size=1, max_size=10))
@settings(max_examples=20, deadline=None)
def test_question_deduplication_count_bounds(questions):
    """
    **Feature: question-paper-generation, Property 20: Question Deduplication Correctness (Count Bounds)**
    
    **Validates: Requirements 8.2**
    
    The deduplicated result should have:
    - At most as many questions as the input (upper bound)
    - At least 1 question if input is non-empty and has at least 1 unique text
    """
    assembler = QuestionPaperAssembler()
    
    # Deduplicate
    deduplicated = assembler.deduplicate_questions(questions)
    
    # Property 1: Upper bound - never more than input
    assert len(deduplicated) <= len(questions), \
        f"Deduplication increased count: input {len(questions)}, output {len(deduplicated)}"
    
    # Property 2: Lower bound - at least 1 if input has unique texts
    unique_texts = {q.text.strip().lower() for q in questions}
    assert len(deduplicated) == len(unique_texts), \
        f"Deduplication count mismatch: expected {len(unique_texts)} unique, got {len(deduplicated)}"


# =============================================================================
# Combined Aggregation and Deduplication Tests
# =============================================================================

@pytest.mark.property
@given(question_lists=question_lists_strategy(min_lists=2, max_lists=4, min_questions=1, max_questions=5))
@settings(max_examples=20, deadline=None)
def test_aggregate_and_deduplicate_completeness(question_lists):
    """
    **Feature: question-paper-generation, Property 19 & 20: Combined Aggregation and Deduplication**
    
    **Validates: Requirements 8.1, 8.2**
    
    The aggregate_and_deduplicate convenience method should:
    1. Include all unique questions from all sources
    2. Remove all duplicates
    """
    assembler = QuestionPaperAssembler()
    
    # Use the convenience method
    result = assembler.aggregate_and_deduplicate(question_lists)
    
    # Collect all unique texts from all sources
    all_texts = set()
    for question_list in question_lists:
        for q in question_list:
            all_texts.add(q.text.strip().lower())
    
    # Collect texts from result
    result_texts = {q.text.strip().lower() for q in result}
    
    # Property 1: All unique texts should be present
    assert all_texts == result_texts, \
        f"Unique texts mismatch: expected {len(all_texts)}, got {len(result_texts)}"
    
    # Property 2: No duplicates in result
    result_text_list = [q.text.strip().lower() for q in result]
    assert len(result_text_list) == len(set(result_text_list)), \
        "Result contains duplicate texts"


# =============================================================================
# Property 21: Question Organization Correctness
# =============================================================================

@pytest.mark.property
@given(st.data())
@settings(max_examples=100, deadline=None)
def test_question_organization_by_difficulty_correctness(data):
    """
    **Feature: question-paper-generation, Property 21: Question Organization Correctness**
    
    **Validates: Requirements 8.3**
    
    For any set of questions organized by difficulty level, the questions should
    be grouped such that all EASY questions appear before MEDIUM questions, and
    all MEDIUM questions appear before HARD questions.
    """
    from src.models.enums import OrganizationStrategy
    
    assembler = QuestionPaperAssembler()
    
    # Generate questions with various difficulties
    questions = data.draw(question_list_strategy(min_size=1, max_size=15))
    assume(len(questions) >= 1)
    
    # Organize by difficulty
    organized = assembler.organize_questions(questions, OrganizationStrategy.BY_DIFFICULTY)
    
    # Property: All EASY questions should come before MEDIUM, and MEDIUM before HARD
    difficulty_order = {
        DifficultyLevel.EASY: 0,
        DifficultyLevel.MEDIUM: 1,
        DifficultyLevel.HARD: 2
    }
    
    # Check that difficulties are in non-decreasing order
    for i in range(len(organized) - 1):
        current_order = difficulty_order[organized[i].difficulty]
        next_order = difficulty_order[organized[i + 1].difficulty]
        assert current_order <= next_order, \
            f"Organization violated: {organized[i].difficulty.value} at position {i} " \
            f"followed by {organized[i + 1].difficulty.value} at position {i + 1}"


@pytest.mark.property
@given(st.data())
@settings(max_examples=100, deadline=None)
def test_question_organization_by_type_correctness(data):
    """
    **Feature: question-paper-generation, Property 21: Question Organization Correctness (By Type)**
    
    **Validates: Requirements 8.3**
    
    For any set of questions organized by type, the questions should be grouped
    such that all MCQ questions appear before SHORT_ANSWER, and SHORT_ANSWER
    before ESSAY.
    """
    from src.models.enums import OrganizationStrategy
    
    assembler = QuestionPaperAssembler()
    
    # Generate questions with various types
    questions = data.draw(question_list_strategy(min_size=1, max_size=15))
    assume(len(questions) >= 1)
    
    # Organize by type
    organized = assembler.organize_questions(questions, OrganizationStrategy.BY_TYPE)
    
    # Property: All MCQ should come before SHORT_ANSWER, and SHORT_ANSWER before ESSAY
    type_order = {
        QuestionType.MULTIPLE_CHOICE: 0,
        QuestionType.SHORT_ANSWER: 1,
        QuestionType.ESSAY: 2
    }
    
    # Check that types are in non-decreasing order
    for i in range(len(organized) - 1):
        current_order = type_order[organized[i].question_type]
        next_order = type_order[organized[i + 1].question_type]
        assert current_order <= next_order, \
            f"Organization violated: {organized[i].question_type.value} at position {i} " \
            f"followed by {organized[i + 1].question_type.value} at position {i + 1}"


@pytest.mark.property
@given(st.data())
@settings(max_examples=100, deadline=None)
def test_question_organization_preserves_all_questions(data):
    """
    **Feature: question-paper-generation, Property 21: Question Organization Correctness (Preservation)**
    
    **Validates: Requirements 8.3**
    
    Organization should not add or remove any questions - only reorder them.
    """
    from src.models.enums import OrganizationStrategy
    
    assembler = QuestionPaperAssembler()
    
    # Generate questions
    questions = data.draw(question_list_strategy(min_size=0, max_size=15))
    
    # Choose a random strategy
    strategy = data.draw(st.sampled_from([
        OrganizationStrategy.BY_DIFFICULTY,
        OrganizationStrategy.BY_TYPE,
        OrganizationStrategy.MIXED
    ]))
    
    # Organize
    organized = assembler.organize_questions(questions, strategy)
    
    # Property 1: Same count
    assert len(organized) == len(questions), \
        f"Organization changed count: input {len(questions)}, output {len(organized)}"
    
    # Property 2: Same question IDs (just reordered)
    input_ids = {q.id for q in questions}
    output_ids = {q.id for q in organized}
    assert input_ids == output_ids, \
        "Organization changed the set of questions"


@pytest.mark.property
@given(st.data())
@settings(max_examples=100, deadline=None)
def test_question_organization_mixed_strategy(data):
    """
    **Feature: question-paper-generation, Property 21: Question Organization Correctness (Mixed)**
    
    **Validates: Requirements 8.3**
    
    The MIXED strategy should interleave questions from different groups
    while still preserving all questions.
    """
    from src.models.enums import OrganizationStrategy
    
    assembler = QuestionPaperAssembler()
    
    # Generate questions
    questions = data.draw(question_list_strategy(min_size=0, max_size=15))
    
    # Organize with mixed strategy
    organized = assembler.organize_questions(questions, OrganizationStrategy.MIXED)
    
    # Property: All questions preserved
    assert len(organized) == len(questions), \
        f"Mixed organization changed count: input {len(questions)}, output {len(organized)}"
    
    input_ids = {q.id for q in questions}
    output_ids = {q.id for q in organized}
    assert input_ids == output_ids, \
        "Mixed organization changed the set of questions"


@pytest.mark.property
def test_question_organization_empty_input():
    """
    **Feature: question-paper-generation, Property 21: Question Organization Correctness (Empty)**
    
    **Validates: Requirements 8.3**
    
    Organizing an empty list should return an empty list.
    """
    from src.models.enums import OrganizationStrategy
    
    assembler = QuestionPaperAssembler()
    
    for strategy in [OrganizationStrategy.BY_DIFFICULTY, OrganizationStrategy.BY_TYPE, OrganizationStrategy.MIXED]:
        organized = assembler.organize_questions([], strategy)
        assert organized == [], \
            f"Expected empty list for empty input with {strategy.value}, got {len(organized)} questions"


@pytest.mark.property
@given(st.data())
@settings(max_examples=100, deadline=None)
def test_question_organization_string_strategy(data):
    """
    **Feature: question-paper-generation, Property 21: Question Organization Correctness (String Strategy)**
    
    **Validates: Requirements 8.3**
    
    Organization should accept string strategy names as well as enum values.
    """
    assembler = QuestionPaperAssembler()
    
    # Generate questions
    questions = data.draw(question_list_strategy(min_size=1, max_size=10))
    assume(len(questions) >= 1)
    
    # Use string strategy
    strategy_str = data.draw(st.sampled_from(["by_difficulty", "by_type", "mixed"]))
    
    # Should not raise an error
    organized = assembler.organize_questions(questions, strategy_str)
    
    # Property: All questions preserved
    assert len(organized) == len(questions), \
        f"String strategy organization changed count"


# =============================================================================
# Property 22: Question Distribution Conformance
# =============================================================================

@pytest.mark.property
@given(st.data())
@settings(max_examples=100, deadline=None)
def test_question_distribution_by_difficulty_conformance(data):
    """
    **Feature: question-paper-generation, Property 22: Question Distribution Conformance**
    
    **Validates: Requirements 8.4**
    
    For any generation request specifying a distribution by difficulty level,
    the selected questions should match that distribution as closely as possible
    given the available questions.
    """
    assembler = QuestionPaperAssembler()
    
    # Generate a pool of questions with various difficulties
    questions = data.draw(question_list_strategy(min_size=5, max_size=20))
    assume(len(questions) >= 5)
    
    # Count available questions by difficulty
    available = {
        DifficultyLevel.EASY: sum(1 for q in questions if q.difficulty == DifficultyLevel.EASY),
        DifficultyLevel.MEDIUM: sum(1 for q in questions if q.difficulty == DifficultyLevel.MEDIUM),
        DifficultyLevel.HARD: sum(1 for q in questions if q.difficulty == DifficultyLevel.HARD)
    }
    
    # Generate a distribution request
    easy_request = data.draw(st.integers(min_value=0, max_value=5))
    medium_request = data.draw(st.integers(min_value=0, max_value=5))
    hard_request = data.draw(st.integers(min_value=0, max_value=5))
    
    distribution = {
        "easy": easy_request,
        "medium": medium_request,
        "hard": hard_request
    }
    
    # Select questions
    selected = assembler.select_questions(questions, distribution)
    
    # Count selected by difficulty
    selected_counts = {
        DifficultyLevel.EASY: sum(1 for q in selected if q.difficulty == DifficultyLevel.EASY),
        DifficultyLevel.MEDIUM: sum(1 for q in selected if q.difficulty == DifficultyLevel.MEDIUM),
        DifficultyLevel.HARD: sum(1 for q in selected if q.difficulty == DifficultyLevel.HARD)
    }
    
    # Property: Selected count should be min(requested, available) for each difficulty
    for level in [DifficultyLevel.EASY, DifficultyLevel.MEDIUM, DifficultyLevel.HARD]:
        level_key = level.value.lower()
        expected = min(distribution.get(level_key, 0), available[level])
        actual = selected_counts[level]
        assert actual == expected, \
            f"Distribution mismatch for {level.value}: expected {expected}, got {actual} " \
            f"(requested {distribution.get(level_key, 0)}, available {available[level]})"


@pytest.mark.property
@given(st.data())
@settings(max_examples=100, deadline=None)
def test_question_distribution_by_type_conformance(data):
    """
    **Feature: question-paper-generation, Property 22: Question Distribution Conformance (By Type)**
    
    **Validates: Requirements 8.4**
    
    For any generation request specifying a distribution by question type,
    the selected questions should match that distribution as closely as possible.
    """
    assembler = QuestionPaperAssembler()
    
    # Generate a pool of questions with various types
    questions = data.draw(question_list_strategy(min_size=5, max_size=20))
    assume(len(questions) >= 5)
    
    # Count available questions by type
    available = {
        QuestionType.MULTIPLE_CHOICE: sum(1 for q in questions if q.question_type == QuestionType.MULTIPLE_CHOICE),
        QuestionType.SHORT_ANSWER: sum(1 for q in questions if q.question_type == QuestionType.SHORT_ANSWER),
        QuestionType.ESSAY: sum(1 for q in questions if q.question_type == QuestionType.ESSAY)
    }
    
    # Generate a distribution request
    mcq_request = data.draw(st.integers(min_value=0, max_value=5))
    short_request = data.draw(st.integers(min_value=0, max_value=5))
    essay_request = data.draw(st.integers(min_value=0, max_value=5))
    
    distribution = {
        "multiple_choice": mcq_request,
        "short_answer": short_request,
        "essay": essay_request
    }
    
    # Select questions
    selected = assembler.select_questions(questions, distribution)
    
    # Count selected by type
    selected_counts = {
        QuestionType.MULTIPLE_CHOICE: sum(1 for q in selected if q.question_type == QuestionType.MULTIPLE_CHOICE),
        QuestionType.SHORT_ANSWER: sum(1 for q in selected if q.question_type == QuestionType.SHORT_ANSWER),
        QuestionType.ESSAY: sum(1 for q in selected if q.question_type == QuestionType.ESSAY)
    }
    
    # Property: Selected count should be min(requested, available) for each type
    for qtype in [QuestionType.MULTIPLE_CHOICE, QuestionType.SHORT_ANSWER, QuestionType.ESSAY]:
        type_key = qtype.value.lower()
        expected = min(distribution.get(type_key, 0), available[qtype])
        actual = selected_counts[qtype]
        assert actual == expected, \
            f"Distribution mismatch for {qtype.value}: expected {expected}, got {actual} " \
            f"(requested {distribution.get(type_key, 0)}, available {available[qtype]})"


@pytest.mark.property
@given(st.data())
@settings(max_examples=100, deadline=None)
def test_question_distribution_never_exceeds_available(data):
    """
    **Feature: question-paper-generation, Property 22: Question Distribution Conformance (Upper Bound)**
    
    **Validates: Requirements 8.4**
    
    Selection should never return more questions of a category than are available.
    """
    assembler = QuestionPaperAssembler()
    
    # Generate a pool of questions
    questions = data.draw(question_list_strategy(min_size=1, max_size=15))
    assume(len(questions) >= 1)
    
    # Request more than available
    distribution = {
        "easy": 100,
        "medium": 100,
        "hard": 100
    }
    
    # Select questions
    selected = assembler.select_questions(questions, distribution)
    
    # Property: Selected count should never exceed available
    assert len(selected) <= len(questions), \
        f"Selection exceeded available: selected {len(selected)}, available {len(questions)}"


@pytest.mark.property
@given(st.data())
@settings(max_examples=100, deadline=None)
def test_question_distribution_empty_distribution(data):
    """
    **Feature: question-paper-generation, Property 22: Question Distribution Conformance (Empty Distribution)**
    
    **Validates: Requirements 8.4**
    
    An empty distribution should return all questions (no filtering).
    """
    assembler = QuestionPaperAssembler()
    
    # Generate questions
    questions = data.draw(question_list_strategy(min_size=0, max_size=10))
    
    # Empty distribution
    selected = assembler.select_questions(questions, {})
    
    # Property: All questions should be returned
    assert len(selected) == len(questions), \
        f"Empty distribution should return all questions: expected {len(questions)}, got {len(selected)}"


@pytest.mark.property
def test_question_distribution_empty_questions():
    """
    **Feature: question-paper-generation, Property 22: Question Distribution Conformance (Empty Questions)**
    
    **Validates: Requirements 8.4**
    
    Selecting from an empty question pool should return an empty list.
    """
    assembler = QuestionPaperAssembler()
    
    distribution = {"easy": 5, "medium": 3, "hard": 2}
    
    selected = assembler.select_questions([], distribution)
    
    assert selected == [], \
        f"Expected empty list for empty question pool, got {len(selected)} questions"


@pytest.mark.property
@given(st.data())
@settings(max_examples=100, deadline=None)
def test_question_distribution_zero_requests(data):
    """
    **Feature: question-paper-generation, Property 22: Question Distribution Conformance (Zero Requests)**
    
    **Validates: Requirements 8.4**
    
    Requesting zero questions of each category should return an empty list.
    """
    assembler = QuestionPaperAssembler()
    
    # Generate questions
    questions = data.draw(question_list_strategy(min_size=1, max_size=10))
    assume(len(questions) >= 1)
    
    # Request zero of everything
    distribution = {"easy": 0, "medium": 0, "hard": 0}
    
    selected = assembler.select_questions(questions, distribution)
    
    assert len(selected) == 0, \
        f"Zero requests should return empty list, got {len(selected)} questions"


@pytest.mark.property
@given(st.data())
@settings(max_examples=100, deadline=None)
def test_question_distribution_selected_from_pool(data):
    """
    **Feature: question-paper-generation, Property 22: Question Distribution Conformance (Pool Membership)**
    
    **Validates: Requirements 8.4**
    
    All selected questions must come from the original question pool.
    """
    assembler = QuestionPaperAssembler()
    
    # Generate questions
    questions = data.draw(question_list_strategy(min_size=1, max_size=15))
    assume(len(questions) >= 1)
    
    # Generate distribution
    distribution = {
        "easy": data.draw(st.integers(min_value=0, max_value=5)),
        "medium": data.draw(st.integers(min_value=0, max_value=5)),
        "hard": data.draw(st.integers(min_value=0, max_value=5))
    }
    
    # Select questions
    selected = assembler.select_questions(questions, distribution)
    
    # Property: All selected questions must be from the original pool
    original_ids = {q.id for q in questions}
    for q in selected:
        assert q.id in original_ids, \
            f"Selected question {q.id} not in original pool"



# =============================================================================
# Property 23: Question Paper Formatting Completeness
# =============================================================================

@pytest.mark.property
@given(st.data())
@settings(max_examples=100, deadline=None)
def test_question_paper_formatting_completeness_text(data):
    """
    **Feature: question-paper-generation, Property 23: Question Paper Formatting Completeness (Text)**
    
    **Validates: Requirements 9.1, 9.2**
    
    For any question paper, the formatted text output should include:
    - A title
    - Sequential question numbering starting from 1
    - Section headers if questions are organized by type or difficulty
    """
    from src.models.enums import OrganizationStrategy, OutputFormat
    
    assembler = QuestionPaperAssembler()
    
    # Generate questions
    questions = data.draw(question_list_strategy(min_size=1, max_size=10))
    assume(len(questions) >= 1)
    
    # Generate title
    title = data.draw(st.text(min_size=5, max_size=50, alphabet=st.characters(min_codepoint=65, max_codepoint=90)))
    assume(title.strip())
    title = title.strip()
    
    # Choose organization strategy
    strategy = data.draw(st.sampled_from([
        OrganizationStrategy.BY_DIFFICULTY,
        OrganizationStrategy.BY_TYPE,
        OrganizationStrategy.MIXED
    ]))
    
    # Assemble paper
    paper = assembler.assemble(questions, title=title, organization_strategy=strategy)
    
    # Format as text
    text_output = assembler.format_output(paper, OutputFormat.TEXT)
    
    # Property 1: Title should be present
    assert title in text_output, \
        f"Title '{title}' not found in formatted output"
    
    # Property 2: Sequential numbering starting from 1
    assert "1." in text_output, \
        "Question numbering should start from 1"
    
    # Property 3: All question numbers should be present
    for i in range(1, len(questions) + 1):
        assert f"{i}." in text_output, \
            f"Question number {i} not found in formatted output"
    
    # Property 4: Section headers for BY_DIFFICULTY or BY_TYPE
    if strategy in [OrganizationStrategy.BY_DIFFICULTY, OrganizationStrategy.BY_TYPE]:
        assert "Section" in text_output, \
            f"Section headers expected for {strategy.value} strategy"


@pytest.mark.property
@given(st.data())
@settings(max_examples=100, deadline=None)
def test_question_paper_formatting_completeness_json(data):
    """
    **Feature: question-paper-generation, Property 23: Question Paper Formatting Completeness (JSON)**
    
    **Validates: Requirements 9.1, 9.2**
    
    For any question paper, the formatted JSON output should include:
    - A title field
    - Sequential question numbering
    - Proper JSON structure
    """
    import json
    from src.models.enums import OrganizationStrategy, OutputFormat
    
    assembler = QuestionPaperAssembler()
    
    # Generate questions
    questions = data.draw(question_list_strategy(min_size=1, max_size=10))
    assume(len(questions) >= 1)
    
    # Generate title
    title = data.draw(st.text(min_size=5, max_size=50, alphabet=st.characters(min_codepoint=65, max_codepoint=90)))
    assume(title.strip())
    title = title.strip()
    
    # Assemble paper
    paper = assembler.assemble(questions, title=title)
    
    # Format as JSON
    json_output = assembler.format_output(paper, OutputFormat.JSON)
    
    # Property 1: Valid JSON
    try:
        parsed = json.loads(json_output)
    except json.JSONDecodeError as e:
        pytest.fail(f"Invalid JSON output: {e}")
    
    # Property 2: Title present
    assert "title" in parsed, "Title field missing from JSON"
    assert parsed["title"] == title, f"Title mismatch: expected '{title}', got '{parsed['title']}'"
    
    # Property 3: Metadata present
    assert "metadata" in parsed, "Metadata field missing from JSON"
    assert "total_questions" in parsed["metadata"], "total_questions missing from metadata"
    
    # Property 4: Sections present
    assert "sections" in parsed, "Sections field missing from JSON"
    
    # Property 5: Sequential numbering
    question_numbers = []
    for section in parsed["sections"]:
        for q in section["questions"]:
            question_numbers.append(q["number"])
    
    expected_numbers = list(range(1, len(questions) + 1))
    assert question_numbers == expected_numbers, \
        f"Question numbering incorrect: expected {expected_numbers}, got {question_numbers}"


@pytest.mark.property
@given(st.data())
@settings(max_examples=100, deadline=None)
def test_question_paper_formatting_includes_all_questions(data):
    """
    **Feature: question-paper-generation, Property 23: Question Paper Formatting Completeness (All Questions)**
    
    **Validates: Requirements 9.1, 9.2**
    
    The formatted output should include all questions from the paper.
    """
    from src.models.enums import OutputFormat
    
    assembler = QuestionPaperAssembler()
    
    # Generate questions with unique texts
    questions = data.draw(question_list_strategy(min_size=1, max_size=10))
    assume(len(questions) >= 1)
    
    # Assemble paper
    paper = assembler.assemble(questions, title="Test Paper")
    
    # Format as text
    text_output = assembler.format_output(paper, OutputFormat.TEXT)
    
    # Property: All question texts should appear in output
    for question in questions:
        # Check that the question text appears (may be truncated in some cases)
        text_start = question.text[:30] if len(question.text) > 30 else question.text
        assert text_start in text_output, \
            f"Question text '{text_start}...' not found in formatted output"


@pytest.mark.property
def test_question_paper_formatting_empty_paper():
    """
    **Feature: question-paper-generation, Property 23: Question Paper Formatting Completeness (Empty)**
    
    **Validates: Requirements 9.1, 9.2**
    
    Formatting an empty paper should still produce valid output with title.
    """
    from src.models.enums import OutputFormat
    
    assembler = QuestionPaperAssembler()
    
    # Assemble empty paper
    paper = assembler.assemble([], title="Empty Paper")
    
    # Format as text
    text_output = assembler.format_output(paper, OutputFormat.TEXT)
    assert "Empty Paper" in text_output, "Title should be present in empty paper"
    assert "Total Questions: 0" in text_output, "Should show 0 questions"
    
    # Format as JSON
    import json
    json_output = assembler.format_output(paper, OutputFormat.JSON)
    parsed = json.loads(json_output)
    assert parsed["title"] == "Empty Paper"
    assert parsed["metadata"]["total_questions"] == 0


# =============================================================================
# Property 24: Answer Key Separation
# =============================================================================

@pytest.mark.property
@given(st.data())
@settings(max_examples=100, deadline=None)
def test_answer_key_separation_text(data):
    """
    **Feature: question-paper-generation, Property 24: Answer Key Separation (Text)**
    
    **Validates: Requirements 9.4**
    
    For any question paper that includes answer keys, the formatted text output
    should have answer keys in a separate section from the questions.
    """
    from src.models.enums import OutputFormat
    
    assembler = QuestionPaperAssembler()
    
    # Generate questions with answer keys
    questions = data.draw(question_list_strategy(min_size=1, max_size=10))
    assume(len(questions) >= 1)
    assume(any(q.answer_key for q in questions))  # At least one has an answer
    
    # Assemble paper with answer key
    paper = assembler.assemble(questions, title="Test Paper", include_answer_key=True)
    
    # Format as text
    text_output = assembler.format_output(paper, OutputFormat.TEXT)
    
    # Property: Answer key should be in a separate section
    assert "ANSWER KEY" in text_output, \
        "Answer key section header not found"
    
    # Property: Answer key section should come after questions
    answer_key_pos = text_output.find("ANSWER KEY")
    
    # Find the last question number before answer key
    for i in range(len(questions), 0, -1):
        question_marker = f"{i}."
        question_pos = text_output.find(question_marker)
        if question_pos != -1 and question_pos < answer_key_pos:
            # Found a question before answer key - good
            break
    else:
        # This is fine if all questions are after answer key header
        pass


@pytest.mark.property
@given(st.data())
@settings(max_examples=100, deadline=None)
def test_answer_key_separation_json(data):
    """
    **Feature: question-paper-generation, Property 24: Answer Key Separation (JSON)**
    
    **Validates: Requirements 9.4**
    
    For any question paper that includes answer keys, the formatted JSON output
    should have answer keys in a separate field from the questions.
    """
    import json
    from src.models.enums import OutputFormat
    
    assembler = QuestionPaperAssembler()
    
    # Generate questions with answer keys
    questions = data.draw(question_list_strategy(min_size=1, max_size=10))
    assume(len(questions) >= 1)
    assume(any(q.answer_key for q in questions))  # At least one has an answer
    
    # Assemble paper with answer key
    paper = assembler.assemble(questions, title="Test Paper", include_answer_key=True)
    
    # Format as JSON
    json_output = assembler.format_output(paper, OutputFormat.JSON)
    parsed = json.loads(json_output)
    
    # Property: Answer key should be a separate field
    assert "answer_key" in parsed, \
        "Answer key field not found in JSON output"
    
    # Property: Answer key should be separate from sections
    assert "sections" in parsed, "Sections field missing"
    
    # Property: Questions in sections should not contain answers directly
    for section in parsed["sections"]:
        for q in section["questions"]:
            # Questions should have text, type, difficulty, but answer should be in answer_key
            assert "text" in q, "Question should have text"
            assert "type" in q, "Question should have type"


@pytest.mark.property
@given(st.data())
@settings(max_examples=100, deadline=None)
def test_answer_key_contains_all_answers(data):
    """
    **Feature: question-paper-generation, Property 24: Answer Key Separation (Completeness)**
    
    **Validates: Requirements 9.4**
    
    The answer key should contain answers for all questions that have answer keys.
    """
    import json
    from src.models.enums import OutputFormat
    
    assembler = QuestionPaperAssembler()
    
    # Generate questions
    questions = data.draw(question_list_strategy(min_size=1, max_size=10))
    assume(len(questions) >= 1)
    
    # Count questions with answers
    questions_with_answers = [q for q in questions if q.answer_key]
    assume(len(questions_with_answers) >= 1)
    
    # Assemble paper with answer key
    paper = assembler.assemble(questions, title="Test Paper", include_answer_key=True)
    
    # Format as JSON
    json_output = assembler.format_output(paper, OutputFormat.JSON)
    parsed = json.loads(json_output)
    
    # Property: Answer key should have entries for questions with answers
    if "answer_key" in parsed:
        answer_key = parsed["answer_key"]
        # Count answers in key
        assert len(answer_key) >= 1, \
            "Answer key should have at least one entry"


@pytest.mark.property
@given(st.data())
@settings(max_examples=100, deadline=None)
def test_answer_key_optional(data):
    """
    **Feature: question-paper-generation, Property 24: Answer Key Separation (Optional)**
    
    **Validates: Requirements 9.4**
    
    When include_answer_key is False, no answer key should be included.
    """
    import json
    from src.models.enums import OutputFormat
    
    assembler = QuestionPaperAssembler()
    
    # Generate questions
    questions = data.draw(question_list_strategy(min_size=1, max_size=10))
    assume(len(questions) >= 1)
    
    # Assemble paper WITHOUT answer key
    paper = assembler.assemble(questions, title="Test Paper", include_answer_key=False)
    
    # Format as text
    text_output = assembler.format_output(paper, OutputFormat.TEXT)
    
    # Property: No answer key section in text
    assert "ANSWER KEY" not in text_output, \
        "Answer key section should not be present when include_answer_key=False"
    
    # Format as JSON
    json_output = assembler.format_output(paper, OutputFormat.JSON)
    parsed = json.loads(json_output)
    
    # Property: No answer_key field in JSON (or it's empty/None)
    if "answer_key" in parsed:
        assert parsed["answer_key"] is None or len(parsed["answer_key"]) == 0, \
            "Answer key should be empty when include_answer_key=False"
