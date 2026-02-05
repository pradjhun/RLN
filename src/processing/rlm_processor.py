"""RLM (Recursive Language Model) Processor for bottom-up recursive processing.

This module implements the RLM approach for question generation:
1. Decompose content into hierarchical chunks (using RecursiveProcessor)
2. Process leaf chunks first (bottom-up)
3. Aggregate concepts from children to parents
4. Generate questions at each level of abstraction

The RLM approach ensures:
- Scalability: Handles arbitrarily long content by processing manageable chunks
- Context awareness: Maintains semantic relationships across chunk boundaries
- Multi-granularity: Generates questions at different levels of abstraction
- Quality: Each LLM call operates on focused, contextually rich content

Requirements: 5.1, 6.3, 7.1
"""

import logging
from typing import Dict, List, Optional, Tuple

from src.models.chunk import Chunk, ChunkTree
from src.models.concept import Concept
from src.models.question import Question
from src.models.enums import QuestionType, DifficultyLevel
from src.processing.recursive_processor import RecursiveProcessor
from src.processing.content_analyzer import ContentAnalyzer
from src.processing.question_generator import QuestionGenerator


# Configure logging
logger = logging.getLogger(__name__)


class ProcessingResult:
    """Result of processing a chunk in the RLM workflow.
    
    Contains the concepts extracted from the chunk and questions generated
    at this level of abstraction.
    
    Attributes:
        concepts: List of concepts extracted from this chunk
        questions: List of questions generated at this abstraction level
        chunk_id: ID of the chunk that was processed
        depth: Depth level in the chunk tree
    """
    
    def __init__(
        self,
        concepts: List[Concept],
        questions: List[Question],
        chunk_id: str,
        depth: int
    ):
        """Initialize ProcessingResult.
        
        Args:
            concepts: List of concepts extracted from the chunk
            questions: List of questions generated at this level
            chunk_id: ID of the processed chunk
            depth: Depth level in the chunk tree
        """
        self.concepts = concepts
        self.questions = questions
        self.chunk_id = chunk_id
        self.depth = depth
    
    def __repr__(self) -> str:
        return (
            f"ProcessingResult(chunk_id={self.chunk_id}, depth={self.depth}, "
            f"concepts={len(self.concepts)}, questions={len(self.questions)})"
        )


