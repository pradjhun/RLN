# Implementation Plan: Question Paper Generation System

## Overview

This implementation plan breaks down the Question Paper Generation System into discrete, incremental coding tasks. The system will be built using Python with the Hypothesis library for property-based testing. The implementation follows the RLM (Recursive Language Model) approach with recursive decomposition, bottom-up processing, and multi-level question generation.

## Current Status

No implementation has been started yet. All tasks below need to be completed from scratch.

## Tasks

- [x] 1. Set up project structure and core data models
  - Create project directory structure (src/, tests/, data/)
  - Define core data models: Book, Chapter, Chunk, Concept, Question, QuestionPaper
  - Implement enums: FileType, QuestionType, DifficultyLevel, ConceptType, JobStatus
  - Set up testing framework (pytest, hypothesis)
  - Create requirements.txt with dependencies (pydantic, hypothesis, pytest, PyPDF2/pdfplumber, boto3)
  - Configure AWS Bedrock access using local credentials (boto3 will use default credential chain)
  - _Requirements: 1.1, 1.2, 4.4, 4.5, 7.1, 7.2_

- [x] 2. Implement Book Manager component
  - [x] 2.1 Implement book upload functionality for text files
    - Create BookManager class with upload_book method
    - Implement text file reading and content extraction
    - Generate unique book IDs using UUID
    - Store book metadata (title, author, upload_date, file_type)
    - Implement basic file storage (filesystem-based for MVP)
    - _Requirements: 1.2, 1.4, 1.5_
  
  - [x] 2.2 Write property test for text file round-trip
    - **Property 1: Text File Round-Trip Preservation**
    - **Validates: Requirements 1.2, 1.5**
  
  - [x] 2.3 Implement PDF parsing functionality
    - Add PDF file upload support using PyPDF2 or pdfplumber
    - Extract text content from PDF files
    - Handle PDF parsing errors gracefully with descriptive error messages
    - _Requirements: 1.1, 1.3_
  
  - [x] 2.4 Write property test for PDF parsing robustness
    - **Property 2: PDF Parsing Robustness**
    - **Validates: Requirements 1.1, 1.3**
  
  - [x] 2.5 Implement book storage and retrieval
    - Create storage layer (filesystem or database)
    - Implement get_book, list_books, delete_book methods
    - Ensure user isolation in book listings
    - _Requirements: 1.5, 2.1, 2.2, 2.3, 2.4_
  
  - [x] 2.6 Write property tests for book management
    - **Property 3: Book ID Uniqueness**
    - **Property 4: User Book Isolation**
    - **Property 5: Retrieved Book Completeness**
    - **Property 6: Deletion Completeness**
    - **Validates: Requirements 1.4, 2.1, 2.2, 2.3, 2.4**

- [x] 3. Implement chapter detection and extraction
  - [x] 3.1 Create chapter detection algorithm
    - Implement extract_chapters method in BookManager
    - Use heuristics to detect chapter boundaries (headings, page breaks, patterns)
    - Support manual chapter specification by page/section numbers
    - Return list of Chapter objects with content and metadata
    - _Requirements: 3.1, 3.2, 3.4_
  
  - [x] 3.2 Implement chapter content extraction
    - Create method to extract content for selected chapters
    - Preserve chapter structure and ordering
    - _Requirements: 3.3_
  
  - [x] 3.3 Write property test for chapter extraction
    - **Property 7: Chapter Extraction Consistency**
    - **Validates: Requirements 3.3**

- [x] 4. Checkpoint - Ensure book management tests pass
  - Run all book management and chapter extraction tests
  - Verify Properties 1-7 pass with 100+ iterations
  - Ask the user if questions arise

