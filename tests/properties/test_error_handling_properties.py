"""Property-based tests for Error Handling using Hypothesis.

This module contains property-based tests that validate universal correctness
properties of the error handling system.

Properties tested:
- Property 26: Error Handling Graceful Degradation

Validates: Requirements 10.2
"""

import pytest
from hypothesis import given, strategies as st, settings, assume
from typing import List, Dict, Any
import uuid

from src.utils.error_handling import (
    ErrorCode, ErrorSeverity, ErrorResponse, ApplicationError,
    InputValidationError, ResourceNotFoundError, ProcessingError,
    LLMError, StorageError, classify_exception, log_error, PartialResult
)
from src.utils.bedrock_client import (
    BedrockError, BedrockThrottlingError, BedrockTimeoutError,
    BedrockValidationError, BedrockModelError
)


# =============================================================================
# Hypothesis Strategies for Test Data Generation
# =============================================================================

@st.composite
def error_message_strategy(draw):
    """Generate a valid error message."""
    return draw(st.text(
        min_size=5,
        max_size=200,
        alphabet=st.characters(min_codepoint=32, max_codepoint=126)
    )).strip() or "Default error message"


@st.composite
def error_details_strategy(draw):
    """Generate error details dictionary."""
    num_keys = draw(st.integers(min_value=0, max_value=5))
    details = {}
    for _ in range(num_keys):
        key = draw(st.text(min_size=1, max_size=20, alphabet=st.characters(min_codepoint=97, max_codepoint=122)))
        value = draw(st.one_of(
            st.text(min_size=0, max_size=50),
            st.integers(),
            st.booleans()
        ))
        if key:
            details[key] = value
    return details


@st.composite
def exception_strategy(draw):
    """Generate various exception types for testing."""
    exc_type = draw(st.sampled_from([
        "ValueError",
        "FileNotFoundError",
        "PermissionError",
        "RuntimeError",
        "BedrockThrottling",
        "BedrockTimeout",
        "BedrockValidation",
        "BedrockModel",
        "BedrockGeneral",
        "ApplicationError",
        "InputValidation",
        "ResourceNotFound",
        "Processing",
        "LLM",
        "Storage"
    ]))
    
    message = draw(error_message_strategy())
    
    if exc_type == "ValueError":
        return ValueError(message)
    elif exc_type == "FileNotFoundError":
        return FileNotFoundError(message)
    elif exc_type == "PermissionError":
        return PermissionError(message)
    elif exc_type == "RuntimeError":
        return RuntimeError(message)
    elif exc_type == "BedrockThrottling":
        return BedrockThrottlingError(message)
    elif exc_type == "BedrockTimeout":
        return BedrockTimeoutError(message)
    elif exc_type == "BedrockValidation":
        return BedrockValidationError(message)
    elif exc_type == "BedrockModel":
        return BedrockModelError(message)
    elif exc_type == "BedrockGeneral":
        return BedrockError(message)
    elif exc_type == "ApplicationError":
        return ApplicationError(message)
    elif exc_type == "InputValidation":
        return InputValidationError(message)
    elif exc_type == "ResourceNotFound":
        return ResourceNotFoundError("book", "test-id")
    elif exc_type == "Processing":
        return ProcessingError(message, "test-component")
    elif exc_type == "LLM":
        return LLMError(message)
    elif exc_type == "Storage":
        return StorageError(message, "write")
    else:
        return Exception(message)


# =============================================================================
# Property 26: Error Handling Graceful Degradation
# =============================================================================

@pytest.mark.property
@given(exc=exception_strategy())
@settings(max_examples=100, deadline=None)
def test_error_classification_returns_structured_response(exc):
    """
    **Feature: question-paper-generation, Property 26: Error Handling Graceful Degradation**
    
    **Validates: Requirements 10.2**
    
    For any error condition, the system should return a structured error response
    with a descriptive message.
    """
    # Classify the exception
    error_response = classify_exception(exc)
    
    # Property: Should return an ErrorResponse
    assert isinstance(error_response, ErrorResponse), \
        f"classify_exception should return ErrorResponse, got {type(error_response)}"
    
    # Property: Should have a valid error code
    assert error_response.error_code in ErrorCode, \
        f"Invalid error code: {error_response.error_code}"
    
    # Property: Should have a non-empty message
    assert error_response.message, \
        "Error response should have a message"
    
    # Property: Should have a valid severity
    assert error_response.severity in ErrorSeverity, \
        f"Invalid severity: {error_response.severity}"


@pytest.mark.property
@given(exc=exception_strategy())
@settings(max_examples=100, deadline=None)
def test_error_response_serializable(exc):
    """
    **Feature: question-paper-generation, Property 26: Error Handling Graceful Degradation (Serializable)**
    
    **Validates: Requirements 10.2**
    
    Error responses should be serializable to dictionary format.
    """
    error_response = classify_exception(exc)
    
    # Property: Should be convertible to dict
    error_dict = error_response.to_dict()
    
    assert isinstance(error_dict, dict), \
        "to_dict should return a dictionary"
    
    # Property: Dict should have required keys
    required_keys = ["error_code", "message", "timestamp", "severity", "recoverable"]
    for key in required_keys:
        assert key in error_dict, \
            f"Missing required key: {key}"
    
    # Property: error_code should be a string
    assert isinstance(error_dict["error_code"], str), \
        "error_code should be a string in dict"