class RLMProcessor:
    """
    Recursive Language Model Processor for bottom-up question generation.
    
    This class coordinates the RLM workflow:
    1. Uses RecursiveProcessor to decompose content into chunks
    2. Processes leaf chunks first using ContentAnalyzer
    3. Aggregates child concepts at parent nodes
    4. Generates questions at multiple abstraction levels using QuestionGenerator
    
    The bottom-up approach ensures that:
    - Leaf level: Detailed, fact-based questions about specific concepts
    - Mid level: Integrative questions connecting related concepts
    - Root level: High-level synthesis questions spanning entire content
    
    Attributes:
        recursive_processor: RecursiveProcessor for content decomposition
        content_analyzer: ContentAnalyzer for concept extraction
        question_generator: QuestionGenerator for question generation
    
    Requirements: 5.1, 6.3, 7.1
    """
    
    # Default configuration
    DEFAULT_MAX_CHUNK_SIZE = 2000
    DEFAULT_MIN_CHUNK_SIZE = 200
    
    # Questions per level configuration
    # Higher levels get fewer questions (synthesis vs detail)
    QUESTIONS_PER_LEVEL = {
        0: 2,  # Root level: synthesis questions
        1: 3,  # Mid level: integrative questions
        2: 4,  # Leaf level: detailed questions
    }
    DEFAULT_QUESTIONS_PER_LEVEL = 3
    
    def __init__(
        self,
        recursive_processor: Optional[RecursiveProcessor] = None,
        content_analyzer: Optional[ContentAnalyzer] = None,
        question_generator: Optional[QuestionGenerator] = None,
        max_chunk_size: int = DEFAULT_MAX_CHUNK_SIZE,
        min_chunk_size: int = DEFAULT_MIN_CHUNK_SIZE
    ):
        """
        Initialize the RLMProcessor.
        
        Args:
            recursive_processor: Optional RecursiveProcessor instance.
                               If not provided, a new instance will be created.
            content_analyzer: Optional ContentAnalyzer instance.
                            If not provided, a new instance will be created.
            question_generator: Optional QuestionGenerator instance.
                              If not provided, a new instance will be created.
            max_chunk_size: Maximum chunk size for decomposition (default: 2000).
            min_chunk_size: Minimum chunk size for decomposition (default: 200).
        """
        self.recursive_processor = recursive_processor or RecursiveProcessor(
            max_chunk_size=max_chunk_size,
            min_chunk_size=min_chunk_size
        )
        self.content_analyzer = content_analyzer or ContentAnalyzer()
        self.question_generator = question_generator or QuestionGenerator()
        self.max_chunk_size = max_chunk_size
        self.min_chunk_size = min_chunk_size
    
    def process_chapter(
        self,
        chapter_content: str,
        question_types: List[QuestionType],
        difficulty: DifficultyLevel,
        count: int
    ) -> List[Question]:
        """
        Process a chapter using the RLM approach to generate questions.
        
        This is the main entry point for RLM-based question generation.
        It decomposes the chapter into chunks, processes them bottom-up,
        and generates questions at multiple abstraction levels.
        
        Args:
            chapter_content: The text content of the chapter to process.
            question_types: List of question types to generate.
            difficulty: The difficulty level for questions.
            count: Total number of questions to generate.
        
        Returns:
            List of Question objects generated from the chapter.
            May return fewer questions than requested if there are
            insufficient concepts or processing errors.
        
        Requirements: 5.1, 6.3, 7.1
        """
        if not chapter_content or not chapter_content.strip():
            logger.warning("Empty chapter content provided")
            return []
        
        if not question_types:
            logger.warning("No question types specified")
            return []
        
        if count <= 0:
            logger.warning(f"Invalid question count: {count}")
            return []
        
        logger.info(
            f"Processing chapter ({len(chapter_content)} chars) for "
            f"{count} {difficulty.value} questions"
        )
        
        try:
            # Step 1: Decompose content into hierarchical chunks
            logger.debug("Step 1: Decomposing content into chunks")
            tree = self.recursive_processor.decompose(
                content=chapter_content,
                max_chunk_size=self.max_chunk_size,
                min_chunk_size=self.min_chunk_size
            )
            
            logger.info(
                f"Decomposed into {tree.size()} chunks "
                f"(max depth: {tree.max_depth})"
            )
            
            # Step 2: Process tree bottom-up to extract concepts
            logger.debug("Step 2: Processing tree bottom-up")
            chunk_concepts = self._process_tree_bottom_up(tree)
            
            total_concepts = sum(len(c) for c in chunk_concepts.values())
            logger.info(f"Extracted {total_concepts} concepts from all chunks")
            
            # Step 3: Generate questions at multiple abstraction levels
            logger.debug("Step 3: Generating questions at multiple levels")
            questions = self._generate_questions_multi_level(
                tree=tree,
                chunk_concepts=chunk_concepts,
                question_types=question_types,
                difficulty=difficulty,
                total_count=count
            )
            
            logger.info(f"Generated {len(questions)} questions (requested: {count})")
            return questions
            
        except Exception as e:
            logger.error(f"Error processing chapter: {e}")
            return []
    
    def _process_tree_bottom_up(
        self,
        tree: ChunkTree
    ) -> Dict[str, List[Concept]]:
        """
        Process chunks bottom-up, starting from leaves and aggregating upward.
        
        This implements the RLM conquer phase:
        1. Process all leaf chunks first (direct LLM analysis)
        2. For each parent, aggregate child concepts
        3. Continue up to the root
        
        Args:
            tree: The ChunkTree to process.
        
        Returns:
            Dictionary mapping chunk ID to list of concepts for that chunk.
            Includes both directly extracted concepts (leaves) and
            aggregated concepts (internal nodes).
        
        Requirements: 5.1, 6.3
        """
        chunk_concepts: Dict[str, List[Concept]] = {}
        
        # Get chunks organized by depth (deepest first for bottom-up)
        hierarchy = tree.get_chunk_hierarchy()
        max_depth = tree.max_depth
        
        logger.debug(f"Processing {len(tree.chunks)} chunks bottom-up (max depth: {max_depth})")
        
        # Process from deepest level to root (bottom-up)
        for depth in range(max_depth, -1, -1):
            chunks_at_depth = hierarchy.get(depth, [])
            
            logger.debug(f"Processing {len(chunks_at_depth)} chunks at depth {depth}")
            
            for chunk in chunks_at_depth:
                if chunk.is_leaf():
                    # Leaf node: Direct LLM analysis
                    concepts = self._process_leaf_chunk(chunk)
                else:
                    # Internal node: Aggregate child concepts
                    concepts = self._aggregate_child_concepts(
                        parent_chunk=chunk,
                        child_concepts=chunk_concepts,
                        tree=tree
                    )
                
                chunk_concepts[chunk.id] = concepts
                logger.debug(
                    f"Chunk {chunk.id[:8]}... (depth {depth}): "
                    f"{len(concepts)} concepts"
                )
        
        return chunk_concepts
    
    def _process_leaf_chunk(self, chunk: Chunk) -> List[Concept]:
        """
        Process a leaf chunk by extracting concepts using ContentAnalyzer.
        
        Leaf chunks are the smallest units of content after decomposition.
        They are processed directly by the LLM to extract concepts.
        
        Args:
            chunk: The leaf chunk to process.
        
        Returns:
            List of concepts extracted from the chunk.
        """
        try:
            concepts = self.content_analyzer.analyze_chunk(chunk)
            return concepts
        except Exception as e:
            logger.error(f"Error processing leaf chunk {chunk.id}: {e}")
            return []
    
    def _aggregate_child_concepts(
        self,
        parent_chunk: Chunk,
        child_concepts: Dict[str, List[Concept]],
        tree: ChunkTree
    ) -> List[Concept]:
        """
        Aggregate concepts from child chunks at a parent node.
        
        This implements the RLM merge phase for concepts:
        1. Collect all concepts from child chunks
        2. Use ContentAnalyzer to aggregate and deduplicate
        3. Pass parent context for disambiguation
        
        Args:
            parent_chunk: The parent chunk to aggregate concepts for.
            child_concepts: Dictionary of chunk ID to concepts.
            tree: The ChunkTree for accessing child chunks.
        
        Returns:
            Aggregated list of concepts for the parent chunk.
        
        Requirements: 6.3
        """
        # Collect concepts from all children
        child_concept_lists: List[List[Concept]] = []
        
        for child_id in parent_chunk.children:
            if child_id in child_concepts:
                child_concept_lists.append(child_concepts[child_id])
            else:
                logger.warning(
                    f"Child chunk {child_id} not found in concepts dict"
                )
        
        if not child_concept_lists:
            logger.debug(f"No child concepts to aggregate for {parent_chunk.id}")
            return []
        
        # Aggregate using ContentAnalyzer
        # Pass parent content as context for disambiguation
        aggregated = self.content_analyzer.aggregate_concepts(
            concept_lists=child_concept_lists,
            context=parent_chunk.content[:500]  # First 500 chars as context
        )
        
        return aggregated
    
    def _generate_questions_multi_level(
        self,
        tree: ChunkTree,
        chunk_concepts: Dict[str, List[Concept]],
        question_types: List[QuestionType],
        difficulty: DifficultyLevel,
        total_count: int
    ) -> List[Question]:
        """
        Generate questions at multiple abstraction levels.
        
        This implements multi-level question generation:
        - Leaf level: Detailed, fact-based questions
        - Mid level: Integrative questions connecting concepts
        - Root level: High-level synthesis questions
        
        Args:
            tree: The ChunkTree with processed chunks.
            chunk_concepts: Dictionary of chunk ID to concepts.
            question_types: List of question types to generate.
            difficulty: The difficulty level for questions.
            total_count: Total number of questions to generate.
        
        Returns:
            List of questions from all levels.
        
        Requirements: 7.1
        """
        all_questions: List[Question] = []
        
        # Distribute questions across levels
        level_distribution = self._calculate_level_distribution(
            tree=tree,
            total_count=total_count
        )
        
        logger.debug(f"Question distribution by level: {level_distribution}")
        
        # Get hierarchy for level-based processing
        hierarchy = tree.get_chunk_hierarchy()
        
        # Generate questions at each level
        for depth, count_for_level in level_distribution.items():
            if count_for_level <= 0:
                continue
            
            chunks_at_depth = hierarchy.get(depth, [])
            if not chunks_at_depth:
                continue
            
            # Collect concepts from chunks at this level
            level_concepts: List[Concept] = []
            for chunk in chunks_at_depth:
                if chunk.id in chunk_concepts:
                    level_concepts.extend(chunk_concepts[chunk.id])
            
            if not level_concepts:
                logger.debug(f"No concepts at depth {depth}, skipping")
                continue
            
            # Rank concepts by relevance
            ranked_concepts = self.content_analyzer.rank_concepts(level_concepts)
            
            # Generate questions for this level
            level_questions = self._generate_questions_for_level(
                concepts=ranked_concepts,
                question_types=question_types,
                difficulty=difficulty,
                count=count_for_level,
                depth=depth
            )
            
            all_questions.extend(level_questions)
            logger.debug(
                f"Generated {len(level_questions)} questions at depth {depth}"
            )
        
        return all_questions
    
    def _calculate_level_distribution(
        self,
        tree: ChunkTree,
        total_count: int
    ) -> Dict[int, int]:
        """
        Calculate how many questions to generate at each depth level.
        
        Distribution strategy:
        - More questions at leaf level (detailed)
        - Fewer questions at root level (synthesis)
        - Proportional to number of chunks at each level
        
        Args:
            tree: The ChunkTree to analyze.
            total_count: Total number of questions to generate.
        
        Returns:
            Dictionary mapping depth level to question count.
        """
        hierarchy = tree.get_chunk_hierarchy()
        max_depth = tree.max_depth
        
        if max_depth == 0:
            # Single chunk, all questions at root
            return {0: total_count}
        
        # Calculate weights for each level
        # Deeper levels (leaves) get more weight
        level_weights: Dict[int, float] = {}
        total_weight = 0.0
        
        for depth in range(max_depth + 1):
            chunks_at_depth = len(hierarchy.get(depth, []))
            if chunks_at_depth == 0:
                continue
            
            # Weight increases with depth (leaves get more questions)
            # Also consider number of chunks at each level
            depth_factor = (depth + 1) / (max_depth + 1)
            weight = depth_factor * min(chunks_at_depth, 5)  # Cap chunk influence
            level_weights[depth] = weight
            total_weight += weight
        
        if total_weight == 0:
            return {0: total_count}
        
        # Distribute questions proportionally
        distribution: Dict[int, int] = {}
        remaining = total_count
        
        for depth in sorted(level_weights.keys()):
            if remaining <= 0:
                break
            
            proportion = level_weights[depth] / total_weight
            count = max(1, int(total_count * proportion))
            count = min(count, remaining)
            
            distribution[depth] = count
            remaining -= count
        
        # Assign any remaining to the deepest level with questions
        if remaining > 0 and distribution:
            max_depth_with_questions = max(distribution.keys())
            distribution[max_depth_with_questions] += remaining
        
        return distribution
    
    def _generate_questions_for_level(
        self,
        concepts: List[Concept],
        question_types: List[QuestionType],
        difficulty: DifficultyLevel,
        count: int,
        depth: int
    ) -> List[Question]:
        """
        Generate questions for a specific abstraction level.
        
        Args:
            concepts: Ranked list of concepts for this level.
            question_types: List of question types to generate.
            difficulty: The difficulty level.
            count: Number of questions to generate.
            depth: The depth level (for logging).
        
        Returns:
            List of generated questions.
        """
        if not concepts or count <= 0:
            return []
        
        questions: List[Question] = []
        
        # Distribute count across question types
        type_count = len(question_types)
        questions_per_type = max(1, count // type_count)
        
        for i, question_type in enumerate(question_types):
            # Last type gets any remaining
            type_questions_count = questions_per_type
            if i == type_count - 1:
                type_questions_count = count - len(questions)
            
            if type_questions_count <= 0:
                break
            
            # Generate questions of this type
            type_questions = self.question_generator.generate_questions(
                concepts=concepts,
                question_type=question_type,
                difficulty=difficulty,
                count=type_questions_count
            )
            
            questions.extend(type_questions)
            
            if len(questions) >= count:
                break
        
        return questions[:count]
    
    def process_recursive(
        self,
        chunk: Chunk,
        tree: ChunkTree,
        question_types: List[QuestionType],
        difficulty: DifficultyLevel,
        questions_per_level: Optional[Dict[int, int]] = None
    ) -> ProcessingResult:
        """
        Recursively process a chunk and its children bottom-up.
        
        This is an alternative entry point that processes a single chunk
        and its subtree recursively. Useful for processing specific
        branches of a chunk tree.
        
        Args:
            chunk: The chunk to process.
            tree: The ChunkTree containing all chunks.
            question_types: List of question types to generate.
            difficulty: The difficulty level.
            questions_per_level: Optional dict mapping depth to question count.
                               Uses defaults if not provided.
        
        Returns:
            ProcessingResult containing concepts and questions for this chunk.
        
        Requirements: 5.1, 6.3, 7.1
        """
        if questions_per_level is None:
            questions_per_level = self.QUESTIONS_PER_LEVEL
        
        if chunk.is_leaf():
            # LEAF NODE: Direct LLM processing
            concepts = self._process_leaf_chunk(chunk)
            
            # Generate questions at leaf level
            questions_count = questions_per_level.get(
                chunk.depth, self.DEFAULT_QUESTIONS_PER_LEVEL
            )
            
            questions = []
            if concepts and questions_count > 0:
                questions = self._generate_questions_for_level(
                    concepts=concepts,
                    question_types=question_types,
                    difficulty=difficulty,
                    count=questions_count,
                    depth=chunk.depth
                )
            
            return ProcessingResult(
                concepts=concepts,
                questions=questions,
                chunk_id=chunk.id,
                depth=chunk.depth
            )
        
        # INTERNAL NODE: Process children recursively, then aggregate
        child_results: List[ProcessingResult] = []
        
        for child_id in chunk.children:
            child_chunk = tree.get_chunk(child_id)
            if child_chunk is None:
                logger.warning(f"Child chunk {child_id} not found in tree")
                continue
            
            child_result = self.process_recursive(
                chunk=child_chunk,
                tree=tree,
                question_types=question_types,
                difficulty=difficulty,
                questions_per_level=questions_per_level
            )
            child_results.append(child_result)
        
        # Aggregate child concepts
        child_concept_lists = [r.concepts for r in child_results if r.concepts]
        
        aggregated_concepts = self.content_analyzer.aggregate_concepts(
            concept_lists=child_concept_lists,
            context=chunk.content[:500]
        )
        
        # Generate additional questions at this level of abstraction
        questions_count = questions_per_level.get(
            chunk.depth, self.DEFAULT_QUESTIONS_PER_LEVEL
        )
        
        additional_questions = []
        if aggregated_concepts and questions_count > 0:
            additional_questions = self._generate_questions_for_level(
                concepts=aggregated_concepts,
                question_types=question_types,
                difficulty=difficulty,
                count=questions_count,
                depth=chunk.depth
            )
        
        # Merge child questions with new questions
        all_questions = []
        for result in child_results:
            all_questions.extend(result.questions)
        all_questions.extend(additional_questions)
        
        return ProcessingResult(
            concepts=aggregated_concepts,
            questions=all_questions,
            chunk_id=chunk.id,
            depth=chunk.depth
        )


    def process_chapter_fast(
        self,
        chapter_content: str,
        question_types: List[QuestionType],
        difficulty: DifficultyLevel,
        count: int
    ) -> List[Question]:
        """
        Fast mode: Generate questions directly from content without full RLM processing.
        
        This is a simplified approach that:
        1. Extracts concepts from a sample of the content (1 LLM call)
        2. Generates all questions in one batch (1 LLM call per question type)
        
        Much faster than full RLM (2-3 LLM calls vs 10-20+) but may produce
        slightly lower quality questions for very long content.
        
        Args:
            chapter_content: The text content of the chapter to process.
            question_types: List of question types to generate.
            difficulty: The difficulty level for questions.
            count: Total number of questions to generate.
        
        Returns:
            List of Question objects generated from the chapter.
        """
        if not chapter_content or not chapter_content.strip():
            logger.warning("Empty chapter content provided")
            return []
        
        if not question_types:
            logger.warning("No question types specified")
            return []
        
        if count <= 0:
            logger.warning(f"Invalid question count: {count}")
            return []
        
        logger.info(
            f"FAST MODE: Processing chapter ({len(chapter_content)} chars) for "
            f"{count} {difficulty.value} questions"
        )
        
        try:
            # Step 1: Create a single chunk from the content (sample if too long)
            max_content_for_analysis = 8000  # ~2000 tokens
            if len(chapter_content) > max_content_for_analysis:
                # Sample from beginning, middle, and end
                third = max_content_for_analysis // 3
                sample = (
                    chapter_content[:third] + 
                    "\n...\n" + 
                    chapter_content[len(chapter_content)//2 - third//2 : len(chapter_content)//2 + third//2] +
                    "\n...\n" +
                    chapter_content[-third:]
                )
            else:
                sample = chapter_content
            
            # Create a single chunk for concept extraction
            from src.models.chunk import Chunk
            chunk = Chunk(
                id="fast_chunk",
                content=sample,
                start_position=0,
                end_position=len(sample),
                depth=0,
                parent_id=None,
                children=[]
            )
            
            # Step 2: Extract concepts (1 LLM call)
            logger.debug("Fast mode: Extracting concepts")
            concepts = self.content_analyzer.analyze_chunk(chunk)
            
            if not concepts:
                logger.warning("No concepts extracted in fast mode")
                return []
            
            logger.info(f"Fast mode: Extracted {len(concepts)} concepts")
            
            # Step 3: Rank concepts
            ranked_concepts = self.content_analyzer.rank_concepts(concepts)
            
            # Step 4: Generate questions (1 LLM call per question type)
            questions: List[Question] = []
            type_count = len(question_types)
            questions_per_type = max(1, count // type_count)
            
            for i, question_type in enumerate(question_types):
                type_questions_count = questions_per_type
                if i == type_count - 1:
                    type_questions_count = count - len(questions)
                
                if type_questions_count <= 0:
                    break
                
                logger.debug(f"Fast mode: Generating {type_questions_count} {question_type.value} questions")
                
                type_questions = self.question_generator.generate_questions(
                    concepts=ranked_concepts,
                    question_type=question_type,
                    difficulty=difficulty,
                    count=type_questions_count
                )
                
                questions.extend(type_questions)
                
                if len(questions) >= count:
                    break
            
            logger.info(f"Fast mode: Generated {len(questions)} questions (requested: {count})")
            return questions[:count]
            
        except Exception as e:
            logger.error(f"Error in fast mode processing: {e}")
            return []
