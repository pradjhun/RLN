"""Property-based tests for Generation Orchestrator using Hypothesis.

This module contains property-based tests that validate universal correctness
properties of the GenerationOrchestrator component for parameter validation
and job management.

Properties tested:
- Property 8: Parameter Validation Completeness
- Property 9: Parameter Round-Trip Preservation

Validates: Requirements 4.1, 4.2, 4.3
"""

import pytest
from hypothesis import given, strategies as st, settings, assume
from typing import List, Dict
import uuid

from src.application.generation_orchestrator import GenerationOrchestrator, ValidationError
from src.models.question import GenerationParams
from src.models.enums import DifficultyLevel, QuestionType, OrganizationStrategy, OutputFormat


# =============================================================================
# Hypothesis Strategies for Test Data Generation
# =============================================================================

@st.composite
def valid_difficulty_levels_strategy(draw):
    """Generate a valid non-empty list of difficulty levels."""
    levels = draw(st.lists(
        st.sampled_from([DifficultyLevel.EASY, DifficultyLevel.MEDIUM, DifficultyLevel.HARD]),
        min_size=1,
        max_size=3,
        unique=True
    ))
    return levels


@st.composite
def valid_question_types_strategy(draw):
    """Generate a valid non-empty list of question types."""
    types = draw(st.lists(
        st.sampled_from([QuestionType.MULTIPLE_CHOICE, QuestionType.SHORT_ANSWER, QuestionType.ESSAY]),
        min_size=1,
        max_size=3,
        unique=True
    ))
    return types


@st.composite
def valid_total_count_strategy(draw):
    """Generate a valid total count."""
    return draw(st.integers(min_value=1, max_value=100))


@st.composite
def valid_distribution_strategy(draw, total_count: int):
    """Generate a valid distribution that doesn't exceed total_count."""
    # Choose distribution type: by difficulty or by type
    dist_type = draw(st.sampled_from(["difficulty", "type", "none"]))
    
    if dist_type == "none":
        return {}
    
    if dist_type == "difficulty":
        keys = ["easy", "medium", "hard"]
    else:
        keys = ["multiple_choice", "short_answer", "essay"]
    
    # Generate values that sum to at most total_count
    distribution = {}
    remaining = total_count
    
    for i, key in enumerate(keys):
        if i == len(keys) - 1:
            # Last key gets remaining
            value = draw(st.integers(min_value=0, max_value=remaining))
        else:
            value = draw(st.integers(min_value=0, max_value=remaining))
        
        if value > 0:
            distribution[key] = value
            remaining -= value
    
    return distribution


@st.composite
def valid_generation_params_strategy(draw):
    """Generate valid GenerationParams."""
    difficulty_levels = draw(valid_difficulty_levels_strategy())
    question_types = draw(valid_question_types_strategy())
    total_count = draw(valid_total_count_strategy())
    distribution = draw(valid_distribution_strategy(total_count))
    
    organization_strategy = draw(st.sampled_from([
        OrganizationStrategy.BY_DIFFICULTY,
        OrganizationStrategy.BY_TYPE,
        OrganizationStrategy.MIXED
    ]))
    
    output_format = draw(st.sampled_from([OutputFormat.TEXT, OutputFormat.JSON]))
    
    return GenerationParams(
        difficulty_levels=difficulty_levels,
        question_types=question_types,
        total_count=total_count,
        distribution=distribution,
        organization_strategy=organization_strategy,
        output_format=output_format
    )


