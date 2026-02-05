# Project Structure

## Directory Organization

```
.
├── .kiro/
│   ├── specs/
│   │   └── question-paper-generation/
│   │       ├── requirements.md
│   │       ├── design.md
│   │       └── tasks.md
│   └── steering/
│       ├── product.md
│       ├── tech.md
│       └── structure.md
├── src/
│   ├── presentation/          # API layer
│   ├── application/            # Orchestration
│   ├── processing/             # Core processing components
│   │   ├── recursive_processor.py
│   │   ├── content_analyzer.py
│   │   ├── question_generator.py
│   │   └── question_paper_assembler.py
│   ├── storage/                # Data persistence
│   │   └── book_manager.py
│   └── models/                 # Data models
│       ├── book.py
│       ├── chunk.py
│       ├── concept.py
│       └── question.py
├── tests/
│   ├── unit/                   # Unit tests
│   ├── integration/            # Integration tests
│   ├── properties/             # Property-based tests
│   └── fixtures/               # Test data and fixtures
└── requirements.txt

```

## Component Organization

### Processing Layer Components

**RecursiveProcessor** (`processing/recursive_processor.py`)
- Decomposes chapters into hierarchical chunks
- Maintains chunk tree structure
- Implements semantic boundary detection

**ContentAnalyzer** (`processing/content_analyzer.py`)
- Extracts concepts from text chunks
- Assigns relevance scores
- Aggregates concepts across chunks
- Integrates with AWS Bedrock for LLM-based analysis

**QuestionGenerator** (`processing/question_generator.py`)
- Generates questions from concepts
- Supports multiple question types and difficulty levels
- Creates distractors for multiple choice questions
- Uses AWS Bedrock Claude 3.5 Sonnet

**QuestionPaperAssembler** (`processing/question_paper_assembler.py`)
- Aggregates questions from multiple sources
- Deduplicates similar questions
- Organizes questions by type/difficulty
- Formats output (PDF, text, JSON)

### Storage Layer

**BookManager** (`storage/book_manager.py`)
- Handles book upload and parsing
- Manages book storage and retrieval
- Extracts chapter structure
- Implements deletion and cleanup

### Application Layer

**GenerationOrchestrator** (`application/generation_orchestrator.py`)
- Coordinates the complete workflow
- Manages generation jobs and progress tracking
- Handles error recovery and cancellation

## Key Data Models

**Book & Chapter** (`models/book.py`)
- Book metadata and content
- Chapter boundaries and structure

**Chunk & ChunkTree** (`models/chunk.py`)
- Hierarchical content decomposition
- Parent-child relationships

**Concept & ConceptSet** (`models/concept.py`)
- Extracted concepts with relevance scores
- Concept types and context

**Question & QuestionPaper** (`models/question.py`)
- Question types and difficulty levels
- Question paper structure and formatting

## Naming Conventions

- **Files**: snake_case (e.g., `recursive_processor.py`)
- **Classes**: PascalCase (e.g., `RecursiveProcessor`)
- **Functions/Methods**: snake_case (e.g., `decompose_chunk`)
- **Constants**: UPPER_SNAKE_CASE (e.g., `MAX_CHUNK_SIZE`)
- **Test files**: `test_*.py` prefix (e.g., `test_book_manager.py`)
- **Property tests**: Tagged with feature and property number

## Configuration Files

- `requirements.txt`: Python dependencies
- `.kiro/specs/`: Feature specifications and design documents
- `.kiro/steering/`: Project conventions and guidelines
