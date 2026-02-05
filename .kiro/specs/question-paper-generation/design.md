# Design Document: Question Paper Generation System

## Overview

The Question Paper Generation System is a recursive content processing application that automatically generates contextually relevant questions from educational materials. The system employs a recursive decomposition strategy inspired by recursive language model (RLM) techniques to break down large chapters into manageable chunks, extract key concepts, and generate questions at various difficulty levels.

The core innovation is the recursive processing pipeline that:
1. Decomposes chapters hierarchically into semantic chunks
2. Analyzes each chunk to extract concepts with relevance scoring
3. Generates questions bottom-up from leaf chunks to parent sections
4. Aggregates and refines questions into a coherent question paper

This approach ensures that questions are generated with appropriate context and that the system can handle books of arbitrary length and complexity.

## Recursive Language Model (RLM) Implementation

The system implements the RLM technique through a divide-conquer-merge strategy that processes content recursively:

### RLM Core Principles Applied

**1. Recursive Decomposition (Divide Phase)**

The RLM approach handles long documents by recursively breaking them into smaller, contextually meaningful chunks. Our implementation:

```
Chapter (10,000 chars)
    ├─ Section 1 (3,000 chars)
    │   ├─ Subsection 1.1 (1,500 chars) [LEAF]
    │   └─ Subsection 1.2 (1,500 chars) [LEAF]
    ├─ Section 2 (4,000 chars)
    │   ├─ Subsection 2.1 (2,000 chars) [LEAF]
    │   └─ Subsection 2.2 (2,000 chars) [LEAF]
    └─ Section 3 (3,000 chars)
        ├─ Subsection 3.1 (1,500 chars) [LEAF]
        └─ Subsection 3.2 (1,500 chars) [LEAF]
```

Each leaf node is small enough to fit within LLM context windows while preserving semantic coherence.

**2. Bottom-Up Processing (Conquer Phase)**

Following RLM methodology, we process leaf nodes first, then aggregate results upward:

```python
def process_recursive(chunk: Chunk, chunks: Dict[ChunkId, Chunk]) -> ProcessingResult:
    """
    RLM-style recursive processing: process children first, then aggregate.
    """
    if not chunk.children:
        # LEAF NODE: Direct LLM processing
        concepts = content_analyzer.analyze_chunk(chunk)
        questions = question_generator.generate_questions(concepts, params)
        return ProcessingResult(concepts=concepts, questions=questions)
    
    # INTERNAL NODE: Process children recursively, then aggregate
    child_results = []
    for child_id in chunk.children:
        child_chunk = chunks[child_id]
        child_result = process_recursive(child_chunk, chunks)
        child_results.append(child_result)
    
    # Aggregate child results with context from current chunk
    aggregated_concepts = content_analyzer.aggregate_concepts(
        [r.concepts for r in child_results],
        context=chunk.content  # Parent context for disambiguation
    )
    
    # Generate additional questions at this level of abstraction
    additional_questions = question_generator.generate_questions(
        aggregated_concepts,
        params,
        level=chunk.depth  # Higher-level questions for parent chunks
    )
    
    # Merge child questions with new questions
    all_questions = merge_questions(
        [r.questions for r in child_results] + [additional_questions]
    )
    
    return ProcessingResult(concepts=aggregated_concepts, questions=all_questions)
```

**3. Context Preservation Across Levels**

RLM maintains context by passing information between recursion levels:

- **Downward context**: Parent chunk content provides context for interpreting child chunks
- **Upward aggregation**: Child concepts and questions inform parent-level processing
- **Sibling awareness**: Adjacent chunks share boundary context to maintain continuity

**4. Multi-Level Question Generation**

Unlike flat processing, RLM enables generating questions at different abstraction levels:

- **Leaf level** (depth 2-3): Detailed, fact-based questions about specific concepts
  - Example: "What is the function of chloroplasts in photosynthesis?"
  
- **Mid level** (depth 1): Integrative questions connecting related concepts
  - Example: "How do the light-dependent reactions and Calvin cycle work together?"
  
- **Root level** (depth 0): High-level synthesis questions spanning entire chapter
  - Example: "Compare and contrast photosynthesis and cellular respiration in terms of energy flow."

### RLM Workflow Implementation