@pytest.mark.property
@given(exc=exception_strategy())
@settings(max_examples=100, deadline=None)
def test_error_logging_does_not_crash(exc):
    """
    **Feature: question-paper-generation, Property 26: Error Handling Graceful Degradation (Logging)**
    
    **Validates: Requirements 10.2**
    
    Logging errors should not crash the system.
    """
    # Property: log_error should not raise exceptions
    try:
        error_response = log_error(exc, context="test context", include_traceback=False)
        
        # Should return an ErrorResponse
        assert isinstance(error_response, ErrorResponse), \
            "log_error should return ErrorResponse"
    except Exception as e:
        pytest.fail(f"log_error raised an exception: {e}")


@pytest.mark.property
@given(st.data())
@settings(max_examples=100, deadline=None)
def test_partial_result_handles_mixed_results(data):
    """
    **Feature: question-paper-generation, Property 26: Error Handling Graceful Degradation (Partial)**
    
    **Validates: Requirements 10.2**
    
    PartialResult should correctly track both successes and failures.
    """
    partial = PartialResult()
    
    # Add some results
    num_results = data.draw(st.integers(min_value=0, max_value=10))
    for i in range(num_results):
        partial.add_result(f"result_{i}")
    
    # Add some errors
    num_errors = data.draw(st.integers(min_value=0, max_value=5))
    for i in range(num_errors):
        partial.add_error(ValueError(f"error_{i}"))
    
    # Add some warnings
    num_warnings = data.draw(st.integers(min_value=0, max_value=5))
    for i in range(num_warnings):
        partial.add_warning(f"warning_{i}")
    
    # Property: Counts should match
    assert len(partial.results) == num_results, \
        f"Expected {num_results} results, got {len(partial.results)}"
    assert len(partial.errors) == num_errors, \
        f"Expected {num_errors} errors, got {len(partial.errors)}"
    assert len(partial.warnings) == num_warnings, \
        f"Expected {num_warnings} warnings, got {len(partial.warnings)}"
    
    # Property: has_results should be correct
    assert partial.has_results == (num_results > 0), \
        "has_results incorrect"
    
    # Property: has_errors should be correct
    assert partial.has_errors == (num_errors > 0), \
        "has_errors incorrect"
    
    # Property: is_partial should be correct
    expected_partial = (num_results > 0) and (num_errors > 0)
    assert partial.is_partial == expected_partial, \
        "is_partial incorrect"


@pytest.mark.property
@given(message=error_message_strategy(), details=error_details_strategy())
@settings(max_examples=100, deadline=None)
def test_error_response_preserves_data(message, details):
    """
    **Feature: question-paper-generation, Property 26: Error Handling Graceful Degradation (Preservation)**
    
    **Validates: Requirements 10.2**
    
    ErrorResponse should preserve all provided data.
    """
    error_response = ErrorResponse(
        error_code=ErrorCode.PROCESSING_ERROR,
        message=message,
        details=details,
        severity=ErrorSeverity.ERROR,
        recoverable=True,
        suggestions=["Try again"]
    )
    
    # Property: Message should be preserved
    assert error_response.message == message, \
        "Message not preserved"
    
    # Property: Details should be preserved
    assert error_response.details == details, \
        "Details not preserved"
    
    # Property: Recoverable flag should be preserved
    assert error_response.recoverable is True, \
        "Recoverable flag not preserved"
    
    # Property: Suggestions should be preserved
    assert error_response.suggestions == ["Try again"], \
        "Suggestions not preserved"


@pytest.mark.property
@given(st.data())
@settings(max_examples=100, deadline=None)
def test_application_error_carries_response(data):
    """
    **Feature: question-paper-generation, Property 26: Error Handling Graceful Degradation (Exception)**
    
    **Validates: Requirements 10.2**
    
    ApplicationError exceptions should carry structured ErrorResponse.
    """
    message = data.draw(error_message_strategy())
    error_code = data.draw(st.sampled_from(list(ErrorCode)))
    severity = data.draw(st.sampled_from(list(ErrorSeverity)))
    recoverable = data.draw(st.booleans())
    
    error = ApplicationError(
        message=message,
        error_code=error_code,
        severity=severity,
        recoverable=recoverable
    )
    
    # Property: Should have error_response attribute
    assert hasattr(error, 'error_response'), \
        "ApplicationError should have error_response"
    
    # Property: error_response should be ErrorResponse
    assert isinstance(error.error_response, ErrorResponse), \
        "error_response should be ErrorResponse"
    
    # Property: Data should be preserved in error_response
    assert error.error_response.message == message, \
        "Message not preserved in error_response"
    assert error.error_response.error_code == error_code, \
        "Error code not preserved"
    assert error.error_response.severity == severity, \
        "Severity not preserved"
    assert error.error_response.recoverable == recoverable, \
        "Recoverable not preserved"


