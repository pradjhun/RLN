"""Content Analyzer for extracting concepts from text chunks.

This module provides the ContentAnalyzer class that uses AWS Bedrock with
Claude 3.5 Sonnet to extract key concepts from educational content chunks.
It also provides methods for aggregating, deduplicating, and ranking concepts.
"""

import logging
from typing import Dict, List, Optional

from src.models.chunk import Chunk
from src.models.concept import Concept, ConceptSet
from src.models.enums import ConceptType
from src.utils.bedrock_client import BedrockClient, BedrockError


# Configure logging
logger = logging.getLogger(__name__)


# Maximum chunk size in characters before truncation
# Claude 3.5 Sonnet has 200K input tokens, but we limit to avoid issues
MAX_CHUNK_CHARS = 50000


class ContentAnalyzer:
    """
    Analyzes content chunks to extract key concepts using AWS Bedrock.
    
    This class uses Claude 3.5 Sonnet via AWS Bedrock to analyze educational
    content and extract key concepts with relevance scores. It supports:
    
    - Single chunk analysis via analyze_chunk()
    - Batch processing via analyze_chunks()
    - Graceful error handling (returns empty list on failure)
    
    The analyzer uses the Messages API format with system and user messages,
    configured with max_tokens=4096 and temperature=0.5 for concept extraction.
    
    Attributes:
        bedrock_client: The BedrockClient instance for LLM interactions.
        max_tokens: Maximum tokens for LLM response (default: 4096).
        temperature: Sampling temperature for LLM (default: 0.5).
    
    Example:
        >>> analyzer = ContentAnalyzer()
        >>> chunk = Chunk(id="chunk-1", content="Photosynthesis is...", ...)
        >>> concepts = analyzer.analyze_chunk(chunk)
        >>> for concept in concepts:
        ...     print(f"{concept.text}: {concept.relevance_score}")
    """
    
    # Default configuration for concept extraction
    DEFAULT_MAX_TOKENS = 4096
    DEFAULT_TEMPERATURE = 0.5
    
    def __init__(
        self,
        bedrock_client: Optional[BedrockClient] = None,
        max_tokens: int = DEFAULT_MAX_TOKENS,
        temperature: float = DEFAULT_TEMPERATURE,
    ):
        """
        Initialize the ContentAnalyzer.
        
        Args:
            bedrock_client: Optional BedrockClient instance for dependency injection.
                           If not provided, a new instance will be created.
            max_tokens: Maximum tokens for LLM response (default: 4096).
            temperature: Sampling temperature for LLM (default: 0.5).
        """
        self.bedrock_client = bedrock_client or BedrockClient()
        self.max_tokens = max_tokens
        self.temperature = temperature
    
    def analyze_chunk(self, chunk: Chunk) -> List[Concept]:
        """
        Extract concepts from a single chunk.
        
        This method calls Bedrock Claude 3.5 Sonnet to analyze the chunk content
        and extract key concepts with relevance scores. The response is parsed
        into Concept objects.
        
        Args:
            chunk: The Chunk object to analyze.
        
        Returns:
            List of Concept objects extracted from the chunk.
            Returns an empty list if:
            - The chunk content is empty
            - An error occurs during extraction
            - No valid concepts are found
        
        Note:
            Large chunks are automatically truncated to avoid token limit errors.
            Errors are logged but not raised - the method returns an empty list
            to allow processing to continue.
        """
        # Handle empty content
        if not chunk.content or not chunk.content.strip():
            logger.warning(f"Chunk {chunk.id} has empty content, skipping analysis")
            return []
        
        # Truncate large chunks to avoid token limit errors
        content = self._truncate_if_needed(chunk.content, chunk.id)
        
        try:
            # Call Bedrock to extract concepts
            logger.debug(f"Analyzing chunk {chunk.id} ({len(content)} chars)")
            
            raw_concepts = self.bedrock_client.extract_concepts(
                text=content,
                chunk_id=chunk.id,
                max_tokens=self.max_tokens,
                temperature=self.temperature,
            )
            
            # Convert raw concept dicts to Concept objects
            concepts = self._convert_to_concept_objects(raw_concepts, chunk.id)
            
            logger.info(
                f"Extracted {len(concepts)} concepts from chunk {chunk.id}"
            )
            return concepts
            
        except BedrockError as e:
            logger.error(
                f"Bedrock API error analyzing chunk {chunk.id}: {e}"
            )
            return []
        except ValueError as e:
            logger.error(
                f"Failed to parse concepts from chunk {chunk.id}: {e}"
            )
            return []
        except Exception as e:
            logger.error(
                f"Unexpected error analyzing chunk {chunk.id}: {e}"
            )
            return []
    
    def analyze_chunks(self, chunks: List[Chunk]) -> Dict[str, List[Concept]]:
        """
        Batch process multiple chunks to extract concepts.
        
        This method processes each chunk sequentially and returns a dictionary
        mapping chunk IDs to their extracted concepts.
        
        Args:
            chunks: List of Chunk objects to analyze.
        
        Returns:
            Dictionary mapping chunk ID to list of Concept objects.
            Chunks that fail analysis will have an empty list.
        
        Example:
            >>> chunks = [chunk1, chunk2, chunk3]
            >>> results = analyzer.analyze_chunks(chunks)
            >>> for chunk_id, concepts in results.items():
            ...     print(f"Chunk {chunk_id}: {len(concepts)} concepts")
        """
        results: Dict[str, List[Concept]] = {}
        
        for i, chunk in enumerate(chunks):
            logger.debug(
                f"Processing chunk {i + 1}/{len(chunks)}: {chunk.id}"
            )
            concepts = self.analyze_chunk(chunk)
            results[chunk.id] = concepts
        
        # Log summary
        total_concepts = sum(len(c) for c in results.values())
        successful_chunks = sum(1 for c in results.values() if c)
        logger.info(
            f"Analyzed {len(chunks)} chunks: "
            f"{successful_chunks} successful, "
            f"{total_concepts} total concepts extracted"
        )
        
        return results
    
    def aggregate_concepts(
        self,
        concept_lists: List[List[Concept]],
        context: Optional[str] = None
    ) -> List[Concept]:
        """
        Merge multiple concept lists into one, removing duplicates.
        
        This method combines concepts from multiple sources (e.g., different chunks)
        into a single list. Duplicate concepts (identified by case-insensitive text
        match) are merged, keeping the one with the highest relevance score.
        
        Args:
            concept_lists: List of concept lists to merge.
            context: Optional parent context for disambiguation (reserved for future use).
        
        Returns:
            A single list of unique concepts, sorted by relevance score (highest first).
        
        Example:
            >>> concepts1 = [Concept(text="Photosynthesis", relevance_score=0.8, ...)]
            >>> concepts2 = [Concept(text="photosynthesis", relevance_score=0.9, ...)]
            >>> result = analyzer.aggregate_concepts([concepts1, concepts2])
            >>> len(result)  # 1 (duplicates merged)
            1
            >>> result[0].relevance_score  # 0.9 (highest score kept)
            0.9
        
        **Validates: Requirements 6.3, 6.4**
        """
        # Flatten all concept lists into a single list
        all_concepts: List[Concept] = []
        for concept_list in concept_lists:
            if concept_list:  # Skip empty lists
                all_concepts.extend(concept_list)
        
        if not all_concepts:
            logger.debug("No concepts to aggregate")
            return []
        
        logger.debug(f"Aggregating {len(all_concepts)} concepts from {len(concept_lists)} lists")
        
        # Deduplicate concepts
        unique_concepts = self.deduplicate_concepts(all_concepts)
        
        # Rank by relevance score
        ranked_concepts = self.rank_concepts(unique_concepts)
        
        logger.info(
            f"Aggregated {len(all_concepts)} concepts into {len(ranked_concepts)} unique concepts"
        )
        
        return ranked_concepts
    
    def deduplicate_concepts(self, concepts: List[Concept]) -> List[Concept]:
        """
        Remove duplicate or similar concepts from a list.
        
        For MVP, this uses exact text match (case-insensitive) to identify duplicates.
        When duplicates are found, the concept with the highest relevance score is kept.
        The source_chunk_id from the kept concept is preserved.
        
        Args:
            concepts: List of concepts to deduplicate.
        
        Returns:
            List of unique concepts with duplicates removed.
        
        Example:
            >>> concepts = [
            ...     Concept(text="ATP", relevance_score=0.7, ...),
            ...     Concept(text="atp", relevance_score=0.9, ...),
            ...     Concept(text="Glucose", relevance_score=0.8, ...)
            ... ]
            >>> result = analyzer.deduplicate_concepts(concepts)
            >>> len(result)  # 2 (ATP duplicates merged)
            2
        
        **Validates: Requirements 6.3**
        """
        if not concepts:
            return []
        
        # Dictionary to track best concept for each normalized text
        # Key: lowercase text, Value: Concept with highest relevance score
        best_concepts: Dict[str, Concept] = {}
        
        for concept in concepts:
            # Normalize text for comparison (case-insensitive)
            normalized_text = concept.text.lower().strip()
            
            if not normalized_text:
                # Skip concepts with empty text
                continue
            
            if normalized_text not in best_concepts:
                # First occurrence of this concept
                best_concepts[normalized_text] = concept
            else:
                # Duplicate found - keep the one with higher relevance score
                existing = best_concepts[normalized_text]
                if concept.relevance_score > existing.relevance_score:
                    best_concepts[normalized_text] = concept
                    logger.debug(
                        f"Replaced duplicate concept '{concept.text}' "
                        f"(score {existing.relevance_score:.2f} -> {concept.relevance_score:.2f})"
                    )
        
        unique_concepts = list(best_concepts.values())
        
        duplicates_removed = len(concepts) - len(unique_concepts)
        if duplicates_removed > 0:
            logger.debug(f"Removed {duplicates_removed} duplicate concepts")
        
        return unique_concepts
    
    def rank_concepts(self, concepts: List[Concept]) -> List[Concept]:
        """
        Sort concepts by relevance score in descending order (highest first).
        
        This method returns a new list with concepts sorted by their relevance
        scores. Concepts with higher scores appear first. The original list
        is not modified.
        
        Args:
            concepts: List of concepts to rank.
        
        Returns:
            New list of concepts sorted by relevance score (highest first).
        
        Example:
            >>> concepts = [
            ...     Concept(text="A", relevance_score=0.5, ...),
            ...     Concept(text="B", relevance_score=0.9, ...),
            ...     Concept(text="C", relevance_score=0.7, ...)
            ... ]
            >>> ranked = analyzer.rank_concepts(concepts)
            >>> [c.text for c in ranked]
            ['B', 'C', 'A']
        
        **Validates: Requirements 6.4**
        """
        if not concepts:
            return []
        
        # Sort by relevance score in descending order
        # Use stable sort to maintain relative order for equal scores
        ranked = sorted(
            concepts,
            key=lambda c: c.relevance_score,
            reverse=True
        )
        
        logger.debug(
            f"Ranked {len(ranked)} concepts "
            f"(top score: {ranked[0].relevance_score:.2f}, "
            f"bottom score: {ranked[-1].relevance_score:.2f})"
        )
        
        return ranked
    
    def _truncate_if_needed(self, content: str, chunk_id: str) -> str:
        """
        Truncate content if it exceeds the maximum allowed size.
        
        This helps avoid token limit errors when processing very large chunks.
        
        Args:
            content: The content to potentially truncate.
            chunk_id: The chunk ID for logging purposes.
        
        Returns:
            The original content if within limits, or truncated content.
        """
        if len(content) <= MAX_CHUNK_CHARS:
            return content
        
        logger.warning(
            f"Chunk {chunk_id} exceeds max size ({len(content)} chars), "
            f"truncating to {MAX_CHUNK_CHARS} chars"
        )
        
        # Try to truncate at a sentence boundary
        truncated = content[:MAX_CHUNK_CHARS]
        
        # Find the last sentence boundary
        last_period = truncated.rfind('. ')
        last_newline = truncated.rfind('\n')
        
        # Use the later boundary if found
        boundary = max(last_period, last_newline)
        if boundary > MAX_CHUNK_CHARS * 0.8:  # Only use if not too far back
            truncated = truncated[:boundary + 1]
        
        return truncated
    
    def _convert_to_concept_objects(
        self,
        raw_concepts: List[Dict],
        chunk_id: str
    ) -> List[Concept]:
        """
        Convert raw concept dictionaries to Concept model objects.
        
        This method validates and converts the raw concept data from the
        Bedrock API into proper Concept model objects.
        
        Args:
            raw_concepts: List of concept dictionaries from BedrockClient.
            chunk_id: The source chunk ID.
        
        Returns:
            List of validated Concept objects.
        """
        concepts = []
        
        for raw in raw_concepts:
            try:
                # Map concept type string to enum
                concept_type_str = raw.get("concept_type", "term").lower()
                concept_type = self._map_concept_type(concept_type_str)
                
                # Get and validate relevance score
                relevance_score = raw.get("relevance_score", 0.5)
                relevance_score = self._validate_relevance_score(relevance_score)
                
                # Create Concept object
                concept = Concept(
                    text=raw.get("text", ""),
                    relevance_score=relevance_score,
                    concept_type=concept_type,
                    context=raw.get("context", ""),
                    source_chunk_id=raw.get("source_chunk_id", chunk_id),
                )
                concepts.append(concept)
                
            except Exception as e:
                logger.warning(
                    f"Failed to convert concept to model object: {e}"
                )
                continue
        
        return concepts
    
    def _map_concept_type(self, type_str: str) -> ConceptType:
        """
        Map a concept type string to the ConceptType enum.
        
        Args:
            type_str: The concept type string (e.g., "term", "definition").
        
        Returns:
            The corresponding ConceptType enum value.
            Defaults to ConceptType.TERM if the string is not recognized.
        """
        type_mapping = {
            "term": ConceptType.TERM,
            "definition": ConceptType.DEFINITION,
            "relationship": ConceptType.RELATIONSHIP,
            "process": ConceptType.PROCESS,
        }
        return type_mapping.get(type_str.lower(), ConceptType.TERM)
    
    def _validate_relevance_score(self, score: float) -> float:
        """
        Validate and clamp relevance score to [0.0, 1.0] range.
        
        Args:
            score: The relevance score to validate.
        
        Returns:
            The score clamped to the valid range [0.0, 1.0].
        """
        try:
            score = float(score)
        except (TypeError, ValueError):
            return 0.5
        
        return max(0.0, min(1.0, score))