@st.composite
def invalid_params_strategy(draw):
    """Generate invalid GenerationParams for testing validation."""
    # Choose what to make invalid
    invalid_type = draw(st.sampled_from([
        "empty_difficulty",
        "empty_types",
        "negative_count",
        "excessive_count",
        "distribution_exceeds"
    ]))
    
    if invalid_type == "empty_difficulty":
        return GenerationParams(
            difficulty_levels=[],
            question_types=[QuestionType.MULTIPLE_CHOICE],
            total_count=10
        )
    elif invalid_type == "empty_types":
        return GenerationParams(
            difficulty_levels=[DifficultyLevel.EASY],
            question_types=[],
            total_count=10
        )
    elif invalid_type == "negative_count":
        return GenerationParams(
            difficulty_levels=[DifficultyLevel.EASY],
            question_types=[QuestionType.MULTIPLE_CHOICE],
            total_count=-5
        )
    elif invalid_type == "excessive_count":
        return GenerationParams(
            difficulty_levels=[DifficultyLevel.EASY],
            question_types=[QuestionType.MULTIPLE_CHOICE],
            total_count=5000  # Exceeds 1000 limit
        )
    else:  # distribution_exceeds
        return GenerationParams(
            difficulty_levels=[DifficultyLevel.EASY],
            question_types=[QuestionType.MULTIPLE_CHOICE],
            total_count=10,
            distribution={"easy": 20}  # Exceeds total_count
        )


# =============================================================================
# Property 8: Parameter Validation Completeness
# =============================================================================

@pytest.mark.property
@given(params=valid_generation_params_strategy())
@settings(max_examples=100, deadline=None)
def test_parameter_validation_accepts_valid_params(params):
    """
    **Feature: question-paper-generation, Property 8: Parameter Validation Completeness (Valid)**
    
    **Validates: Requirements 4.1, 4.2, 4.4, 4.5**
    
    For any generation request, if all parameters are valid according to the schema,
    the system should accept the request.
    """
    orchestrator = GenerationOrchestrator()
    
    # Validate params only (not book/chapters which require storage)
    errors = orchestrator._validate_generation_params(params)
    
    # Property: Valid params should produce no errors
    assert len(errors) == 0, \
        f"Valid params rejected with errors: {errors}"


@pytest.mark.property
@given(params=invalid_params_strategy())
@settings(max_examples=100, deadline=None)
def test_parameter_validation_rejects_invalid_params(params):
    """
    **Feature: question-paper-generation, Property 8: Parameter Validation Completeness (Invalid)**
    
    **Validates: Requirements 4.1, 4.2**
    
    For any generation request, if any parameter is invalid, the system should
    reject it with a descriptive error message.
    """
    orchestrator = GenerationOrchestrator()
    
    # Validate params
    errors = orchestrator._validate_generation_params(params)
    
    # Property: Invalid params should produce at least one error
    assert len(errors) > 0, \
        f"Invalid params accepted without errors: {params}"
    
    # Property: Error messages should be descriptive (non-empty strings)
    for error in errors:
        assert isinstance(error, str), "Error should be a string"
        assert len(error) > 0, "Error message should not be empty"


@pytest.mark.property
@given(st.data())
@settings(max_examples=100, deadline=None)
def test_parameter_validation_empty_book_id(data):
    """
    **Feature: question-paper-generation, Property 8: Parameter Validation Completeness (Book ID)**
    
    **Validates: Requirements 4.1, 4.2**
    
    Empty or missing book_id should be rejected with an error.
    """
    orchestrator = GenerationOrchestrator()
    
    params = data.draw(valid_generation_params_strategy())
    
    # Test with empty book_id
    is_valid, errors = orchestrator.validate_params("", [], params)
    
    # Property: Empty book_id should be rejected
    assert not is_valid, "Empty book_id should be rejected"
    assert any("book_id" in e.lower() for e in errors), \
        "Error should mention book_id"


@pytest.mark.property
@given(st.data())
@settings(max_examples=100, deadline=None)
def test_parameter_validation_difficulty_levels(data):
    """
    **Feature: question-paper-generation, Property 8: Parameter Validation Completeness (Difficulty)**
    
    **Validates: Requirements 4.4**
    
    The system should support multiple difficulty levels including easy, medium, and hard.
    """
    orchestrator = GenerationOrchestrator()
    
    # Test each valid difficulty level
    for level in [DifficultyLevel.EASY, DifficultyLevel.MEDIUM, DifficultyLevel.HARD]:
        params = GenerationParams(
            difficulty_levels=[level],
            question_types=[QuestionType.MULTIPLE_CHOICE],
            total_count=10
        )
        
        errors = orchestrator._validate_generation_params(params)
        
        # Property: Each valid difficulty level should be accepted
        assert len(errors) == 0, \
            f"Valid difficulty level {level} rejected: {errors}"


