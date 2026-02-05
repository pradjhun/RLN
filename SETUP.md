# Setup Guide

## Prerequisites

- Python 3.8 or higher
- pip (Python package installer)
- AWS account with Bedrock access
- AWS CLI configured with credentials

## Installation Steps

### 1. Install Python

Ensure Python 3.8+ is installed:

```bash
python --version
# or
python3 --version
```

If Python is not installed, download and install from [python.org](https://www.python.org/downloads/).

### 2. Create Virtual Environment (Recommended)

```bash
# Create virtual environment
python -m venv venv

# Activate virtual environment
# On Windows:
venv\Scripts\activate
# On macOS/Linux:
source venv/bin/activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure AWS Credentials

Ensure your AWS credentials are configured at `~/.aws/credentials`:

```ini
[default]
aws_access_key_id = YOUR_ACCESS_KEY
aws_secret_access_key = YOUR_SECRET_KEY
region = us-east-1  # or your preferred region with Bedrock access
```

Required AWS permissions:
- `bedrock:InvokeModel` for Claude 3.5 Sonnet
- Access to model ID: `anthropic.claude-3-5-sonnet-20241022-v2:0`

### 5. Verify Installation

Run the unit tests to verify everything is set up correctly:

```bash
# Run all tests
pytest

# Run with verbose output
pytest -v

# Run specific test file
pytest tests/unit/test_models.py -v
```

## Development Setup

### Install Development Dependencies

```bash
pip install -r requirements.txt
```

### Run Tests

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=src --cov-report=html

# Run property-based tests only
pytest -m property

# Run with more iterations for thorough testing
pytest -m property --hypothesis-iterations=1000
```

### Code Quality

```bash
# Run linting (optional, requires pylint)
pip install pylint
pylint src/

# Format code (optional, requires black)
pip install black
black src/
```

## Project Structure Verification

After setup, your project structure should look like:

```
.
├── src/
│   ├── models/              # ✓ Data models
│   ├── storage/             # ✓ Storage layer (to be implemented)
│   ├── processing/          # ✓ Processing layer (to be implemented)
│   ├── application/         # ✓ Application layer (to be implemented)
│   └── presentation/        # ✓ Presentation layer (to be implemented)
├── tests/
│   ├── unit/               # ✓ Unit tests
│   ├── integration/        # ✓ Integration tests (to be implemented)
│   ├── properties/         # ✓ Property-based tests (to be implemented)
│   └── fixtures/           # ✓ Test fixtures
├── data/                   # ✓ Data directory
├── requirements.txt        # ✓ Dependencies
├── pytest.ini             # ✓ Pytest configuration
├── setup.py               # ✓ Setup script
└── README.md              # ✓ Documentation
```

## Troubleshooting

### Python Not Found

If you get "Python not found" error:
- Ensure Python is installed and added to PATH
- Try using `python3` instead of `python`
- On Windows, check "Add Python to PATH" during installation

### AWS Credentials Not Found

If you get AWS credentials error:
- Ensure `~/.aws/credentials` file exists
- Verify the credentials have correct permissions
- Test with: `aws sts get-caller-identity`

### Module Import Errors

If you get import errors:
- Ensure you're in the project root directory
- Activate the virtual environment
- Reinstall dependencies: `pip install -r requirements.txt`

### Hypothesis Tests Failing

If property-based tests are flaky:
- Increase the number of examples: `pytest -m property --hypothesis-iterations=1000`
- Check the `.hypothesis` directory for cached failures
- Review the failing examples in test output

## Next Steps

After successful setup:

1. Review the specification documents in `.kiro/specs/question-paper-generation/`
2. Check the implementation plan in `tasks.md`
3. Start implementing components according to the task list
4. Run tests frequently to ensure correctness

## Support

For issues or questions:
- Check the specification documents in `.kiro/specs/`
- Review the steering files in `.kiro/steering/`
- Consult the design document for architecture details