```python
def generate_question_paper_rlm(book_id, chapter_ids, params):
    """
    Complete RLM-based question generation workflow.
    """
    # Phase 1: DECOMPOSE - Build recursive chunk tree
    chapters = book_manager.get_chapters(book_id, chapter_ids)
    chunk_trees = []
    
    for chapter in chapters:
        tree = recursive_processor.decompose(
            content=chapter.content,
            max_chunk_size=2000,  # Fits in LLM context
            min_chunk_size=200     # Minimum meaningful unit
        )
        chunk_trees.append(tree)
    
    # Phase 2: PROCESS RECURSIVELY - Bottom-up concept extraction and question generation
    all_results = []
    for tree in chunk_trees:
        result = process_recursive(tree.root, tree.chunks)
        all_results.append(result)
    
    # Phase 3: MERGE - Combine results from all chapters
    final_concepts = content_analyzer.aggregate_concepts(
        [r.concepts for r in all_results]
    )
    
    final_questions = merge_and_deduplicate(
        [r.questions for r in all_results]
    )
    
    # Phase 4: REFINE - Select best questions and format
    selected_questions = select_questions(
        final_questions,
        params.total_count,
        params.distribution
    )
    
    paper = assembler.assemble(selected_questions, params)
    
    return paper
```

### RLM Advantages for Question Generation

1. **Scalability**: Handles arbitrarily long books by processing manageable chunks
2. **Context awareness**: Maintains semantic relationships across chunk boundaries
3. **Multi-granularity**: Generates questions at different levels of abstraction
4. **Efficiency**: Parallelizable processing of independent subtrees
5. **Quality**: Each LLM call operates on focused, contextually rich content

### RLM vs. Flat Processing Comparison

| Aspect | Flat Processing | RLM Processing |
|--------|----------------|----------------|
| Context window | Limited to single chunk | Hierarchical context |
| Question diversity | Single abstraction level | Multiple levels |
| Scalability | Fails on long documents | Handles any length |
| Concept relationships | Local only | Local + hierarchical |
| Processing | Sequential | Parallelizable |

### Example: RLM Processing Flow

For a chapter on "Photosynthesis":

```
1. DECOMPOSE:
   Chapter: "Photosynthesis" (8000 chars)
   ├─ Intro (1500 chars) [LEAF]
   ├─ Light Reactions (3000 chars)
   │  ├─ Thylakoid (1500 chars) [LEAF]
   │  └─ Electron Transport (1500 chars) [LEAF]
   └─ Calvin Cycle (3500 chars)
      ├─ Carbon Fixation (1800 chars) [LEAF]
      └─ Regeneration (1700 chars) [LEAF]

2. PROCESS (Bottom-Up):
   
   Leaf: "Thylakoid" (1500 chars)
   → Concepts: [chlorophyll, light absorption, photosystem II]
   → Questions: ["What is the role of chlorophyll?", ...]
   
   Leaf: "Electron Transport" (1500 chars)
   → Concepts: [electron carriers, ATP synthesis, NADPH]
   → Questions: ["How is ATP generated?", ...]
   
   Parent: "Light Reactions" (aggregate)
   → Concepts: [light energy conversion, ATP, NADPH] (merged + new)
   → Questions: ["How do light reactions produce energy carriers?", ...] (higher-level)
   
   [Similar for Calvin Cycle branch]
   
   Root: "Photosynthesis" (aggregate all)
   → Concepts: [energy conversion, glucose synthesis, overall process]
   → Questions: ["Explain the complete photosynthesis process", ...] (synthesis-level)

3. MERGE & REFINE:
   - Deduplicate similar questions
   - Select best questions across all levels
   - Ensure distribution matches parameters
   - Format into final question paper
```

This RLM implementation ensures that questions are generated with full contextual awareness while handling documents of any size efficiently.

## Architecture

The system follows a layered architecture with clear separation of concerns:

### High-Level Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                     Presentation Layer                       │
│  (API Endpoints, Request Validation, Response Formatting)   │
└─────────────────────────────────────────────────────────────┘
                              ↓
┌─────────────────────────────────────────────────────────────┐
│                    Application Layer                         │
│  (Question Generation Orchestrator, Parameter Management)   │
└─────────────────────────────────────────────────────────────┘
                              ↓
┌─────────────────────────────────────────────────────────────┐
│                      Processing Layer                        │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐     │
│  │  Recursive   │  │   Content    │  │   Question   │     │
│  │  Processor   │→ │   Analyzer   │→ │  Generator   │     │
│  └──────────────┘  └──────────────┘  └──────────────┘     │
└─────────────────────────────────────────────────────────────┘
                              ↓