- [x] 5. Implement Recursive Processor for content decomposition
  - [x] 5.1 Create Chunk and ChunkTree data structures
    - Implement Chunk class with id, content, start_position, end_position, depth, parent_id, children
    - Implement ChunkTree class with root, chunks dict, max_depth
    - _Requirements: 5.4_
  
  - [x] 5.2 Implement recursive decomposition algorithm
    - Create RecursiveProcessor class
    - Implement decompose method with max_chunk_size and min_chunk_size parameters
    - Implement _decompose_recursive helper for recursive splitting
    - Implement _find_split_points to identify semantic boundaries
    - Implement _find_nearest_boundary with priority: paragraphs > lines > sentences > words
    - Use search window of 200 characters for boundary detection
    - _Requirements: 5.1, 5.2, 5.3, 5.5_
  
  - [x] 5.3 Write property tests for chunking
    - **Property 10: Chunk Coverage Completeness**
    - **Property 11: Chunk Size Constraints**
    - **Property 12: Chunk Tree Structure Validity**
    - **Validates: Requirements 5.1, 5.2, 5.3, 5.4, 5.5**
  
  - [x] 5.4 Implement helper methods for chunk tree traversal
    - Implement get_leaf_chunks method
    - Implement get_chunk_hierarchy method
    - _Requirements: 5.4_

- [x] 6. Checkpoint - Ensure recursive processing tests pass
  - Run all recursive processor tests
  - Verify Properties 10-12 pass with 100+ iterations
  - Ask the user if questions arise

- [x] 7. Implement Content Analyzer for concept extraction
  - [x] 7.1 Set up AWS Bedrock integration
    - Create BedrockClient wrapper class using boto3 bedrock-runtime
    - Configure Claude 3.5 Sonnet model (anthropic.claude-3-5-sonnet-20241022-v2:0)
    - Use local AWS credentials (boto3 default credential chain from ~/.aws/credentials)
    - Implement error handling for throttling, timeouts, and API errors
    - Add retry logic with exponential backoff (max 3 retries)
    - Implement prompt templates for concept extraction
    - _Requirements: 6.1, 6.2_
  
  - [x] 7.2 Implement concept extraction from chunks
    - Create ContentAnalyzer class
    - Implement analyze_chunk method that calls Bedrock Claude 3.5 Sonnet
    - Use Messages API format with system and user messages
    - Configure max_tokens=4096, temperature=0.5 for concept extraction
    - Parse LLM response into Concept objects with relevance scores
    - Validate relevance scores are in [0.0, 1.0] range
    - Handle token limit errors by truncating large chunks if needed
    - _Requirements: 6.1, 6.2_
  
  - [x] 7.3 Write property test for concept relevance scores
    - **Property 13: Concept Relevance Score Validity**
    - **Validates: Requirements 6.2**
  
  - [x] 7.4 Implement concept aggregation
    - Implement aggregate_concepts method to merge concept sets
    - Implement deduplication logic for similar concepts
    - Implement rank_concepts method to sort by relevance
    - _Requirements: 6.3, 6.4_
  
  - [x] 7.5 Write property test for concept aggregation
    - **Property 14: Concept Aggregation Completeness**
    - **Validates: Requirements 6.3**

- [x] 8. Implement Question Generator
  - [x] 8.1 Create question generation prompts
    - Design prompt templates for each question type (MCQ, short answer, essay)
    - Design prompts for each difficulty level (easy, medium, hard)
    - Include examples in prompts for better Claude 3.5 Sonnet output
    - Use structured output format (JSON) for consistent parsing
    - _Requirements: 7.1, 7.2_
  
  - [x] 8.2 Implement question generation from concepts
    - Create QuestionGenerator class using BedrockClient
    - Implement generate_questions method that calls Claude 3.5 Sonnet
    - Configure temperature=0.7 for creative question generation
    - Implement generate_by_type method for specific question types
    - Parse JSON responses from Claude into Question objects
    - Handle malformed JSON responses with fallback parsing
    - _Requirements: 7.1, 7.2, 7.3, 7.4_
  
  - [x] 8.3 Write property tests for question generation
    - **Property 15: Generated Question Parameter Conformance**
    - **Property 16: Generated Question Completeness**
    - **Property 17: Question Count Conformance**
    - **Validates: Requirements 7.1, 7.2, 7.3, 7.4**
  
  - [x] 8.4 Implement distractor generation for MCQs
    - Implement create_distractors method using Claude 3.5 Sonnet
    - Use related concepts to generate plausible wrong answers
    - Ensure all options are distinct
    - Configure temperature=0.8 for diverse distractor generation
    - _Requirements: 7.5_
  
  - [x] 8.5 Write property test for MCQ options
    - **Property 18: Multiple Choice Option Validity**
    - **Validates: Requirements 7.5**

