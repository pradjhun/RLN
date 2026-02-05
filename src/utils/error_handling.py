"""Error handling utilities for the Question Paper Generation System.

This module provides comprehensive error handling including:
- ErrorResponse data model for structured error responses
- Error classification and categorization
- Graceful degradation utilities
- Logging utilities for error tracking

Requirements: 1.3, 4.2, 10.2
"""

import logging
import traceback
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional, Type, Union
from pydantic import BaseModel, Field


# Configure logging
logger = logging.getLogger(__name__)


class ErrorCode(str, Enum):
    """Error codes for categorizing errors."""
    
    # Input/Validation errors (4xx equivalent)
    INVALID_INPUT = "INVALID_INPUT"
    VALIDATION_ERROR = "VALIDATION_ERROR"
    BOOK_NOT_FOUND = "BOOK_NOT_FOUND"
    CHAPTER_NOT_FOUND = "CHAPTER_NOT_FOUND"
    INVALID_PARAMETERS = "INVALID_PARAMETERS"
    FILE_FORMAT_ERROR = "FILE_FORMAT_ERROR"
    
    # Processing errors (5xx equivalent)
    PROCESSING_ERROR = "PROCESSING_ERROR"
    LLM_ERROR = "LLM_ERROR"
    LLM_THROTTLED = "LLM_THROTTLED"
    LLM_TIMEOUT = "LLM_TIMEOUT"
    STORAGE_ERROR = "STORAGE_ERROR"
    PARSING_ERROR = "PARSING_ERROR"
    
    # System errors
    INTERNAL_ERROR = "INTERNAL_ERROR"
    CONFIGURATION_ERROR = "CONFIGURATION_ERROR"
    RESOURCE_EXHAUSTED = "RESOURCE_EXHAUSTED"
    
    # Job errors
    JOB_NOT_FOUND = "JOB_NOT_FOUND"
    JOB_CANCELLED = "JOB_CANCELLED"
    JOB_FAILED = "JOB_FAILED"
    
    # Unknown
    UNKNOWN_ERROR = "UNKNOWN_ERROR"


class ErrorSeverity(str, Enum):
    """Severity levels for errors."""
    
    WARNING = "warning"      # Non-fatal, operation can continue
    ERROR = "error"          # Fatal for current operation
    CRITICAL = "critical"    # System-level issue


class ErrorResponse(BaseModel):
    """
    Structured error response for API and internal use.
    
    This model provides a consistent format for error information
    across all components of the system.
    
    Requirements: 10.2
    """
    
    error_code: ErrorCode
    message: str
    details: Dict[str, Any] = Field(default_factory=dict)
    timestamp: datetime = Field(default_factory=datetime.now)
    severity: ErrorSeverity = ErrorSeverity.ERROR
    recoverable: bool = False
    suggestions: List[str] = Field(default_factory=list)
    
    class Config:
        """Pydantic configuration."""
        frozen = False
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        return {
            "error_code": self.error_code.value,
            "message": self.message,
            "details": self.details,
            "timestamp": self.timestamp.isoformat(),
            "severity": self.severity.value,
            "recoverable": self.recoverable,
            "suggestions": self.suggestions
        }
    
    def __str__(self) -> str:
        return f"[{self.error_code.value}] {self.message}"


class ApplicationError(Exception):
    """
    Base exception for application-level errors.
    
    This exception carries an ErrorResponse for structured error handling.
    """
    
    def __init__(
        self,
        message: str,
        error_code: ErrorCode = ErrorCode.INTERNAL_ERROR,
        details: Optional[Dict[str, Any]] = None,
        severity: ErrorSeverity = ErrorSeverity.ERROR,
        recoverable: bool = False,
        suggestions: Optional[List[str]] = None,
        cause: Optional[Exception] = None
    ):
        """
        Initialize ApplicationError.
        
        Args:
            message: Human-readable error message
            error_code: Error code for categorization
            details: Additional error details
            severity: Error severity level
            recoverable: Whether the error is recoverable
            suggestions: Suggestions for resolving the error
            cause: Original exception that caused this error
        """
        super().__init__(message)
        self.error_response = ErrorResponse(
            error_code=error_code,
            message=message,
            details=details or {},
            severity=severity,
            recoverable=recoverable,
            suggestions=suggestions or []
        )
        self.cause = cause
    
    def __str__(self) -> str:
        return str(self.error_response)