┌─────────────────────────────────────────────────────────────┐
│                       Storage Layer                          │
│  (Book Storage, Metadata Storage, Cache Management)         │
└─────────────────────────────────────────────────────────────┘
```

### Component Responsibilities

**Presentation Layer:**
- Handles HTTP requests and responses
- Validates input parameters
- Formats output (JSON, PDF, text)
- Manages user sessions and authentication

**Application Layer:**
- Orchestrates the question generation workflow
- Manages generation parameters and configuration
- Coordinates between processing components
- Handles progress tracking and error reporting

**Processing Layer:**
- **Recursive Processor**: Decomposes content into hierarchical chunks
- **Content Analyzer**: Extracts concepts and assigns relevance scores
- **Question Generator**: Creates questions from concepts using LLM

**Storage Layer:**
- Persists uploaded books and metadata
- Caches intermediate processing results
- Stores generated question papers

## Components and Interfaces

### 1. Book Manager

**Responsibility:** Handles book upload, parsing, storage, and retrieval.

**Interface:**
```python
class BookManager:
    def upload_book(user_id: str, file: File, metadata: BookMetadata) -> BookId
    def get_book(book_id: BookId) -> Book
    def list_books(user_id: str) -> List[BookSummary]
    def delete_book(book_id: BookId) -> bool
    def extract_chapters(book_id: BookId) -> List[Chapter]
```

**Key Operations:**
- `upload_book`: Accepts PDF or text files, extracts content, assigns unique ID
- `get_book`: Retrieves complete book content and structure
- `list_books`: Returns all books for a user with metadata
- `delete_book`: Removes book and associated data
- `extract_chapters`: Analyzes book structure to identify chapter boundaries

**Implementation Notes:**
- Use PDF parsing library (e.g., PyPDF2, pdfplumber) for PDF extraction
- Implement chapter detection using heuristics (heading patterns, page breaks, TOC analysis)
- Store books in object storage (S3, local filesystem) with metadata in database
- Support incremental loading for large books

### 2. Recursive Processor

**Responsibility:** Decomposes chapters into hierarchical chunks for analysis.

**Interface:**
```python
class RecursiveProcessor:
    def decompose(content: str, max_chunk_size: int, min_chunk_size: int) -> ChunkTree
    def get_leaf_chunks(tree: ChunkTree) -> List[Chunk]
    def get_chunk_hierarchy(tree: ChunkTree) -> Dict[ChunkId, List[ChunkId]]
```

**Data Structures:**
```python
class Chunk:
    id: ChunkId
    content: str
    start_position: int
    end_position: int
    depth: int
    parent_id: Optional[ChunkId]
    children: List[ChunkId]

class ChunkTree:
    root: Chunk
    chunks: Dict[ChunkId, Chunk]
    max_depth: int
```

**Decomposition Algorithm:**
1. Start with full chapter as root chunk
2. If chunk size > max_chunk_size:
   - Split at semantic boundaries (paragraphs, sections, sentences)
   - Create child chunks
   - Recursively process each child
3. If chunk size ≤ min_chunk_size:
   - Mark as leaf node
   - Stop recursion
4. Maintain parent-child relationships in tree structure

**Detailed Chunking Implementation:**

```python
def decompose(content: str, max_chunk_size: int, min_chunk_size: int) -> ChunkTree:
    """
    Recursively decompose content into hierarchical chunks.
    
    Args:
        content: The text content to decompose
        max_chunk_size: Maximum characters per chunk before splitting
        min_chunk_size: Minimum characters per chunk (stop recursion)
    
    Returns:
        ChunkTree with hierarchical structure
    """
    root_chunk = Chunk(
        id=generate_chunk_id(),
        content=content,
        start_position=0,
        end_position=len(content),
        depth=0,
        parent_id=None,
        children=[]
    )
    
    chunks = {root_chunk.id: root_chunk}
    _decompose_recursive(root_chunk, chunks, max_chunk_size, min_chunk_size)
    
    return ChunkTree(
        root=root_chunk,
        chunks=chunks,
        max_depth=_calculate_max_depth(chunks)
    )

def _decompose_recursive(
    chunk: Chunk,
    chunks: Dict[ChunkId, Chunk],
    max_size: int,
    min_size: int
) -> None:
    """Recursively split a chunk if it exceeds max_size."""
    
    # Base case: chunk is small enough
    if len(chunk.content) <= max_size:
        return
    
    # Try to split at semantic boundaries
    splits = _find_split_points(chunk.content, max_size)
    
    if not splits:
        # Cannot split further (e.g., single long paragraph)
        return
    
    # Create child chunks
    for i, (start, end) in enumerate(splits):
        child_content = chunk.content[start:end]
        child_chunk = Chunk(
            id=generate_chunk_id(),
            content=child_content,
            start_position=chunk.start_position + start,
            end_position=chunk.start_position + end,
            depth=chunk.depth + 1,
            parent_id=chunk.id,
            children=[]
        )
        
        chunk.children.append(child_chunk.id)
        chunks[child_chunk.id] = child_chunk
        
        # Recursively process child if still too large
        if len(child_content) > max_size:
            _decompose_recursive(child_chunk, chunks, max_size, min_size)