@pytest.mark.property
@given(st.data())
@settings(max_examples=100, deadline=None)
def test_parameter_validation_question_types(data):
    """
    **Feature: question-paper-generation, Property 8: Parameter Validation Completeness (Types)**
    
    **Validates: Requirements 4.5**
    
    The system should support multiple question types including MCQ, short answer, and essay.
    """
    orchestrator = GenerationOrchestrator()
    
    # Test each valid question type
    for qtype in [QuestionType.MULTIPLE_CHOICE, QuestionType.SHORT_ANSWER, QuestionType.ESSAY]:
        params = GenerationParams(
            difficulty_levels=[DifficultyLevel.EASY],
            question_types=[qtype],
            total_count=10
        )
        
        errors = orchestrator._validate_generation_params(params)
        
        # Property: Each valid question type should be accepted
        assert len(errors) == 0, \
            f"Valid question type {qtype} rejected: {errors}"


@pytest.mark.property
@given(st.data())
@settings(max_examples=100, deadline=None)
def test_parameter_validation_distribution_bounds(data):
    """
    **Feature: question-paper-generation, Property 8: Parameter Validation Completeness (Distribution)**
    
    **Validates: Requirements 4.1, 4.2**
    
    Distribution total should not exceed total_count.
    """
    orchestrator = GenerationOrchestrator()
    
    total_count = data.draw(st.integers(min_value=5, max_value=50))
    
    # Create distribution that exceeds total_count
    distribution = {
        "easy": total_count + 1
    }
    
    params = GenerationParams(
        difficulty_levels=[DifficultyLevel.EASY],
        question_types=[QuestionType.MULTIPLE_CHOICE],
        total_count=total_count,
        distribution=distribution
    )
    
    errors = orchestrator._validate_generation_params(params)
    
    # Property: Distribution exceeding total_count should be rejected
    assert len(errors) > 0, \
        "Distribution exceeding total_count should be rejected"
    assert any("distribution" in e.lower() or "exceeds" in e.lower() for e in errors), \
        "Error should mention distribution issue"


# =============================================================================
# Property 9: Parameter Round-Trip Preservation
# =============================================================================

@pytest.mark.property
@given(params=valid_generation_params_strategy())
@settings(max_examples=100, deadline=None)
def test_parameter_round_trip_in_job(params):
    """
    **Feature: question-paper-generation, Property 9: Parameter Round-Trip Preservation**
    
    **Validates: Requirements 4.3**
    
    For any valid set of generation parameters, storing them in a generation job
    and then retrieving the job should return parameters identical to the original.
    """
    orchestrator = GenerationOrchestrator()
    
    # Create a job with the params
    job = orchestrator.create_job(
        user_id="test-user",
        book_id="test-book",
        chapter_ids=["ch1", "ch2"],
        params=params
    )
    
    # Retrieve the job
    retrieved_job = orchestrator.get_job(job.id)
    
    # Property: Job should be retrievable
    assert retrieved_job is not None, "Job should be retrievable"
    
    # Property: Parameters should be preserved
    retrieved_params = retrieved_job.params
    
    assert retrieved_params.difficulty_levels == params.difficulty_levels, \
        "Difficulty levels not preserved"
    assert retrieved_params.question_types == params.question_types, \
        "Question types not preserved"
    assert retrieved_params.total_count == params.total_count, \
        "Total count not preserved"
    assert retrieved_params.distribution == params.distribution, \
        "Distribution not preserved"
    assert retrieved_params.organization_strategy == params.organization_strategy, \
        "Organization strategy not preserved"
    assert retrieved_params.output_format == params.output_format, \
        "Output format not preserved"


