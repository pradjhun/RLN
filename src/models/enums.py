"""Enumerations for the Question Paper Generation System."""

from enum import Enum


class FileType(str, Enum):
    """Supported file types for book upload."""
    
    PDF = "pdf"
    TEXT = "text"


class QuestionType(str, Enum):
    """Types of questions that can be generated."""
    
    MULTIPLE_CHOICE = "multiple_choice"
    SHORT_ANSWER = "short_answer"
    ESSAY = "essay"


class DifficultyLevel(str, Enum):
    """Difficulty levels for questions."""
    
    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"


class ConceptType(str, Enum):
    """Types of concepts that can be extracted from content."""
    
    TERM = "term"
    DEFINITION = "definition"
    RELATIONSHIP = "relationship"
    PROCESS = "process"


class JobStatus(str, Enum):
    """Status of a question generation job."""
    
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class OrganizationStrategy(str, Enum):
    """Strategies for organizing questions in a question paper."""
    
    BY_DIFFICULTY = "by_difficulty"
    BY_TYPE = "by_type"
    BY_TOPIC = "by_topic"
    MIXED = "mixed"


class OutputFormat(str, Enum):
    """Output formats for question papers."""
    
    PDF = "pdf"
    TEXT = "text"
    JSON = "json"
