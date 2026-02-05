"""Book and Chapter data models."""

from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field
from .enums import FileType


class BookMetadata(BaseModel):
    """Metadata for a book."""
    
    title: str
    author: Optional[str] = None
    upload_date: datetime = Field(default_factory=datetime.now)
    file_type: FileType
    additional_info: Dict[str, Any] = Field(default_factory=dict)


class Chapter(BaseModel):
    """A chapter within a book."""
    
    id: str
    book_id: str
    title: str
    chapter_number: int
    start_page: Optional[int] = None
    end_page: Optional[int] = None
    content: str
    
    class Config:
        """Pydantic configuration."""
        frozen = False


class Book(BaseModel):
    """A book uploaded to the system."""
    
    id: str
    user_id: str
    title: str
    author: Optional[str] = None
    upload_date: datetime = Field(default_factory=datetime.now)
    file_type: FileType
    content: str
    chapters: List[Chapter] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)
    
    class Config:
        """Pydantic configuration."""
        frozen = False


class BookSummary(BaseModel):
    """Summary information about a book for listing."""
    
    id: str
    user_id: str
    title: str
    author: Optional[str] = None
    upload_date: datetime
    file_type: FileType
    chapter_count: int
    
    class Config:
        """Pydantic configuration."""
        frozen = False