@pytest.mark.property
@given(st.data())
@settings(max_examples=100, deadline=None)
def test_parameter_round_trip_multiple_jobs(data):
    """
    **Feature: question-paper-generation, Property 9: Parameter Round-Trip Preservation (Multiple)**
    
    **Validates: Requirements 4.3**
    
    Multiple jobs with different parameters should each preserve their own parameters.
    """
    orchestrator = GenerationOrchestrator()
    
    # Create multiple jobs with different params
    num_jobs = data.draw(st.integers(min_value=2, max_value=5))
    jobs_and_params = []
    
    for _ in range(num_jobs):
        params = data.draw(valid_generation_params_strategy())
        job = orchestrator.create_job(
            user_id="test-user",
            book_id="test-book",
            chapter_ids=["ch1"],
            params=params
        )
        jobs_and_params.append((job.id, params))
    
    # Verify each job preserves its params
    for job_id, original_params in jobs_and_params:
        retrieved_job = orchestrator.get_job(job_id)
        
        assert retrieved_job is not None, f"Job {job_id} should be retrievable"
        assert retrieved_job.params.total_count == original_params.total_count, \
            f"Job {job_id} total_count not preserved"
        assert retrieved_job.params.difficulty_levels == original_params.difficulty_levels, \
            f"Job {job_id} difficulty_levels not preserved"


@pytest.mark.property
@given(params=valid_generation_params_strategy())
@settings(max_examples=100, deadline=None)
def test_parameter_preservation_after_job_operations(params):
    """
    **Feature: question-paper-generation, Property 9: Parameter Round-Trip Preservation (Operations)**
    
    **Validates: Requirements 4.3**
    
    Parameters should be preserved even after job status changes.
    """
    orchestrator = GenerationOrchestrator()
    
    # Create job
    job = orchestrator.create_job(
        user_id="test-user",
        book_id="test-book",
        chapter_ids=["ch1"],
        params=params
    )
    
    original_params = job.params
    
    # Cancel the job (status change)
    orchestrator.cancel_job(job.id)
    
    # Retrieve and verify params still preserved
    retrieved_job = orchestrator.get_job(job.id)
    
    assert retrieved_job.params.total_count == original_params.total_count, \
        "Parameters changed after cancellation"
    assert retrieved_job.params.difficulty_levels == original_params.difficulty_levels, \
        "Difficulty levels changed after cancellation"
    assert retrieved_job.params.question_types == original_params.question_types, \
        "Question types changed after cancellation"


# =============================================================================
# Additional Validation Tests
# =============================================================================

@pytest.mark.property
def test_validation_error_has_descriptive_message():
    """
    **Feature: question-paper-generation, Property 8: Parameter Validation Completeness (Messages)**
    
    **Validates: Requirements 4.2**
    
    Validation errors should have descriptive messages.
    """
    orchestrator = GenerationOrchestrator()
    
    # Create params with multiple issues
    params = GenerationParams(
        difficulty_levels=[],
        question_types=[],
        total_count=-1
    )
    
    errors = orchestrator._validate_generation_params(params)
    
    # Property: Should have multiple descriptive errors
    assert len(errors) >= 3, "Should detect multiple validation errors"
    
    # Property: Each error should be descriptive
    for error in errors:
        assert len(error) > 10, f"Error message too short: '{error}'"


@pytest.mark.property
@given(st.data())
@settings(max_examples=100, deadline=None)
def test_validate_and_raise_raises_on_invalid(data):
    """
    **Feature: question-paper-generation, Property 8: Parameter Validation Completeness (Raise)**
    
    **Validates: Requirements 4.1, 4.2**
    
    validate_and_raise should raise ValidationError for invalid params.
    """
    orchestrator = GenerationOrchestrator()
    
    params = data.draw(invalid_params_strategy())
    
    # Property: Should raise ValidationError
    with pytest.raises(ValidationError) as exc_info:
        orchestrator.validate_and_raise("test-book", ["ch1"], params)
    
    # Property: Exception should have message
    assert exc_info.value.message, "ValidationError should have a message"



