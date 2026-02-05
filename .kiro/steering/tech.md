# Technology Stack

## Language & Runtime

- **Python**: Primary implementation language
- Python 3.8+ required for type hints and modern features

## Core Libraries & Frameworks

### PDF Processing
- **PyPDF2** or **pdfplumber**: PDF text extraction and parsing

### LLM Integration
- **AWS Bedrock**: Primary LLM service
- **boto3**: AWS SDK for Python
- Model: `anthropic.claude-3-5-sonnet-20241022-v2:0`
- Capabilities: 200K input tokens, 8K output tokens

### Testing
- **pytest**: Unit testing framework
- **Hypothesis**: Property-based testing library
- **pytest-cov**: Code coverage reporting
- **pytest-mock**: Mocking utilities
- **pytest-benchmark**: Performance testing

### Data Processing
- **regex (re)**: Text parsing and semantic boundary detection

## Architecture Pattern

Layered architecture with clear separation:
- Presentation Layer (API endpoints, validation)
- Application Layer (orchestration, workflow)
- Processing Layer (recursive processor, content analyzer, question generator)
- Storage Layer (book storage, metadata, caching)

## AWS Configuration

- Uses local AWS credentials (boto3 default credential chain)
- Requires AWS Bedrock access with Claude 3.5 Sonnet model permissions
- Implements retry logic with exponential backoff for API rate limits

## Common Commands

### Testing
```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=. --cov-report=html

# Run property-based tests only
pytest -m property

# Run with verbose output
pytest -v

# Run specific test file
pytest tests/test_book_manager.py
```

### Property-Based Testing
```bash
# Run property tests with default iterations (100)
pytest -m property

# Run with more iterations for thorough testing
pytest -m property --hypothesis-iterations=1000

# Run specific property test
pytest tests/test_properties.py::test_text_file_round_trip_preservation
```

### Development
```bash
# Install dependencies
pip install -r requirements.txt

# Run linting
pylint src/

# Format code
black src/
```

## Testing Configuration

- **Minimum property test iterations**: 100 per test
- **Unit test coverage goal**: 80%
- **Property test coverage**: All 28 correctness properties
- Property tests tagged with: `Feature: question-paper-generation, Property N: [description]`