class InputValidationError(ApplicationError):
    """Error for input validation failures."""
    
    def __init__(
        self,
        message: str,
        field: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None
    ):
        details = details or {}
        if field:
            details["field"] = field
        
        super().__init__(
            message=message,
            error_code=ErrorCode.VALIDATION_ERROR,
            details=details,
            severity=ErrorSeverity.ERROR,
            recoverable=True,
            suggestions=["Check the input parameters and try again"]
        )


class ResourceNotFoundError(ApplicationError):
    """Error for resource not found."""
    
    def __init__(
        self,
        resource_type: str,
        resource_id: str,
        details: Optional[Dict[str, Any]] = None
    ):
        details = details or {}
        details["resource_type"] = resource_type
        details["resource_id"] = resource_id
        
        error_code = ErrorCode.BOOK_NOT_FOUND if resource_type == "book" else ErrorCode.CHAPTER_NOT_FOUND
        if resource_type == "job":
            error_code = ErrorCode.JOB_NOT_FOUND
        
        super().__init__(
            message=f"{resource_type.capitalize()} not found: {resource_id}",
            error_code=error_code,
            details=details,
            severity=ErrorSeverity.ERROR,
            recoverable=True,
            suggestions=[f"Verify the {resource_type} ID is correct"]
        )


class ProcessingError(ApplicationError):
    """Error for processing failures."""
    
    def __init__(
        self,
        message: str,
        component: str,
        details: Optional[Dict[str, Any]] = None,
        recoverable: bool = False
    ):
        details = details or {}
        details["component"] = component
        
        super().__init__(
            message=message,
            error_code=ErrorCode.PROCESSING_ERROR,
            details=details,
            severity=ErrorSeverity.ERROR,
            recoverable=recoverable,
            suggestions=["Try again later", "Check the input data"]
        )


class LLMError(ApplicationError):
    """Error for LLM-related failures."""
    
    def __init__(
        self,
        message: str,
        error_type: str = "general",
        details: Optional[Dict[str, Any]] = None
    ):
        details = details or {}
        details["llm_error_type"] = error_type
        
        if error_type == "throttled":
            error_code = ErrorCode.LLM_THROTTLED
            suggestions = ["Wait a few minutes and try again", "Reduce request frequency"]
        elif error_type == "timeout":
            error_code = ErrorCode.LLM_TIMEOUT
            suggestions = ["Try with smaller content", "Try again later"]
        else:
            error_code = ErrorCode.LLM_ERROR
            suggestions = ["Check AWS credentials", "Verify Bedrock access"]
        
        super().__init__(
            message=message,
            error_code=error_code,
            details=details,
            severity=ErrorSeverity.ERROR,
            recoverable=error_type in ["throttled", "timeout"],
            suggestions=suggestions
        )


class StorageError(ApplicationError):
    """Error for storage-related failures."""
    
    def __init__(
        self,
        message: str,
        operation: str,
        details: Optional[Dict[str, Any]] = None
    ):
        details = details or {}
        details["operation"] = operation
        
        super().__init__(
            message=message,
            error_code=ErrorCode.STORAGE_ERROR,
            details=details,
            severity=ErrorSeverity.ERROR,
            recoverable=False,
            suggestions=["Check storage permissions", "Verify disk space"]
        )


