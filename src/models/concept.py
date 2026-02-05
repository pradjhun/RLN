"""Concept and ConceptSet data models for content analysis."""

from typing import List
from pydantic import BaseModel, Field, field_validator
from .enums import ConceptType


class Concept(BaseModel):
    """A concept extracted from content."""
    
    text: str
    relevance_score: float
    concept_type: ConceptType
    context: str
    source_chunk_id: str
    
    @field_validator('relevance_score')
    @classmethod
    def validate_relevance_score(cls, v: float) -> float:
        """Validate that relevance score is in [0.0, 1.0] range."""
        if not 0.0 <= v <= 1.0:
            raise ValueError(f"Relevance score must be between 0.0 and 1.0, got {v}")
        return v
    
    class Config:
        """Pydantic configuration."""
        frozen = False


class ConceptSet(BaseModel):
    """A set of concepts extracted from a chunk."""
    
    concepts: List[Concept] = Field(default_factory=list)
    chunk_id: str
    
    class Config:
        """Pydantic configuration."""
        frozen = False
    
    def add_concept(self, concept: Concept) -> None:
        """Add a concept to the set."""
        self.concepts.append(concept)
    
    def get_top_concepts(self, k: int) -> List[Concept]:
        """Get the top k concepts by relevance score."""
        sorted_concepts = sorted(
            self.concepts,
            key=lambda c: c.relevance_score,
            reverse=True
        )
        return sorted_concepts[:k]
    
    def filter_by_type(self, concept_type: ConceptType) -> List[Concept]:
        """Get all concepts of a specific type."""
        return [c for c in self.concepts if c.concept_type == concept_type]
