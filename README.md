# Question Paper Generation System

An automated question paper generation system that uses recursive language model (RLM) techniques to create contextually relevant questions from educational content.

## Features

- **Book Upload**: Support for PDF and text format books
- **Chapter Detection**: Automatic identification of chapter boundaries
- **Recursive Processing**: Hierarchical content decomposition using RLM techniques
- **Concept Extraction**: AI-powered extraction of key concepts using AWS Bedrock Claude 3.5 Sonnet
- **Question Generation**: Multiple question types (MCQ, short answer, essay) at varying difficulty levels
- **Question Paper Assembly**: Formatted output with answer keys

## Technology Stack

- **Language**: Python 3.8+
- **LLM Service**: AWS Bedrock (Claude 3.5 Sonnet)
- **PDF Processing**: PyPDF2, pdfplumber
- **Testing**: pytest, Hypothesis (property-based testing)
- **Data Models**: Pydantic

## Installation

1. Clone the repository
2. Install dependencies:
```bash
pip install -r requirements.txt
```

3. Configure AWS credentials:
```bash
# Ensure your AWS credentials are configured at ~/.aws/credentials
[default]
aws_access_key_id = YOUR_ACCESS_KEY
aws_secret_access_key = YOUR_SECRET_KEY
region = us-east-1  # or your preferred region with Bedrock access
```

Required AWS permissions:
- `bedrock:InvokeModel` for Claude 3.5 Sonnet
- Access to model ID: `anthropic.claude-3-5-sonnet-20241022-v2:0`

## Project Structure

```
.
├── src/
│   ├── models/              # Data models (Book, Chunk, Concept, Question)
│   ├── storage/             # Book management and persistence
│   ├── processing/          # Core processing (decomposition, analysis, generation)
│   ├── application/         # Workflow orchestration
│   └── presentation/        # API and CLI interfaces
├── tests/
│   ├── unit/               # Unit tests
│   ├── integration/        # Integration tests
│   ├── properties/         # Property-based tests
│   └── fixtures/           # Test data
├── data/                   # Uploaded books and generated content
└── requirements.txt        # Python dependencies
```

## Testing

Run all tests:
```bash
pytest
```

Run with coverage:
```bash
pytest --cov=src --cov-report=html
```

Run property-based tests only:
```bash
pytest -m property
```

Run with more iterations for thorough testing:
```bash
pytest -m property --hypothesis-iterations=1000
```

## Command Line Interface

The system provides a CLI for all major operations.

### Basic Usage

```bash
python -m src.cli <command> [options]
```

### Commands

#### Upload a Book

Upload a PDF or text file as source material:

```bash
# Upload a PDF
python -m src.cli upload mybook.pdf --title "Biology Textbook" --user user123

# Upload a text file
python -m src.cli upload chapter.txt --title "Chapter 1" --author "John Doe"
```

Options:
- `--title`: Title of the book (defaults to filename)
- `--author`: Author of the book
- `--user`: User ID (default: 'default')

#### List Books

View all uploaded books:

```bash
# List books for default user
python -m src.cli list

# List books for specific user
python -m src.cli list --user user123

# Output as JSON
python -m src.cli list --json
```

#### View Chapters

List chapters in a book:

```bash
python -m src.cli chapters <book-id>

# Output as JSON
python -m src.cli chapters <book-id> --json
```

#### Generate Question Paper

Generate questions from a book:

```bash
# Basic generation (10 questions, all difficulties)
python -m src.cli generate <book-id>

# Specify chapters and count
python -m src.cli generate <book-id> --chapters ch1 ch2 --count 20

# Specify difficulty levels
python -m src.cli generate <book-id> --difficulty easy medium

# Specify question types
python -m src.cli generate <book-id> --types multiple_choice short_answer

# Choose organization strategy
python -m src.cli generate <book-id> --organize by_type

# Output to file
python -m src.cli generate <book-id> --output questions.txt

# JSON output
python -m src.cli generate <book-id> --format json --output questions.json
```

Options:
- `--chapters`: Chapter IDs to include (default: all)
- `--count`: Number of questions (default: 10)
- `--difficulty`: Difficulty levels: easy, medium, hard (default: all)
- `--types`: Question types: multiple_choice, short_answer, essay
- `--organize`: Organization: by_difficulty, by_type, mixed
- `--format`: Output format: text, json
- `--output`: Output file path (default: stdout)
- `--title`: Custom title for the question paper
- `--user`: User ID

#### Delete a Book

Remove a book from storage:

```bash
python -m src.cli delete <book-id>
```

### Error Codes

| Code | Description |
|------|-------------|
| 0 | Success |
| 1 | Error (see error message) |

### Examples

Complete workflow example:

```bash
# 1. Upload a book
python -m src.cli upload biology.pdf --title "Biology 101"
# Output: Book ID: abc123

# 2. View chapters
python -m src.cli chapters abc123

# 3. Generate questions
python -m src.cli generate abc123 \
  --chapters ch1 ch2 \
  --count 15 \
  --difficulty easy medium \
  --types multiple_choice short_answer \
  --organize by_difficulty \
  --output exam.txt

# 4. Clean up
python -m src.cli delete abc123
```

## Development Status

This project is currently under development. See `.kiro/specs/question-paper-generation/tasks.md` for the implementation plan and current status.

## Architecture

The system uses a layered architecture:

1. **Presentation Layer**: API endpoints and CLI
2. **Application Layer**: Workflow orchestration and job management
3. **Processing Layer**: Recursive decomposition, concept extraction, question generation
4. **Storage Layer**: Book storage and retrieval

### RLM (Recursive Language Model) Approach

The system implements RLM techniques for processing long documents:

1. **Recursive Decomposition**: Breaks chapters into semantic chunks
2. **Bottom-Up Processing**: Processes leaf chunks first, then aggregates upward
3. **Multi-Level Generation**: Creates questions at different abstraction levels
4. **Context Preservation**: Maintains semantic relationships across chunk boundaries

## License

[To be determined]