def _find_split_points(content: str, max_size: int) -> List[Tuple[int, int]]:
    """
    Find optimal split points in content based on semantic boundaries.
    
    Priority order:
    1. Double newline (paragraph breaks)
    2. Single newline (line breaks)
    3. Sentence boundaries (. ! ?)
    4. Word boundaries (spaces)
    
    Returns list of (start, end) positions for each chunk.
    """
    splits = []
    current_pos = 0
    
    while current_pos < len(content):
        # Calculate target end position
        target_end = min(current_pos + max_size, len(content))
        
        if target_end == len(content):
            # Last chunk
            splits.append((current_pos, target_end))
            break
        
        # Try to find semantic boundary near target_end
        split_pos = _find_nearest_boundary(
            content,
            current_pos,
            target_end,
            search_window=200  # Look 200 chars before/after target
        )
        
        if split_pos is None:
            # No good boundary found, split at target
            split_pos = target_end
        
        splits.append((current_pos, split_pos))
        current_pos = split_pos
    
    return splits

def _find_nearest_boundary(
    content: str,
    start: int,
    target: int,
    search_window: int
) -> Optional[int]:
    """
    Find the nearest semantic boundary to target position.
    
    Searches within [target - search_window, target + search_window].
    """
    search_start = max(start, target - search_window)
    search_end = min(len(content), target + search_window)
    search_text = content[search_start:search_end]
    
    # Priority 1: Paragraph breaks (double newline)
    paragraph_breaks = [
        m.end() for m in re.finditer(r'\n\s*\n', search_text)
    ]
    if paragraph_breaks:
        # Find closest to target
        closest = min(
            paragraph_breaks,
            key=lambda pos: abs((search_start + pos) - target)
        )
        return search_start + closest
    
    # Priority 2: Single newlines
    newlines = [
        m.end() for m in re.finditer(r'\n', search_text)
    ]
    if newlines:
        closest = min(newlines, key=lambda pos: abs((search_start + pos) - target))
        return search_start + closest
    
    # Priority 3: Sentence boundaries
    sentences = [
        m.end() for m in re.finditer(r'[.!?]\s+', search_text)
    ]
    if sentences:
        closest = min(sentences, key=lambda pos: abs((search_start + pos) - target))
        return search_start + closest
    
    # Priority 4: Word boundaries
    words = [
        m.end() for m in re.finditer(r'\s+', search_text)
    ]
    if words:
        closest = min(words, key=lambda pos: abs((search_start + pos) - target))
        return search_start + closest
    
    # No boundary found
    return None
```

**Semantic Boundary Detection:**
- **Paragraph breaks** (double newline): Highest priority, preserves logical sections
- **Line breaks** (single newline): Second priority, maintains readability
- **Sentence boundaries** (. ! ?): Third priority, keeps complete thoughts
- **Word boundaries** (spaces): Fallback, avoids splitting words
- **Search window**: Looks 200 characters before/after target position to find best boundary
- **Context preservation**: Each chunk is self-contained at semantic boundaries

**Chunking Example:**

For a chapter with content:
```
Introduction to Photosynthesis

Photosynthesis is the process by which plants convert light energy into chemical energy. This process occurs in the chloroplasts of plant cells.

The light-dependent reactions occur in the thylakoid membranes. These reactions capture light energy and convert it to ATP and NADPH.

The Calvin cycle uses ATP and NADPH to fix carbon dioxide into glucose. This process occurs in the stroma of the chloroplast.
```

With `max_chunk_size=150`, the decomposition would create:
- **Chunk 1**: "Introduction to Photosynthesis\n\nPhotosynthesis is the process by which plants convert light energy into chemical energy. This process occurs in the chloroplasts of plant cells."
- **Chunk 2**: "The light-dependent reactions occur in the thylakoid membranes. These reactions capture light energy and convert it to ATP and NADPH."
- **Chunk 3**: "The Calvin cycle uses ATP and NADPH to fix carbon dioxide into glucose. This process occurs in the stroma of the chloroplast."

Each chunk respects paragraph boundaries and contains complete semantic units.

### 3. Content Analyzer

**Responsibility:** Extracts key concepts and relationships from text chunks.

**Interface:**
```python
class ContentAnalyzer:
    def analyze_chunk(chunk: Chunk) -> ConceptSet
    def aggregate_concepts(concept_sets: List[ConceptSet]) -> ConceptSet
    def rank_concepts(concepts: ConceptSet, top_k: int) -> List[Concept]
```

**Data Structures:**
```python
class Concept:
    text: str
    relevance_score: float
    concept_type: ConceptType  # TERM, DEFINITION, RELATIONSHIP, PROCESS
    context: str
    source_chunk_id: ChunkId

class ConceptSet:
    concepts: List[Concept]
    chunk_id: ChunkId
