"""Demo script to test the Question Paper Generation System locally.

This script demonstrates the system working with mock LLM responses,
allowing you to test the full workflow without AWS Bedrock access.
"""

import sys
from pathlib import Path
from unittest.mock import Mock, patch

# Add src to path
sys.path.insert(0, str(Path(__file__).parent))

from src.storage.book_manager import BookManager
from src.processing.recursive_processor import RecursiveProcessor
from src.processing.question_paper_assembler import QuestionPaperAssembler
from src.models.question import Question, GenerationParams
from src.models.concept import Concept
from src.models.enums import (
    DifficultyLevel, QuestionType, OrganizationStrategy,
    OutputFormat, ConceptType
)


def create_mock_concepts(chunk_content: str) -> list:
    """Create mock concepts from chunk content."""
    # Extract key terms from content
    words = chunk_content.split()
    concepts = []
    
    # Create concepts from significant words
    seen = set()
    for word in words:
        clean_word = word.strip('.,!?:;()[]').lower()
        if len(clean_word) > 5 and clean_word not in seen and clean_word.isalpha():
            seen.add(clean_word)
            concepts.append(Concept(
                text=clean_word.title(),
                relevance_score=0.8,
                concept_type=ConceptType.TERM,
                context=chunk_content[:100],
                source_chunk_id="mock-chunk"
            ))
            if len(concepts) >= 5:
                break
    
    return concepts


def create_mock_questions(concepts: list, question_types: list, difficulty: DifficultyLevel, count: int) -> list:
    """Create mock questions from concepts."""
    questions = []
    
    for i, concept in enumerate(concepts[:count]):
        q_type = question_types[i % len(question_types)]
        
        if q_type == QuestionType.MULTIPLE_CHOICE:
            questions.append(Question(
                id=f"q{i+1}",
                text=f"What is {concept.text}?",
                question_type=QuestionType.MULTIPLE_CHOICE,
                difficulty=difficulty,
                source_concept=concept,
                options=[
                    f"A key concept in the field",
                    f"An unrelated term",
                    f"A type of algorithm",
                    f"A programming language"
                ],
                answer_key="A key concept in the field",
                points=1
            ))
        elif q_type == QuestionType.SHORT_ANSWER:
            questions.append(Question(
                id=f"q{i+1}",
                text=f"Briefly explain the concept of {concept.text}.",
                question_type=QuestionType.SHORT_ANSWER,
                difficulty=difficulty,
                source_concept=concept,
                answer_key=f"{concept.text} is an important concept related to {concept.context[:50]}...",
                points=2
            ))
        else:  # ESSAY
            questions.append(Question(
                id=f"q{i+1}",
                text=f"Discuss the importance of {concept.text} in detail.",
                question_type=QuestionType.ESSAY,
                difficulty=difficulty,
                source_concept=concept,
                answer_key=f"A comprehensive discussion of {concept.text} should cover...",
                points=5
            ))
    
    return questions


def main():
    print("=" * 60)
    print("Question Paper Generation System - Local Demo")
    print("=" * 60)
    print()
    
    # Step 1: Create test content
    print("Step 1: Creating test content...")
    test_content = """
Chapter 1: Introduction to Machine Learning

Machine learning is a subset of artificial intelligence that enables computers 
to learn from data without being explicitly programmed. It has revolutionized 
many fields including healthcare, finance, and transportation.

Key concepts in machine learning include:
1. Supervised Learning - Learning from labeled data
2. Unsupervised Learning - Finding patterns in unlabeled data
3. Reinforcement Learning - Learning through trial and error

Chapter 2: Neural Networks

Neural networks are computational models inspired by biological neural networks 
in the human brain. They consist of interconnected nodes organized in layers.

The basic structure includes:
- Input Layer: Receives the initial data
- Hidden Layers: Process the data through weighted connections
- Output Layer: Produces the final prediction
"""
    
    # Step 2: Upload book
    print("Step 2: Uploading book...")
    book_manager = BookManager(storage_path="data/books")
    
    # Create temp file
    temp_file = Path("temp_demo_book.txt")
    temp_file.write_text(test_content)
    
    book = book_manager.upload_book(
        user_id="demo-user",
        file_path=str(temp_file),
        title="Machine Learning Fundamentals"
    )
    
    print(f"   Book ID: {book.id}")
    print(f"   Title: {book.title}")
    print(f"   Chapters: {len(book.chapters)}")
    for ch in book.chapters:
        print(f"     - {ch.title}")
    print()
    
    # Step 3: Process content
    print("Step 3: Processing content with RecursiveProcessor...")
    processor = RecursiveProcessor()
    
    all_concepts = []
    all_questions = []
    
    for chapter in book.chapters:
        # Get chapter content
        chapters_with_content = book_manager.get_chapters(book.id, [chapter.id])
        chapter_content = chapters_with_content[0].content if chapters_with_content else ""
        
        if not chapter_content:
            continue
            
        # Decompose into chunks
        tree = processor.decompose(
            content=chapter_content,
            max_chunk_size=500,
            min_chunk_size=100
        )
        
        print(f"   Chapter '{chapter.title}': {tree.size()} chunks")
        
        # Get leaf chunks
        leaves = processor.get_leaf_chunks(tree)
        
        # Extract concepts (mock)
        for leaf in leaves:
            concepts = create_mock_concepts(leaf.content)
            all_concepts.extend(concepts)
        
        # Generate questions (mock)
        questions = create_mock_questions(
            all_concepts[-5:],  # Use last 5 concepts
            [QuestionType.MULTIPLE_CHOICE, QuestionType.SHORT_ANSWER],
            DifficultyLevel.EASY,
            count=3
        )
        all_questions.extend(questions)
    
    print(f"   Total concepts extracted: {len(all_concepts)}")
    print(f"   Total questions generated: {len(all_questions)}")
    print()
    
    # Step 4: Assemble question paper
    print("Step 4: Assembling question paper...")
    assembler = QuestionPaperAssembler()
    
    # Deduplicate
    unique_questions = assembler.deduplicate_questions(all_questions)
    print(f"   Unique questions: {len(unique_questions)}")
    
    # Assemble paper
    paper = assembler.assemble(
        questions=unique_questions,
        title="Machine Learning Quiz",
        organization_strategy=OrganizationStrategy.BY_DIFFICULTY,
        include_answer_key=True
    )
    
    print(f"   Paper title: {paper.title}")
    print(f"   Total questions: {paper.metadata.total_questions}")
    print(f"   Total points: {paper.metadata.total_points}")
    print()
    
    # Step 5: Format and display
    print("Step 5: Formatting output...")
    print()
    
    # Text format
    text_output = assembler.format_output(paper, OutputFormat.TEXT)
    print(text_output)
    
    # Cleanup
    temp_file.unlink()
    book_manager.delete_book(book.id)
    
    print()
    print("=" * 60)
    print("Demo complete! The system is working correctly.")
    print("=" * 60)
    print()
    print("To use with real LLM-generated questions, you need:")
    print("1. AWS Bedrock access with Claude 3.5 Sonnet model enabled")
    print("2. Fill out the Anthropic use case form in AWS Console")
    print("3. Run: python -m src.cli generate <book_id> --count 10")


if __name__ == "__main__":
    main()
