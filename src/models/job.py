"""Job management data models."""

from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field, field_validator
from .enums import JobStatus
from .question import GenerationParams, QuestionPaper


class GenerationJob(BaseModel):
    """A question generation job."""
    
    id: str
    user_id: str
    book_id: str
    chapter_ids: List[str]
    params: GenerationParams
    status: JobStatus = JobStatus.PENDING
    progress: float = 0.0
    created_at: datetime = Field(default_factory=datetime.now)
    completed_at: Optional[datetime] = None
    result: Optional[QuestionPaper] = None
    error: Optional[str] = None
    
    @field_validator('progress')
    @classmethod
    def validate_progress(cls, v: float) -> float:
        """Validate that progress is in [0.0, 1.0] range."""
        if not 0.0 <= v <= 1.0:
            raise ValueError(f"Progress must be between 0.0 and 1.0, got {v}")
        return v
    
    class Config:
        """Pydantic configuration."""
        frozen = False
    
    def update_progress(self, progress: float) -> None:
        """Update job progress."""
        if not 0.0 <= progress <= 1.0:
            raise ValueError(f"Progress must be between 0.0 and 1.0, got {progress}")
        if progress < self.progress:
            raise ValueError(f"Progress cannot decrease: {self.progress} -> {progress}")
        self.progress = progress
    
    def mark_completed(self, result: QuestionPaper) -> None:
        """Mark job as completed with result."""
        self.status = JobStatus.COMPLETED
        self.progress = 1.0
        self.completed_at = datetime.now()
        self.result = result
    
    def mark_failed(self, error: str) -> None:
        """Mark job as failed with error message."""
        self.status = JobStatus.FAILED
        self.completed_at = datetime.now()
        self.error = error
    
    def mark_cancelled(self) -> None:
        """Mark job as cancelled."""
        self.status = JobStatus.CANCELLED
        self.completed_at = datetime.now()