```

**Analysis Strategy:**
- Use AWS Bedrock with Claude 3.5 Sonnet to extract concepts from each chunk
- Prompt template: "Extract key concepts, definitions, and relationships from the following text. For each concept, provide a relevance score (0-1)."
- Parse LLM response into structured Concept objects
- Aggregate concepts from sibling chunks by merging and deduplicating
- Rank concepts by relevance score for question generation prioritization

**AWS Bedrock Integration:**
- Model: `anthropic.claude-3-5-sonnet-20241022-v2:0`
- Use boto3 bedrock-runtime client with local AWS credentials
- Implement retry logic with exponential backoff for API rate limits
- Handle token limits (200K input, 8K output for Claude 3.5 Sonnet)

### 4. Question Generator

**Responsibility:** Generates questions from concepts based on parameters.

**Interface:**
```python
class QuestionGenerator:
    def generate_questions(
        concepts: List[Concept],
        params: GenerationParams
    ) -> List[Question]
    
    def generate_by_type(
        concept: Concept,
        question_type: QuestionType,
        difficulty: DifficultyLevel
    ) -> Question
    
    def create_distractors(
        correct_answer: str,
        related_concepts: List[Concept],
        count: int
    ) -> List[str]
```

**Data Structures:**
```python
class GenerationParams:
    difficulty_levels: List[DifficultyLevel]  # EASY, MEDIUM, HARD
    question_types: List[QuestionType]  # MULTIPLE_CHOICE, SHORT_ANSWER, ESSAY
    total_count: int
    distribution: Dict[QuestionType, int]  # How many of each type

class Question:
    id: QuestionId
    text: str
    question_type: QuestionType
    difficulty: DifficultyLevel
    source_concept: Concept
    options: Optional[List[str]]  # For multiple choice
    answer_key: Optional[str]
    points: int

class QuestionType(Enum):
    MULTIPLE_CHOICE = "multiple_choice"
    SHORT_ANSWER = "short_answer"
    ESSAY = "essay"

class DifficultyLevel(Enum):
    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"
```

**Generation Strategy:**

**For Multiple Choice Questions:**
- Prompt: "Generate a {difficulty} multiple choice question about {concept}. Provide the question, correct answer, and 3 plausible distractors."
- Parse response to extract question text, options, and correct answer
- Use related concepts to create contextually relevant distractors

**For Short Answer Questions:**
- Prompt: "Generate a {difficulty} short answer question about {concept}. Provide the question and a sample answer."
- Extract question text and answer key

**For Essay Questions:**
- Prompt: "Generate a {difficulty} essay question about {concept}. The question should require analysis and synthesis."
- Extract question text and grading rubric

**Difficulty Calibration:**
- EASY: Recall and recognition (definitions, facts)
- MEDIUM: Application and analysis (explain, compare)
- HARD: Synthesis and evaluation (analyze, critique, create)

**AWS Bedrock Integration:**
- Model: `anthropic.claude-3-5-sonnet-20241022-v2:0`
- Use boto3 bedrock-runtime client with local AWS credentials
- Configure temperature=0.7 for creative question generation
- Implement structured output parsing for consistent question format
- Handle API throttling and implement retry logic

### 5. Question Paper Assembler

**Responsibility:** Aggregates, deduplicates, and formats questions into final output.

**Interface:**
```python
class QuestionPaperAssembler:
    def assemble(
        questions: List[Question],
        params: GenerationParams,
        format_options: FormatOptions
    ) -> QuestionPaper
    
    def deduplicate(questions: List[Question]) -> List[Question]
    def organize(questions: List[Question], strategy: OrganizationStrategy) -> List[Question]
    def format_output(paper: QuestionPaper, format: OutputFormat) -> bytes
```

**Data Structures:**
```python
class QuestionPaper:
    title: str
    metadata: PaperMetadata
    sections: List[QuestionSection]
    answer_key: Optional[AnswerKey]

class QuestionSection:
    title: str
    instructions: str
    questions: List[Question]

class OrganizationStrategy(Enum):
    BY_DIFFICULTY = "by_difficulty"
    BY_TYPE = "by_type"
    BY_TOPIC = "by_topic"
    MIXED = "mixed"

class OutputFormat(Enum):
    PDF = "pdf"
    TEXT = "text"
    JSON = "json"
```

**Assembly Process:**
1. **Deduplication**: Compare questions using similarity metrics (e.g., cosine similarity of embeddings)
2. **Selection**: If more questions than requested, select highest quality based on:
   - Concept relevance scores
   - Diversity of topics covered
   - Distribution across difficulty levels
3. **Organization**: Arrange questions according to strategy
4. **Formatting**: Apply formatting rules for output format

### 6. Generation Orchestrator

**Responsibility:** Coordinates the entire question generation workflow.

**Interface:**
```python
class GenerationOrchestrator:
    def generate_question_paper(
        book_id: BookId,
        chapter_ids: List[ChapterId],
        params: GenerationParams
    ) -> QuestionPaper
    
    def get_progress(job_id: JobId) -> ProgressStatus
    def cancel_job(job_id: JobId) -> bool
