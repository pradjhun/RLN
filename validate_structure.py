"""Validate project structure for Task 1 completion."""

import os
from pathlib import Path


def check_file_exists(path: str) -> bool:
    """Check if a file exists."""
    return Path(path).exists()


def validate_structure():
    """Validate that all required files and directories exist."""
    
    print("Validating project structure for Task 1...\n")
    
    required_items = {
        "Root files": [
            "requirements.txt",
            "README.md",
            "SETUP.md",
            "setup.py",
            "pytest.ini",
            ".gitignore",
        ],
        "Source directories": [
            "src/",
            "src/models/",
            "src/storage/",
            "src/processing/",
            "src/application/",
            "src/presentation/",
            "src/utils/",
        ],
        "Model files": [
            "src/models/__init__.py",
            "src/models/enums.py",
            "src/models/book.py",
            "src/models/chunk.py",
            "src/models/concept.py",
            "src/models/question.py",
            "src/models/job.py",
        ],
        "Test directories": [
            "tests/",
            "tests/unit/",
            "tests/integration/",
            "tests/properties/",
            "tests/fixtures/",
        ],
        "Test files": [
            "tests/conftest.py",
            "tests/unit/test_models.py",
        ],
        "Utility files": [
            "src/utils/__init__.py",
            "src/utils/bedrock_client.py",
        ],
        "Data directory": [
            "data/",
        ],
    }
    
    all_passed = True
    
    for category, items in required_items.items():
        print(f"{category}:")
        for item in items:
            exists = check_file_exists(item)
            status = "✓" if exists else "✗"
            print(f"  {status} {item}")
            if not exists:
                all_passed = False
        print()
    
    if all_passed:
        print("✓ All required files and directories exist!")
        print("\nTask 1 structure validation: PASSED")
        return True
    else:
        print("✗ Some required files or directories are missing!")
        print("\nTask 1 structure validation: FAILED")
        return False


def validate_imports():
    """Validate that all models can be imported."""
    print("\nValidating model imports...\n")
    
    try:
        # Test importing enums
        from src.models import (
            FileType,
            QuestionType,
            DifficultyLevel,
            ConceptType,
            JobStatus,
            OrganizationStrategy,
            OutputFormat,
        )
        print("✓ Enums imported successfully")
        
        # Test importing book models
        from src.models import Book, Chapter, BookMetadata, BookSummary
        print("✓ Book models imported successfully")
        
        # Test importing chunk models
        from src.models import Chunk, ChunkTree
        print("✓ Chunk models imported successfully")
        
        # Test importing concept models
        from src.models import Concept, ConceptSet
        print("✓ Concept models imported successfully")
        
        # Test importing question models
        from src.models import (
            Question,
            QuestionPaper,
            QuestionSection,
            GenerationParams,
            AnswerKey,
            PaperMetadata,
        )
        print("✓ Question models imported successfully")
        
        # Test importing job models
        from src.models import GenerationJob
        print("✓ Job models imported successfully")
        
        print("\n✓ All model imports successful!")
        return True
        
    except ImportError as e:
        print(f"\n✗ Import error: {e}")
        return False


if __name__ == "__main__":
    structure_valid = validate_structure()
    
    # Only try imports if structure is valid
    if structure_valid:
        imports_valid = validate_imports()
        
        if imports_valid:
            print("\n" + "="*50)
            print("TASK 1 VALIDATION: PASSED")
            print("="*50)
            print("\nAll requirements for Task 1 are satisfied:")
            print("  ✓ Project directory structure created")
            print("  ✓ Core data models defined")
            print("  ✓ Enums implemented")
            print("  ✓ Testing framework configured")
            print("  ✓ requirements.txt created")
            print("  ✓ AWS Bedrock client configured")
            print("\nNext steps:")
            print("  1. Install dependencies: pip install -r requirements.txt")
            print("  2. Run tests: pytest tests/unit/test_models.py -v")
            print("  3. Proceed to Task 2: Implement Book Manager component")
        else:
            print("\n" + "="*50)
            print("TASK 1 VALIDATION: FAILED (Import errors)")
            print("="*50)
    else:
        print("\n" + "="*50)
        print("TASK 1 VALIDATION: FAILED (Missing files)")
        print("="*50)
