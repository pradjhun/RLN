"""Question and QuestionPaper data models."""

from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field
from .enums import QuestionType, DifficultyLevel, OrganizationStrategy, OutputFormat
from .concept import Concept


class Question(BaseModel):
    """A generated question."""
    
    id: str
    text: str
    question_type: QuestionType
    difficulty: DifficultyLevel
    source_concept: Optional[Concept] = None
    options: Optional[List[str]] = None  # For multiple choice
    answer_key: Optional[str] = None
    points: int = 1
    
    class Config:
        """Pydantic configuration."""
        frozen = False
    
    def is_complete(self) -> bool:
        """Check if the question has all required fields."""
        if not self.text:
            return False
        
        if self.question_type == QuestionType.MULTIPLE_CHOICE:
            if not self.options or len(self.options) < 2:
                return False
        
        return True


class GenerationParams(BaseModel):
    """Parameters for question generation."""
    
    difficulty_levels: List[DifficultyLevel]
    question_types: List[QuestionType]
    total_count: int
    distribution: Dict[str, int] = Field(default_factory=dict)
    organization_strategy: OrganizationStrategy = OrganizationStrategy.BY_DIFFICULTY
    output_format: OutputFormat = OutputFormat.TEXT
    
    class Config:
        """Pydantic configuration."""
        frozen = False


class AnswerKey(BaseModel):
    """Answer key for a question paper."""
    
    answers: Dict[str, str] = Field(default_factory=dict)  # question_id -> answer
    
    class Config:
        """Pydantic configuration."""
        frozen = False


class QuestionSection(BaseModel):
    """A section within a question paper."""
    
    title: str
    instructions: str = ""
    questions: List[Question] = Field(default_factory=list)
    
    class Config:
        """Pydantic configuration."""
        frozen = False


class PaperMetadata(BaseModel):
    """Metadata for a question paper."""
    
    title: str
    created_at: datetime = Field(default_factory=datetime.now)
    total_questions: int
    total_points: int
    additional_info: Dict[str, Any] = Field(default_factory=dict)
    
    class Config:
        """Pydantic configuration."""
        frozen = False


class QuestionPaper(BaseModel):
    """A complete question paper."""
    
    title: str
    metadata: PaperMetadata
    sections: List[QuestionSection] = Field(default_factory=list)
    answer_key: Optional[AnswerKey] = None
    
    class Config:
        """Pydantic configuration."""
        frozen = False
    
    def get_all_questions(self) -> List[Question]:
        """Get all questions from all sections."""
        questions = []
        for section in self.sections:
            questions.extend(section.questions)
        return questions
    
    def count_questions(self) -> int:
        """Count total number of questions."""
        return sum(len(section.questions) for section in self.sections)