- [x] 9. Checkpoint - Ensure question generation tests pass
  - Run all content analyzer and question generator tests
  - Verify Properties 13-18 pass with 100+ iterations
  - Ask the user if questions arise

- [x] 10. Implement RLM-based recursive processing workflow
  - [x] 10.1 Implement bottom-up recursive processing
    - Create process_recursive function that processes leaf chunks first
    - Aggregate child results at parent nodes
    - Generate questions at multiple abstraction levels
    - Maintain context across recursion levels
    - Pass parent context downward and aggregate child results upward
    - _Requirements: 5.1, 6.3, 7.1_
  
  - [x] 10.2 Implement parallel processing for independent subtrees (optional for MVP)
    - Add support for concurrent processing of sibling chunks
    - Use ThreadPoolExecutor or ProcessPoolExecutor
    - Handle errors in parallel execution
    - _Requirements: 5.1_

- [x] 11. Implement Question Paper Assembler
  - [x] 11.1 Implement question aggregation and deduplication
    - Create QuestionPaperAssembler class
    - Implement question aggregation from multiple chunks
    - Implement deduplication using text similarity (exact match for MVP)
    - _Requirements: 8.1, 8.2_
  
  - [x] 11.2 Write property tests for aggregation
    - **Property 19: Question Aggregation Completeness**
    - **Property 20: Question Deduplication Correctness**
    - **Validates: Requirements 8.1, 8.2**
  
  - [x] 11.3 Implement question organization and selection
    - Implement organize method with strategies (by difficulty, by type, mixed)
    - Implement selection logic to match requested distribution
    - _Requirements: 8.3, 8.4_
  
  - [x] 11.4 Write property tests for organization
    - **Property 21: Question Organization Correctness**
    - **Property 22: Question Distribution Conformance**
    - **Validates: Requirements 8.3, 8.4**
  
  - [x] 11.5 Implement question paper formatting
    - Implement format_output method for different formats (text, JSON for MVP)
    - Add section headers, question numbering, spacing
    - Separate answer keys from questions
    - _Requirements: 9.1, 9.2, 9.3, 9.4_
  
  - [x] 11.6 Write property tests for formatting
    - **Property 23: Question Paper Formatting Completeness**
    - **Property 24: Answer Key Separation**
    - **Validates: Requirements 9.1, 9.2, 9.4**

- [x] 12. Implement Generation Orchestrator
  - [x] 12.1 Create orchestration workflow
    - Create GenerationOrchestrator class
    - Implement generate_question_paper method that coordinates all components
    - Follow RLM workflow: decompose → process recursively → merge → refine
    - _Requirements: 1.1, 1.2, 3.1, 3.3, 5.1, 6.1, 7.1, 8.1, 9.1_
  
  - [x] 12.2 Implement parameter validation
    - Create GenerationParams data model
    - Validate all input parameters (chapter_ids, difficulty_levels, question_types, count)
    - Return descriptive errors for invalid parameters
    - _Requirements: 4.1, 4.2_
  
  - [x] 12.3 Write property test for parameter validation
    - **Property 8: Parameter Validation Completeness**
    - **Property 9: Parameter Round-Trip Preservation**
    - **Validates: Requirements 4.1, 4.2, 4.3**
  
  - [x] 12.4 Implement job management and progress tracking
    - Create GenerationJob data model
    - Implement get_progress method that returns current progress (0.0 to 1.0)
    - Implement cancel_job method
    - Store job state and results
    - _Requirements: 10.1, 10.3, 10.4_
  
  - [x] 12.5 Write property tests for job management
    - **Property 25: Progress Monotonicity**
    - **Property 27: Job Completion Accessibility**
    - **Property 28: Job Cancellation Effectiveness**
    - **Validates: Requirements 10.1, 10.3, 10.4**