```

**Workflow:**
```python
def generate_question_paper(book_id, chapter_ids, params):
    # 1. Retrieve chapters
    chapters = book_manager.get_chapters(book_id, chapter_ids)
    
    # 2. Recursive decomposition
    chunk_trees = []
    for chapter in chapters:
        tree = recursive_processor.decompose(
            chapter.content,
            max_chunk_size=2000,
            min_chunk_size=200
        )
        chunk_trees.append(tree)
    
    # 3. Extract concepts from leaf chunks
    all_concepts = []
    for tree in chunk_trees:
        leaf_chunks = recursive_processor.get_leaf_chunks(tree)
        for chunk in leaf_chunks:
            concepts = content_analyzer.analyze_chunk(chunk)
            all_concepts.extend(concepts.concepts)
    
    # 4. Aggregate and rank concepts
    aggregated = content_analyzer.aggregate_concepts(all_concepts)
    top_concepts = content_analyzer.rank_concepts(aggregated, top_k=params.total_count * 2)
    
    # 5. Generate questions
    questions = question_generator.generate_questions(top_concepts, params)
    
    # 6. Assemble question paper
    paper = assembler.assemble(questions, params, format_options)
    
    return paper
```

## Data Models

### Book
```python
class Book:
    id: BookId
    user_id: UserId
    title: str
    author: Optional[str]
    upload_date: datetime
    file_type: FileType  # PDF, TEXT
    content: str
    chapters: List[Chapter]
    metadata: Dict[str, Any]

class Chapter:
    id: ChapterId
    book_id: BookId
    title: str
    chapter_number: int
    start_page: Optional[int]
    end_page: Optional[int]
    content: str
```

### Processing State
```python
class GenerationJob:
    id: JobId
    user_id: UserId
    book_id: BookId
    chapter_ids: List[ChapterId]
    params: GenerationParams
    status: JobStatus  # PENDING, PROCESSING, COMPLETED, FAILED
    progress: float  # 0.0 to 1.0
    created_at: datetime
    completed_at: Optional[datetime]
    result: Optional[QuestionPaper]
    error: Optional[str]
