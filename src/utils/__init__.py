"""Utility modules for the Question Paper Generation System."""

from .bedrock_client import (
    BedrockClient,
    BedrockError,
    BedrockThrottlingError,
    BedrockTimeoutError,
    BedrockValidationError,
    BedrockModelError
)
from .error_handling import (
    ErrorCode,
    ErrorSeverity,
    ErrorResponse,
    ApplicationError,
    InputValidationError,
    ResourceNotFoundError,
    ProcessingError,
    LLMError,
    StorageError,
    classify_exception,
    log_error,
    PartialResult
)

__all__ = [
    'BedrockClient',
    'BedrockError',
    'BedrockThrottlingError',
    'BedrockTimeoutError',
    'BedrockValidationError',
    'BedrockModelError',
    'ErrorCode',
    'ErrorSeverity',
    'ErrorResponse',
    'ApplicationError',
    'InputValidationError',
    'ResourceNotFoundError',
    'ProcessingError',
    'LLMError',
    'StorageError',
    'classify_exception',
    'log_error',
    'PartialResult'
]