def classify_exception(exc: Exception) -> ErrorResponse:
    """
    Classify an exception and create an appropriate ErrorResponse.
    
    This function maps various exception types to structured error responses.
    
    Args:
        exc: The exception to classify
    
    Returns:
        ErrorResponse with appropriate error code and details
    """
    # Import here to avoid circular imports
    from src.utils.bedrock_client import (
        BedrockError, BedrockThrottlingError, BedrockTimeoutError,
        BedrockValidationError, BedrockModelError
    )
    
    # Map exception types to error responses
    if isinstance(exc, ApplicationError):
        return exc.error_response
    
    if isinstance(exc, BedrockThrottlingError):
        return ErrorResponse(
            error_code=ErrorCode.LLM_THROTTLED,
            message=str(exc),
            severity=ErrorSeverity.WARNING,
            recoverable=True,
            suggestions=["Wait and retry", "Reduce request frequency"]
        )
    
    if isinstance(exc, BedrockTimeoutError):
        return ErrorResponse(
            error_code=ErrorCode.LLM_TIMEOUT,
            message=str(exc),
            severity=ErrorSeverity.WARNING,
            recoverable=True,
            suggestions=["Try with smaller content", "Retry later"]
        )
    
    if isinstance(exc, BedrockValidationError):
        return ErrorResponse(
            error_code=ErrorCode.VALIDATION_ERROR,
            message=str(exc),
            severity=ErrorSeverity.ERROR,
            recoverable=True,
            suggestions=["Check input parameters"]
        )
    
    if isinstance(exc, BedrockError):
        return ErrorResponse(
            error_code=ErrorCode.LLM_ERROR,
            message=str(exc),
            severity=ErrorSeverity.ERROR,
            recoverable=False,
            suggestions=["Check AWS credentials", "Verify Bedrock access"]
        )
    
    if isinstance(exc, ValueError):
        return ErrorResponse(
            error_code=ErrorCode.VALIDATION_ERROR,
            message=str(exc),
            severity=ErrorSeverity.ERROR,
            recoverable=True,
            suggestions=["Check input values"]
        )
    
    if isinstance(exc, FileNotFoundError):
        return ErrorResponse(
            error_code=ErrorCode.BOOK_NOT_FOUND,
            message=str(exc),
            severity=ErrorSeverity.ERROR,
            recoverable=True,
            suggestions=["Verify file path"]
        )
    
    if isinstance(exc, PermissionError):
        return ErrorResponse(
            error_code=ErrorCode.STORAGE_ERROR,
            message=str(exc),
            severity=ErrorSeverity.ERROR,
            recoverable=False,
            suggestions=["Check file permissions"]
        )
    
    # Default: unknown error
    return ErrorResponse(
        error_code=ErrorCode.UNKNOWN_ERROR,
        message=str(exc),
        details={"exception_type": type(exc).__name__},
        severity=ErrorSeverity.ERROR,
        recoverable=False,
        suggestions=["Contact support if the issue persists"]
    )


def log_error(
    exc: Exception,
    context: Optional[str] = None,
    include_traceback: bool = True
) -> ErrorResponse:
    """
    Log an error and return a structured ErrorResponse.
    
    Args:
        exc: The exception to log
        context: Optional context string for the error
        include_traceback: Whether to include traceback in logs
    
    Returns:
        ErrorResponse for the error
    """
    error_response = classify_exception(exc)
    
    # Build log message
    log_message = f"[{error_response.error_code.value}] {error_response.message}"
    if context:
        log_message = f"{context}: {log_message}"
    
    # Log based on severity
    if error_response.severity == ErrorSeverity.CRITICAL:
        logger.critical(log_message)
    elif error_response.severity == ErrorSeverity.ERROR:
        logger.error(log_message)
    else:
        logger.warning(log_message)
    
    # Log traceback if requested
    if include_traceback:
        logger.debug(f"Traceback:\n{traceback.format_exc()}")
    
    return error_response


class PartialResult:
    """
    Container for partial results with errors.
    
    Used for graceful degradation when some operations fail
    but others succeed.
    """
    
    def __init__(
        self,
        results: List[Any] = None,
        errors: List[ErrorResponse] = None,
        warnings: List[str] = None
    ):
        """
        Initialize PartialResult.
        
        Args:
            results: Successful results
            errors: Errors that occurred
            warnings: Warning messages
        """
        self.results = results or []
        self.errors = errors or []
        self.warnings = warnings or []
    
    @property
    def has_errors(self) -> bool:
        """Check if there are any errors."""
        return len(self.errors) > 0
    
    @property
    def has_results(self) -> bool:
        """Check if there are any results."""
        return len(self.results) > 0
    
    @property
    def is_partial(self) -> bool:
        """Check if this is a partial result (has both results and errors)."""
        return self.has_results and self.has_errors
    
    def add_result(self, result: Any) -> None:
        """Add a successful result."""
        self.results.append(result)
    
    def add_error(self, error: Union[Exception, ErrorResponse]) -> None:
        """Add an error."""
        if isinstance(error, Exception):
            error = classify_exception(error)
        self.errors.append(error)
    
    def add_warning(self, warning: str) -> None:
        """Add a warning message."""
        self.warnings.append(warning)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "results_count": len(self.results),
            "errors_count": len(self.errors),
            "warnings_count": len(self.warnings),
            "is_partial": self.is_partial,
            "errors": [e.to_dict() for e in self.errors],
            "warnings": self.warnings
        }