```

## Correctness Properties


A property is a characteristic or behavior that should hold true across all valid executions of a system—essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.

### Property 1: Text File Round-Trip Preservation

*For any* text content, storing it as a book and then retrieving it should return content that is identical to the original.

**Validates: Requirements 1.2, 1.5**

### Property 2: PDF Parsing Robustness

*For any* valid PDF file, parsing should either successfully extract non-empty text content or return a descriptive error message, but never crash or hang.

**Validates: Requirements 1.1, 1.3**

### Property 3: Book ID Uniqueness

*For any* set of books uploaded by any user, all assigned book IDs should be unique across the entire system.

**Validates: Requirements 1.4**

### Property 4: User Book Isolation

*For any* user and any set of books in the system, listing books for that user should return exactly the books belonging to that user and no books belonging to other users.

**Validates: Requirements 2.1**

### Property 5: Retrieved Book Completeness

*For any* book that has been successfully uploaded, retrieving it should return an object containing all required fields: id, title, upload_date, content, and chapters list.

**Validates: Requirements 2.2, 2.3**

### Property 6: Deletion Completeness

*For any* book, after deletion, attempting to retrieve that book should fail with an error, and the book should not appear in any user's book list.

**Validates: Requirements 2.4**

### Property 7: Chapter Extraction Consistency

*For any* book and any selected set of chapters from that book, the extracted chapter content should match the corresponding sections of the original book content.

**Validates: Requirements 3.3**

### Property 8: Parameter Validation Completeness

*For any* generation request, if all parameters (chapter_ids, difficulty_levels, question_types, question_count) are valid according to the schema, the system should accept the request; if any parameter is invalid, the system should reject it with a descriptive error message.

**Validates: Requirements 4.1, 4.2, 4.4, 4.5**

### Property 9: Parameter Round-Trip Preservation

*For any* valid set of generation parameters, storing them in a generation job and then retrieving the job should return parameters identical to the original.

**Validates: Requirements 4.3**

### Property 10: Chunk Coverage Completeness

*For any* chapter content and any decomposition into chunks, concatenating all leaf chunk contents in order should produce text that covers the entire original chapter without missing sections.

**Validates: Requirements 5.1, 5.5**

### Property 11: Chunk Size Constraints

*For any* chapter decomposed with max_chunk_size M and min_chunk_size m, all non-leaf chunks should have size > M, and all leaf chunks should have size ≤ m or be indivisible (single paragraph/sentence).

**Validates: Requirements 5.2, 5.3**

### Property 12: Chunk Tree Structure Validity

*For any* chunk tree produced by decomposition, the tree should be valid: each non-root node has exactly one parent, all nodes are reachable from the root, and there are no cycles.

**Validates: Requirements 5.4**

### Property 13: Concept Relevance Score Validity

*For any* chunk analyzed by the Content Analyzer, every extracted concept should have a relevance score in the range [0.0, 1.0].

**Validates: Requirements 6.2**

### Property 14: Concept Aggregation Completeness

*For any* set of concept sets from multiple chunks, the aggregated result should contain at least one concept from each input set (unless duplicates are merged), and no concepts should be lost during aggregation.

**Validates: Requirements 6.3**

### Property 15: Generated Question Parameter Conformance

*For any* question generation request with specified difficulty levels and question types, all generated questions should have difficulty levels and types that match the specified parameters.

**Validates: Requirements 7.1, 7.2**

### Property 16: Generated Question Completeness

*For any* generated question, it should have non-empty question text; if it's a multiple choice question, it should have at least 2 options; if it has an answer key, the answer key should be non-empty.

**Validates: Requirements 7.3**

### Property 17: Question Count Conformance

*For any* question generation request specifying N questions, the result should contain exactly N questions, or fewer only if there are insufficient concepts to generate N distinct questions.

**Validates: Requirements 7.4**

### Property 18: Multiple Choice Option Validity

*For any* generated multiple choice question, it should have exactly 4 options (1 correct + 3 distractors), all options should be non-empty, and all options should be distinct from each other.

**Validates: Requirements 7.5**

### Property 19: Question Aggregation Completeness

*For any* set of question lists from multiple chunks, aggregating them should produce a result that contains questions from all input lists (after deduplication).

**Validates: Requirements 8.1**

### Property 20: Question Deduplication Correctness

*For any* set of questions including exact duplicates, after deduplication, the result should contain no two questions with identical question text.

**Validates: Requirements 8.2**

### Property 21: Question Organization Correctness

*For any* set of questions organized by difficulty level, the questions should be grouped such that all EASY questions appear before MEDIUM questions, and all MEDIUM questions appear before HARD questions.

**Validates: Requirements 8.3**

### Property 22: Question Distribution Conformance

*For any* generation request specifying a distribution (e.g., 5 EASY, 3 MEDIUM, 2 HARD), the final question paper should contain exactly that distribution of questions by difficulty level.

**Validates: Requirements 8.4**

### Property 23: Question Paper Formatting Completeness

*For any* question paper, the formatted output should include: a title, sequential question numbering starting from 1, and section headers if questions are organized by type or difficulty.

**Validates: Requirements 9.1, 9.2**

### Property 24: Answer Key Separation

*For any* question paper that includes answer keys, the formatted output should have answer keys in a separate section from the questions, or formatted according to user specification.

**Validates: Requirements 9.4**

### Property 25: Progress Monotonicity

*For any* generation job, querying progress at time T1 and then at time T2 (where T2 > T1) should return progress values P1 and P2 where P2 ≥ P1, and both values are in the range [0.0, 1.0].

**Validates: Requirements 10.1**

### Property 26: Error Handling Graceful Degradation

*For any* error condition during processing (invalid input, LLM failure, storage failure), the system should return a structured error response with a descriptive message and should not crash or leave the system in an inconsistent state.

**Validates: Requirements 10.2**

### Property 27: Job Completion Accessibility

*For any* generation job that completes successfully, the job status should be COMPLETED, and the generated question paper should be retrievable through the API.

**Validates: Requirements 10.3**

### Property 28: Job Cancellation Effectiveness

*For any* generation job that is currently running, calling the cancel operation should transition the job to a CANCELLED state and stop further processing.

**Validates: Requirements 10.4**

## Error Handling

The system must handle errors gracefully at each layer:

### Input Validation Errors
- **Invalid file format**: Return error with supported formats
- **File too large**: Return error with size limit
- **Missing required parameters**: Return error listing missing fields
- **Invalid parameter values**: Return error with valid value ranges

### Processing Errors
- **PDF parsing failure**: Return error with file-specific issue
- **LLM API failure**: Retry with exponential backoff, return error after max retries
- **Insufficient concepts**: Return partial results with warning
- **Storage failure**: Return error and rollback partial changes

### Error Response Format
```python
class ErrorResponse:
    error_code: str  # Machine-readable error code
    message: str  # Human-readable description
    details: Optional[Dict[str, Any]]  # Additional context
    timestamp: datetime