@pytest.mark.property
def test_all_error_codes_have_string_values():
    """
    **Feature: question-paper-generation, Property 26: Error Handling Graceful Degradation (Codes)**
    
    **Validates: Requirements 10.2**
    
    All error codes should have valid string values.
    """
    for code in ErrorCode:
        # Property: Each code should have a non-empty string value
        assert isinstance(code.value, str), \
            f"Error code {code} should have string value"
        assert len(code.value) > 0, \
            f"Error code {code} should have non-empty value"


@pytest.mark.property
def test_all_severity_levels_have_string_values():
    """
    **Feature: question-paper-generation, Property 26: Error Handling Graceful Degradation (Severity)**
    
    **Validates: Requirements 10.2**
    
    All severity levels should have valid string values.
    """
    for severity in ErrorSeverity:
        # Property: Each severity should have a non-empty string value
        assert isinstance(severity.value, str), \
            f"Severity {severity} should have string value"
        assert len(severity.value) > 0, \
            f"Severity {severity} should have non-empty value"


@pytest.mark.property
@given(st.data())
@settings(max_examples=100, deadline=None)
def test_specialized_errors_have_correct_codes(data):
    """
    **Feature: question-paper-generation, Property 26: Error Handling Graceful Degradation (Specialized)**
    
    **Validates: Requirements 10.2**
    
    Specialized error classes should have appropriate error codes.
    """
    message = data.draw(error_message_strategy())
    
    # Test InputValidationError
    input_error = InputValidationError(message)
    assert input_error.error_response.error_code == ErrorCode.VALIDATION_ERROR, \
        "InputValidationError should have VALIDATION_ERROR code"
    
    # Test ResourceNotFoundError for book
    book_error = ResourceNotFoundError("book", "test-id")
    assert book_error.error_response.error_code == ErrorCode.BOOK_NOT_FOUND, \
        "ResourceNotFoundError for book should have BOOK_NOT_FOUND code"
    
    # Test ResourceNotFoundError for job
    job_error = ResourceNotFoundError("job", "test-id")
    assert job_error.error_response.error_code == ErrorCode.JOB_NOT_FOUND, \
        "ResourceNotFoundError for job should have JOB_NOT_FOUND code"
    
    # Test ProcessingError
    proc_error = ProcessingError(message, "component")
    assert proc_error.error_response.error_code == ErrorCode.PROCESSING_ERROR, \
        "ProcessingError should have PROCESSING_ERROR code"
    
    # Test LLMError types
    throttle_error = LLMError(message, error_type="throttled")
    assert throttle_error.error_response.error_code == ErrorCode.LLM_THROTTLED, \
        "LLMError throttled should have LLM_THROTTLED code"
    
    timeout_error = LLMError(message, error_type="timeout")
    assert timeout_error.error_response.error_code == ErrorCode.LLM_TIMEOUT, \
        "LLMError timeout should have LLM_TIMEOUT code"
    
    # Test StorageError
    storage_error = StorageError(message, "write")
    assert storage_error.error_response.error_code == ErrorCode.STORAGE_ERROR, \
        "StorageError should have STORAGE_ERROR code"


@pytest.mark.property
@given(exc=exception_strategy())
@settings(max_examples=100, deadline=None)
def test_error_string_representation(exc):
    """
    **Feature: question-paper-generation, Property 26: Error Handling Graceful Degradation (String)**
    
    **Validates: Requirements 10.2**
    
    Error responses should have meaningful string representations.
    """
    error_response = classify_exception(exc)
    
    # Property: String representation should be non-empty
    str_repr = str(error_response)
    assert len(str_repr) > 0, \
        "String representation should not be empty"
    
    # Property: Should contain error code
    assert error_response.error_code.value in str_repr, \
        "String representation should contain error code"


@pytest.mark.property
def test_partial_result_to_dict():
    """
    **Feature: question-paper-generation, Property 26: Error Handling Graceful Degradation (Dict)**
    
    **Validates: Requirements 10.2**
    
    PartialResult should be convertible to dictionary.
    """
    partial = PartialResult()
    partial.add_result("result1")
    partial.add_error(ValueError("error1"))
    partial.add_warning("warning1")
    
    result_dict = partial.to_dict()
    
    # Property: Should have required keys
    assert "results_count" in result_dict
    assert "errors_count" in result_dict
    assert "warnings_count" in result_dict
    assert "is_partial" in result_dict
    assert "errors" in result_dict
    assert "warnings" in result_dict
    
    # Property: Counts should be correct
    assert result_dict["results_count"] == 1
    assert result_dict["errors_count"] == 1
    assert result_dict["warnings_count"] == 1
    assert result_dict["is_partial"] is True