- [x] 13. Implement error handling and recovery
  - [x] 13.1 Add comprehensive error handling
    - Implement error handling for all components
    - Create ErrorResponse data model
    - Add retry logic with exponential backoff for Bedrock API calls
    - Handle specific Bedrock errors (ThrottlingException, ModelTimeoutException, ValidationException)
    - Implement graceful degradation for partial failures
    - Add logging for all Bedrock API calls and errors
    - _Requirements: 1.3, 4.2, 10.2_
  
  - [x] 13.2 Write property test for error handling
    - **Property 26: Error Handling Graceful Degradation**
    - **Validates: Requirements 10.2**

- [x] 14. Create CLI interface
  - [x] 14.1 Implement CLI commands
    - Create CLI using argparse or click
    - Implement commands for: upload book, list books, generate questions
    - Implement request validation and response formatting
    - Add user management (simple user ID for MVP)
    - _Requirements: 1.1, 1.2, 2.1, 4.1, 9.3_
  
  - [x] 14.2 Add CLI documentation
    - Document all commands with --help text
    - Provide usage examples in README
    - Document error codes and responses
    - _Requirements: 4.2, 10.2_

- [x] 15. Integration testing and end-to-end validation
  - [x] 15.1 Write integration tests
    - Test complete workflow from book upload to question paper generation
    - Test with sample educational content (create test fixtures)
    - Verify all components work together correctly
    - _Requirements: All requirements_
  
  - [x] 15.2 Write unit tests for edge cases
    - Test empty books/chapters
    - Test single-sentence chapters
    - Test books with no chapter structure
    - Test generation with count = 0
    - Test corrupted files
    - _Requirements: 1.3, 3.4, 5.3, 10.2_

- [x] 16. Final checkpoint - Complete system validation
  - Run all property tests with 100+ iterations
  - Run all unit and integration tests
  - Verify all 28 correctness properties pass
  - Test with real educational content (use RLM.pdf if suitable)
  - Ask the user if questions arise before marking complete

## Notes

- **Current Status**: No implementation started - all tasks need to be completed from scratch
- All tasks are required for comprehensive implementation
- Each task references specific requirements for traceability
- Property tests validate universal correctness properties with 100+ iterations
- Unit tests validate specific examples and edge cases
- The implementation follows the RLM approach with recursive decomposition and bottom-up processing
- **LLM Provider**: AWS Bedrock with Claude 3.5 Sonnet (anthropic.claude-3-5-sonnet-20241022-v2:0)
- **AWS Credentials**: Uses boto3 default credential chain from local ~/.aws/credentials
- **Model Limits**: 200K input tokens, 8K output tokens for Claude 3.5 Sonnet
- Parallel processing in task 10.2 is optional for MVP but recommended for performance
- PDF generation in task 11.5 can be deferred to post-MVP (text and JSON formats sufficient for MVP)
- Task 14 implements CLI interface (REST API can be added post-MVP if needed)

## Testing Framework

- **Property-Based Testing**: Hypothesis library with minimum 100 iterations per property
- **Unit Testing**: pytest framework
- **Test Coverage Goal**: Minimum 80% code coverage
- **All 28 Properties**: Must be implemented and passing before system is considered complete

## AWS Bedrock Configuration

The system uses AWS Bedrock with local credentials. Ensure your AWS credentials are configured:

```bash
# Credentials should be available at ~/.aws/credentials
[default]
aws_access_key_id = YOUR_ACCESS_KEY
aws_secret_access_key = YOUR_SECRET_KEY
region = us-east-1  # or your preferred region with Bedrock access
```

Required AWS permissions:
- `bedrock:InvokeModel` for Claude 3.5 Sonnet
- Access to model ID: `anthropic.claude-3-5-sonnet-20241022-v2:0`

## Implementation Order

The tasks are ordered to build incrementally:
1. **Tasks 1-4**: Foundation (data models, book management, chapter extraction)
2. **Tasks 5-6**: Core RLM processing (recursive decomposition)
3. **Tasks 7-9**: AI integration (concept extraction, question generation)
4. **Tasks 10-12**: Workflow orchestration (RLM processing, assembly, job management)
5. **Tasks 13-14**: Production readiness (error handling, CLI)
6. **Tasks 15-16**: Validation (integration tests, final verification)