```

### Error Recovery Strategies
- **Transient errors**: Implement retry logic with exponential backoff
- **Partial failures**: Return partial results when possible with warnings
- **State consistency**: Use transactions for database operations
- **Cleanup**: Remove temporary files and cache entries on failure

## Testing Strategy

The testing strategy employs a dual approach combining unit tests for specific scenarios and property-based tests for universal correctness guarantees.

### Property-Based Testing

Property-based testing will be implemented using **Hypothesis** (for Python) to validate the correctness properties defined above. Each property will be tested with a minimum of 100 randomly generated inputs to ensure comprehensive coverage.

**Configuration:**
- Minimum 100 iterations per property test
- Each test tagged with: `Feature: question-paper-generation, Property N: [property text]`
- Use custom generators for domain objects (Books, Chapters, Questions, etc.)

**Key Property Tests:**

1. **Storage and Retrieval Properties** (Properties 1-6):
   - Generate random book content and metadata
   - Test upload/retrieve/delete cycles
   - Verify ID uniqueness across concurrent uploads

2. **Decomposition Properties** (Properties 10-12):
   - Generate chapters of varying lengths
   - Test with different chunk size parameters
   - Verify tree structure invariants

3. **Question Generation Properties** (Properties 15-22):
   - Generate random concepts with varying relevance scores
   - Test with different parameter combinations
   - Verify output conformance to specifications

4. **Formatting Properties** (Properties 23-24):
   - Generate random question sets
   - Test formatting with different organization strategies
   - Verify structural completeness

**Example Property Test:**
```python
from hypothesis import given, strategies as st
import pytest

@given(
    content=st.text(min_size=100, max_size=10000),
    user_id=st.uuids()
)
def test_text_file_round_trip_preservation(content, user_id):
    """
    Feature: question-paper-generation, Property 1: Text File Round-Trip Preservation
    For any text content, storing it as a book and then retrieving it 
    should return content identical to the original.
    """
    # Upload book
    book_id = book_manager.upload_book(
        user_id=str(user_id),
        file=create_text_file(content),
        metadata={"title": "Test Book"}
    )
    
    # Retrieve book
    retrieved_book = book_manager.get_book(book_id)
    
    # Verify content matches
    assert retrieved_book.content == content
```

### Unit Testing

Unit tests complement property tests by focusing on:

**Specific Examples:**
- Test with known book samples (e.g., a chapter from a real textbook)
- Verify question quality for specific concepts
- Test formatting with example question papers

**Edge Cases:**
- Empty books or chapters
- Single-sentence chapters (minimum decomposition)
- Books with no detectable chapter structure
- Concepts with edge-case relevance scores (0.0, 1.0)
- Generation requests with count = 0 or count > available concepts

**Integration Points:**
- Test LLM API integration with mock responses
- Test PDF parsing with various PDF formats
- Test storage layer with different backends
- Test concurrent job processing

**Error Conditions:**
- Corrupted PDF files
- LLM API timeouts and failures
- Storage failures during upload
- Invalid UTF-8 in text files

**Example Unit Test:**
```python
def test_empty_chapter_handling():
    """Test that empty chapters are handled gracefully"""
    chapter = Chapter(id="ch1", content="", title="Empty Chapter")
    
    # Should return empty chunk tree or error
    result = recursive_processor.decompose(chapter.content, 1000, 100)
    
    assert result is not None
    assert len(result.chunks) == 0 or result.root.content == ""

def test_mcq_distractor_generation():
    """Test that MCQ distractors are plausible and distinct"""
    concept = Concept(
        text="Photosynthesis",
        relevance_score=0.9,
        concept_type=ConceptType.TERM,
        context="Plants convert light energy to chemical energy"
    )
    
    question = question_generator.generate_by_type(
        concept=concept,
        question_type=QuestionType.MULTIPLE_CHOICE,
        difficulty=DifficultyLevel.MEDIUM
    )
    
    assert len(question.options) == 4
    assert len(set(question.options)) == 4  # All distinct
    assert question.answer_key in question.options
```

### Test Coverage Goals

- **Unit test coverage**: Minimum 80% code coverage
- **Property test coverage**: All 28 correctness properties implemented
- **Integration test coverage**: All component interfaces tested
- **End-to-end test coverage**: Complete workflow from upload to question paper generation

### Testing Tools and Frameworks

- **Property-based testing**: Hypothesis (Python)
- **Unit testing**: pytest
- **Mocking**: unittest.mock, pytest-mock
- **Coverage**: pytest-cov
- **Integration testing**: pytest with test fixtures
- **Performance testing**: pytest-benchmark for critical paths

### Continuous Testing

- Run property tests on every commit (with reduced iteration count for speed)
- Run full property test suite (100+ iterations) nightly
- Run integration tests before deployment
- Monitor test execution time and flakiness