# =============================================================================
# Property 25: Progress Monotonicity
# =============================================================================

@pytest.mark.property
@given(st.data())
@settings(max_examples=100, deadline=None)
def test_progress_monotonicity(data):
    """
    **Feature: question-paper-generation, Property 25: Progress Monotonicity**
    
    **Validates: Requirements 10.1**
    
    For any generation job, querying progress at time T1 and then at time T2
    (where T2 > T1) should return progress values P1 and P2 where P2 >= P1,
    and both values are in the range [0.0, 1.0].
    """
    from src.models.job import GenerationJob
    from src.models.enums import JobStatus
    
    orchestrator = GenerationOrchestrator()
    
    params = data.draw(valid_generation_params_strategy())
    
    # Create a job
    job = orchestrator.create_job("test-user", "test-book", ["ch1"], params)
    
    # Get initial progress
    p1 = orchestrator.get_progress(job.id)
    
    # Property: Progress should be in [0.0, 1.0]
    assert 0.0 <= p1 <= 1.0, f"Progress {p1} out of range [0.0, 1.0]"
    
    # Simulate progress updates
    progress_values = data.draw(st.lists(
        st.floats(min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False),
        min_size=1,
        max_size=10
    ))
    
    # Sort to ensure monotonic sequence
    progress_values = sorted(progress_values)
    
    previous_progress = p1
    for new_progress in progress_values:
        if new_progress >= previous_progress:
            try:
                job.update_progress(new_progress)
                current = orchestrator.get_progress(job.id)
                
                # Property: Progress should never decrease
                assert current >= previous_progress, \
                    f"Progress decreased from {previous_progress} to {current}"
                
                # Property: Progress should be in range
                assert 0.0 <= current <= 1.0, \
                    f"Progress {current} out of range"
                
                previous_progress = current
            except ValueError:
                # Progress can't decrease - this is expected behavior
                pass


@pytest.mark.property
@given(st.data())
@settings(max_examples=100, deadline=None)
def test_progress_range_bounds(data):
    """
    **Feature: question-paper-generation, Property 25: Progress Monotonicity (Bounds)**
    
    **Validates: Requirements 10.1**
    
    Progress values should always be in the range [0.0, 1.0].
    """
    orchestrator = GenerationOrchestrator()
    
    params = data.draw(valid_generation_params_strategy())
    
    # Create multiple jobs
    num_jobs = data.draw(st.integers(min_value=1, max_value=5))
    
    for _ in range(num_jobs):
        job = orchestrator.create_job("test-user", "test-book", ["ch1"], params)
        progress = orchestrator.get_progress(job.id)
        
        # Property: Progress should be in valid range
        assert 0.0 <= progress <= 1.0, \
            f"Progress {progress} out of valid range [0.0, 1.0]"


@pytest.mark.property
@given(st.data())
@settings(max_examples=100, deadline=None)
def test_progress_cannot_decrease(data):
    """
    **Feature: question-paper-generation, Property 25: Progress Monotonicity (No Decrease)**
    
    **Validates: Requirements 10.1**
    
    Attempting to decrease progress should fail or be ignored.
    """
    from src.models.job import GenerationJob
    
    orchestrator = GenerationOrchestrator()
    
    params = data.draw(valid_generation_params_strategy())
    job = orchestrator.create_job("test-user", "test-book", ["ch1"], params)
    
    # Set progress to a higher value
    high_progress = data.draw(st.floats(min_value=0.5, max_value=1.0, allow_nan=False, allow_infinity=False))
    job.update_progress(high_progress)
    
    # Try to decrease progress
    low_progress = data.draw(st.floats(min_value=0.0, max_value=0.4, allow_nan=False, allow_infinity=False))
    
    # Property: Decreasing progress should raise ValueError
    with pytest.raises(ValueError):
        job.update_progress(low_progress)
    
    # Property: Progress should remain at high value
    assert orchestrator.get_progress(job.id) == high_progress, \
        "Progress should not have decreased"


# =============================================================================
# Property 27: Job Completion Accessibility
# =============================================================================

@pytest.mark.property
@given(params=valid_generation_params_strategy())
@settings(max_examples=100, deadline=None)
def test_job_completion_accessibility(params):
    """
    **Feature: question-paper-generation, Property 27: Job Completion Accessibility**
    
    **Validates: Requirements 10.3**
    
    For any generation job that completes successfully, the job status should
    be COMPLETED, and the generated question paper should be retrievable.
    """
    from src.models.job import GenerationJob
    from src.models.question import QuestionPaper, PaperMetadata, AnswerKey
    from src.models.enums import JobStatus
    from datetime import datetime
    
    orchestrator = GenerationOrchestrator()
    
    # Create a job
    job = orchestrator.create_job("test-user", "test-book", ["ch1"], params)
    
    # Simulate completion with a result
    mock_paper = QuestionPaper(
        title="Test Paper",
        metadata=PaperMetadata(
            title="Test Paper",
            created_at=datetime.now(),
            total_questions=10,
            total_points=10
        ),
        sections=[],
        answer_key=AnswerKey()
    )
    
    job.mark_completed(mock_paper)
    
    # Retrieve the job
    retrieved_job = orchestrator.get_job(job.id)
    
    # Property: Status should be COMPLETED
    assert retrieved_job.status == JobStatus.COMPLETED, \
        f"Expected COMPLETED status, got {retrieved_job.status}"
    
    # Property: Progress should be 1.0
    assert retrieved_job.progress == 1.0, \
        f"Expected progress 1.0, got {retrieved_job.progress}"
    
    # Property: Result should be accessible
    assert retrieved_job.result is not None, \
        "Result should be accessible after completion"
    
    # Property: Result should be the question paper
    assert retrieved_job.result.title == "Test Paper", \
        "Result should be the correct question paper"


@pytest.mark.property
@given(params=valid_generation_params_strategy())
@settings(max_examples=100, deadline=None)
def test_completed_job_has_completion_timestamp(params):
    """
    **Feature: question-paper-generation, Property 27: Job Completion Accessibility (Timestamp)**
    
    **Validates: Requirements 10.3**
    
    Completed jobs should have a completion timestamp.
    """
    from src.models.question import QuestionPaper, PaperMetadata, AnswerKey
    from datetime import datetime
    
    orchestrator = GenerationOrchestrator()
    
    job = orchestrator.create_job("test-user", "test-book", ["ch1"], params)
    
    # Initially no completion timestamp
    assert job.completed_at is None, "New job should not have completion timestamp"
    
    # Complete the job
    mock_paper = QuestionPaper(
        title="Test",
        metadata=PaperMetadata(title="Test", created_at=datetime.now(), total_questions=0, total_points=0),
        sections=[]
    )
    job.mark_completed(mock_paper)
    
    # Property: Should have completion timestamp
    assert job.completed_at is not None, \
        "Completed job should have completion timestamp"
    
    # Property: Completion should be after creation
    assert job.completed_at >= job.created_at, \
        "Completion timestamp should be after creation timestamp"


# =============================================================================
# Property 28: Job Cancellation Effectiveness
# =============================================================================

@pytest.mark.property
@given(params=valid_generation_params_strategy())
@settings(max_examples=100, deadline=None)
def test_job_cancellation_effectiveness(params):
    """
    **Feature: question-paper-generation, Property 28: Job Cancellation Effectiveness**
    
    **Validates: Requirements 10.4**
    
    For any generation job that is currently running, calling the cancel operation
    should transition the job to a CANCELLED state.
    """
    from src.models.enums import JobStatus
    
    orchestrator = GenerationOrchestrator()
    
    # Create a job (starts in PENDING state)
    job = orchestrator.create_job("test-user", "test-book", ["ch1"], params)
    
    # Property: Initial state should be PENDING
    assert job.status == JobStatus.PENDING, \
        f"Expected PENDING status, got {job.status}"
    
    # Cancel the job
    result = orchestrator.cancel_job(job.id)
    
    # Property: Cancel should succeed
    assert result is True, "Cancel should succeed for pending job"
    
    # Property: Status should be CANCELLED
    retrieved = orchestrator.get_job(job.id)
    assert retrieved.status == JobStatus.CANCELLED, \
        f"Expected CANCELLED status, got {retrieved.status}"


@pytest.mark.property
@given(params=valid_generation_params_strategy())
@settings(max_examples=100, deadline=None)
def test_cancelled_job_cannot_be_cancelled_again(params):
    """
    **Feature: question-paper-generation, Property 28: Job Cancellation Effectiveness (Idempotent)**
    
    **Validates: Requirements 10.4**
    
    Cancelling an already cancelled job should return False.
    """
    orchestrator = GenerationOrchestrator()
    
    job = orchestrator.create_job("test-user", "test-book", ["ch1"], params)
    
    # Cancel once
    first_cancel = orchestrator.cancel_job(job.id)
    assert first_cancel is True, "First cancel should succeed"
    
    # Cancel again
    second_cancel = orchestrator.cancel_job(job.id)
    
    # Property: Second cancel should return False
    assert second_cancel is False, \
        "Cancelling already cancelled job should return False"


@pytest.mark.property
@given(params=valid_generation_params_strategy())
@settings(max_examples=100, deadline=None)
def test_completed_job_cannot_be_cancelled(params):
    """
    **Feature: question-paper-generation, Property 28: Job Cancellation Effectiveness (Completed)**
    
    **Validates: Requirements 10.4**
    
    Completed jobs cannot be cancelled.
    """
    from src.models.question import QuestionPaper, PaperMetadata
    from src.models.enums import JobStatus
    from datetime import datetime
    
    orchestrator = GenerationOrchestrator()
    
    job = orchestrator.create_job("test-user", "test-book", ["ch1"], params)
    
    # Complete the job
    mock_paper = QuestionPaper(
        title="Test",
        metadata=PaperMetadata(title="Test", created_at=datetime.now(), total_questions=0, total_points=0),
        sections=[]
    )
    job.mark_completed(mock_paper)
    
    # Try to cancel
    result = orchestrator.cancel_job(job.id)
    
    # Property: Cancel should fail
    assert result is False, "Cannot cancel completed job"
    
    # Property: Status should remain COMPLETED
    assert job.status == JobStatus.COMPLETED, \
        "Status should remain COMPLETED"


@pytest.mark.property
@given(params=valid_generation_params_strategy())
@settings(max_examples=100, deadline=None)
def test_failed_job_cannot_be_cancelled(params):
    """
    **Feature: question-paper-generation, Property 28: Job Cancellation Effectiveness (Failed)**
    
    **Validates: Requirements 10.4**
    
    Failed jobs cannot be cancelled.
    """
    from src.models.enums import JobStatus
    
    orchestrator = GenerationOrchestrator()
    
    job = orchestrator.create_job("test-user", "test-book", ["ch1"], params)
    
    # Mark as failed
    job.mark_failed("Test error")
    
    # Try to cancel
    result = orchestrator.cancel_job(job.id)
    
    # Property: Cancel should fail
    assert result is False, "Cannot cancel failed job"
    
    # Property: Status should remain FAILED
    assert job.status == JobStatus.FAILED, \
        "Status should remain FAILED"


@pytest.mark.property
def test_cancel_nonexistent_job():
    """
    **Feature: question-paper-generation, Property 28: Job Cancellation Effectiveness (Nonexistent)**
    
    **Validates: Requirements 10.4**
    
    Cancelling a nonexistent job should return False.
    """
    orchestrator = GenerationOrchestrator()
    
    # Try to cancel nonexistent job
    result = orchestrator.cancel_job("nonexistent-job-id")
    
    # Property: Should return False
    assert result is False, "Cancelling nonexistent job should return False"
