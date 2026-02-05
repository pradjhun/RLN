"""Command Line Interface for the Question Paper Generation System.

This module provides CLI commands for:
- Uploading books (PDF or text)
- Listing uploaded books
- Generating question papers

Requirements: 1.1, 1.2, 2.1, 4.1, 9.3
"""

import argparse
import json
import sys
import os
from pathlib import Path
from typing import List, Optional

from src.storage.book_manager import BookManager
from src.application.generation_orchestrator import GenerationOrchestrator, ValidationError
from src.models.question import GenerationParams
from src.models.enums import (
    DifficultyLevel, QuestionType, OrganizationStrategy, OutputFormat, FileType
)
from src.utils.error_handling import (
    ErrorResponse, classify_exception, ApplicationError
)


def create_parser() -> argparse.ArgumentParser:
    """Create the argument parser for the CLI."""
    parser = argparse.ArgumentParser(
        prog="qpgen",
        description="Question Paper Generation System - Generate question papers from educational content",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  Upload a book:
    qpgen upload mybook.pdf --title "Biology Textbook" --user user123
    
  List books:
    qpgen list --user user123
    
  Generate questions:
    qpgen generate book-id-123 --chapters ch1 ch2 --count 20 --difficulty easy medium
    
  Delete a book:
    qpgen delete book-id-123
"""
    )
    
    subparsers = parser.add_subparsers(dest="command", help="Available commands")
    
    # Upload command
    upload_parser = subparsers.add_parser(
        "upload",
        help="Upload a book (PDF or text file)"
    )
    upload_parser.add_argument(
        "file",
        type=str,
        help="Path to the book file (PDF or TXT)"
    )
    upload_parser.add_argument(
        "--title",
        type=str,
        help="Title of the book (defaults to filename)"
    )
    upload_parser.add_argument(
        "--author",
        type=str,
        default="",
        help="Author of the book"
    )
    upload_parser.add_argument(
        "--user",
        type=str,
        default="default",
        help="User ID (default: 'default')"
    )
    
    # List command
    list_parser = subparsers.add_parser(
        "list",
        help="List uploaded books"
    )
    list_parser.add_argument(
        "--user",
        type=str,
        default="default",
        help="User ID to filter by (default: 'default')"
    )
    list_parser.add_argument(
        "--json",
        action="store_true",
        help="Output in JSON format"
    )
    
    # Delete command
    delete_parser = subparsers.add_parser(
        "delete",
        help="Delete a book"
    )
    delete_parser.add_argument(
        "book_id",
        type=str,
        help="ID of the book to delete"
    )
    
    # Chapters command
    chapters_parser = subparsers.add_parser(
        "chapters",
        help="List chapters in a book"
    )
    chapters_parser.add_argument(
        "book_id",
        type=str,
        help="ID of the book"
    )
    chapters_parser.add_argument(
        "--json",
        action="store_true",
        help="Output in JSON format"
    )
    
    # Generate command
    generate_parser = subparsers.add_parser(
        "generate",
        help="Generate a question paper"
    )
    generate_parser.add_argument(
        "book_id",
        type=str,
        help="ID of the book to generate questions from"
    )
    generate_parser.add_argument(
        "--chapters",
        type=str,
        nargs="+",
        help="Chapter IDs to include (default: all chapters)"
    )
    generate_parser.add_argument(
        "--count",
        type=int,
        default=10,
        help="Number of questions to generate (default: 10)"
    )
    generate_parser.add_argument(
        "--difficulty",
        type=str,
        nargs="+",
        choices=["easy", "medium", "hard"],
        default=["easy", "medium", "hard"],
        help="Difficulty levels to include (default: all)"
    )
    generate_parser.add_argument(
        "--types",
        type=str,
        nargs="+",
        choices=["multiple_choice", "short_answer", "essay"],
        default=["multiple_choice", "short_answer"],
        help="Question types to include (default: multiple_choice, short_answer)"
    )
    generate_parser.add_argument(
        "--organize",
        type=str,
        choices=["by_difficulty", "by_type", "mixed"],
        default="by_difficulty",
        help="Organization strategy (default: by_difficulty)"
    )
    generate_parser.add_argument(
        "--format",
        type=str,
        choices=["text", "json"],
        default="text",
        help="Output format (default: text)"
    )
    generate_parser.add_argument(
        "--output",
        type=str,
        help="Output file path (default: stdout)"
    )
    generate_parser.add_argument(
        "--title",
        type=str,
        help="Title for the question paper"
    )
    generate_parser.add_argument(
        "--user",
        type=str,
        default="default",
        help="User ID (default: 'default')"
    )
    
    return parser


def cmd_upload(args, book_manager: BookManager) -> int:
    """Handle the upload command."""
    file_path = Path(args.file)
    
    if not file_path.exists():
        print(f"Error: File not found: {args.file}", file=sys.stderr)
        return 1
    
    # Determine file type
    suffix = file_path.suffix.lower()
    if suffix == ".pdf":
        file_type = FileType.PDF
    elif suffix in [".txt", ".text"]:
        file_type = FileType.TEXT
    else:
        print(f"Error: Unsupported file type: {suffix}", file=sys.stderr)
        print("Supported types: .pdf, .txt", file=sys.stderr)
        return 1
    
    # Read file content
    try:
        if file_type == FileType.TEXT:
            with open(file_path, "r", encoding="utf-8") as f:
                content = f.read()
        else:
            # For PDF, we'll let the book manager handle it
            content = str(file_path)  # Pass path for PDF
    except Exception as e:
        print(f"Error reading file: {e}", file=sys.stderr)
        return 1
    
    # Determine title
    title = args.title or file_path.stem
    
    try:
        # Upload the book
        book = book_manager.upload_book(
            user_id=args.user,
            file_path=str(file_path),
            title=title,
            author=args.author
        )
        
        print(f"Book uploaded successfully!")
        print(f"  Book ID: {book.id}")
        print(f"  Title: {title}")
        print(f"  User: {args.user}")
        
        # Show chapters
        if book and book.chapters:
            print(f"  Chapters: {len(book.chapters)}")
            for ch in book.chapters[:5]:  # Show first 5
                print(f"    - {ch.id}: {ch.title}")
            if len(book.chapters) > 5:
                print(f"    ... and {len(book.chapters) - 5} more")
        
        return 0
        
    except Exception as e:
        error_response = classify_exception(e)
        print(f"Error: {error_response.message}", file=sys.stderr)
        return 1


def cmd_list(args, book_manager: BookManager) -> int:
    """Handle the list command."""
    try:
        books = book_manager.list_books(args.user)
        
        if not books:
            print(f"No books found for user '{args.user}'")
            return 0
        
        if args.json:
            output = []
            for book in books:
                output.append({
                    "id": book.id,
                    "title": book.title,
                    "author": book.author,
                    "file_type": book.file_type.value if book.file_type else "unknown",
                    "chapter_count": book.chapter_count if hasattr(book, 'chapter_count') else 0,
                    "upload_date": book.upload_date.isoformat() if book.upload_date else None
                })
            print(json.dumps(output, indent=2))
        else:
            print(f"Books for user '{args.user}':")
            print("-" * 60)
            for book in books:
                chapter_count = book.chapter_count if hasattr(book, 'chapter_count') else 0
                print(f"  ID: {book.id}")
                print(f"  Title: {book.title}")
                if book.author:
                    print(f"  Author: {book.author}")
                print(f"  Chapters: {chapter_count}")
                print("-" * 60)
        
        return 0
        
    except Exception as e:
        error_response = classify_exception(e)
        print(f"Error: {error_response.message}", file=sys.stderr)
        return 1


def cmd_delete(args, book_manager: BookManager) -> int:
    """Handle the delete command."""
    try:
        success = book_manager.delete_book(args.book_id)
        
        if success:
            print(f"Book '{args.book_id}' deleted successfully")
            return 0
        else:
            print(f"Error: Book not found: {args.book_id}", file=sys.stderr)
            return 1
            
    except Exception as e:
        error_response = classify_exception(e)
        print(f"Error: {error_response.message}", file=sys.stderr)
        return 1


def cmd_chapters(args, book_manager: BookManager) -> int:
    """Handle the chapters command."""
    try:
        book = book_manager.get_book(args.book_id)
        
        if not book:
            print(f"Error: Book not found: {args.book_id}", file=sys.stderr)
            return 1
        
        chapters = book.chapters or []
        
        if args.json:
            output = []
            for ch in chapters:
                output.append({
                    "id": ch.id,
                    "title": ch.title,
                    "chapter_number": ch.chapter_number,
                    "content_length": len(ch.content) if ch.content else 0
                })
            print(json.dumps(output, indent=2))
        else:
            print(f"Chapters in '{book.title}':")
            print("-" * 60)
            if not chapters:
                print("  No chapters found")
            else:
                for ch in chapters:
                    content_len = len(ch.content) if ch.content else 0
                    print(f"  {ch.chapter_number}. {ch.title}")
                    print(f"     ID: {ch.id}")
                    print(f"     Content: {content_len} characters")
            print("-" * 60)
        
        return 0
        
    except Exception as e:
        error_response = classify_exception(e)
        print(f"Error: {error_response.message}", file=sys.stderr)
        return 1


def cmd_generate(args, orchestrator: GenerationOrchestrator) -> int:
    """Handle the generate command."""
    try:
        # Parse difficulty levels
        difficulty_map = {
            "easy": DifficultyLevel.EASY,
            "medium": DifficultyLevel.MEDIUM,
            "hard": DifficultyLevel.HARD
        }
        difficulty_levels = [difficulty_map[d] for d in args.difficulty]
        
        # Parse question types
        type_map = {
            "multiple_choice": QuestionType.MULTIPLE_CHOICE,
            "short_answer": QuestionType.SHORT_ANSWER,
            "essay": QuestionType.ESSAY
        }
        question_types = [type_map[t] for t in args.types]
        
        # Parse organization strategy
        strategy_map = {
            "by_difficulty": OrganizationStrategy.BY_DIFFICULTY,
            "by_type": OrganizationStrategy.BY_TYPE,
            "mixed": OrganizationStrategy.MIXED
        }
        organization_strategy = strategy_map[args.organize]
        
        # Parse output format
        format_map = {
            "text": OutputFormat.TEXT,
            "json": OutputFormat.JSON
        }
        output_format = format_map[args.format]
        
        # Create generation params
        params = GenerationParams(
            difficulty_levels=difficulty_levels,
            question_types=question_types,
            total_count=args.count,
            organization_strategy=organization_strategy,
            output_format=output_format
        )
        
        # Validate parameters
        orchestrator.validate_and_raise(
            book_id=args.book_id,
            chapter_ids=args.chapters or [],
            params=params,
            user_id=args.user
        )
        
        # Show progress
        def progress_callback(progress: float):
            percent = int(progress * 100)
            bar = "=" * (percent // 5) + " " * (20 - percent // 5)
            print(f"\rGenerating: [{bar}] {percent}%", end="", flush=True)
        
        print(f"Generating question paper from book '{args.book_id}'...")
        
        # Generate question paper
        paper = orchestrator.generate_question_paper(
            book_id=args.book_id,
            chapter_ids=args.chapters or [],
            params=params,
            user_id=args.user,
            title=args.title,
            progress_callback=progress_callback
        )
        
        print()  # New line after progress bar
        
        # Format output
        from src.processing.question_paper_assembler import QuestionPaperAssembler
        assembler = QuestionPaperAssembler()
        formatted = assembler.format_output(paper, output_format)
        
        # Output
        if args.output:
            with open(args.output, "w", encoding="utf-8") as f:
                f.write(formatted)
            print(f"Question paper saved to: {args.output}")
        else:
            print()
            print(formatted)
        
        print(f"\nGeneration complete!")
        print(f"  Total questions: {paper.metadata.total_questions}")
        print(f"  Total points: {paper.metadata.total_points}")
        
        return 0
        
    except ValidationError as e:
        print(f"Validation error: {e.message}", file=sys.stderr)
        return 1
    except Exception as e:
        error_response = classify_exception(e)
        print(f"Error: {error_response.message}", file=sys.stderr)
        if error_response.suggestions:
            print("Suggestions:", file=sys.stderr)
            for suggestion in error_response.suggestions:
                print(f"  - {suggestion}", file=sys.stderr)
        return 1


def main(argv: Optional[List[str]] = None) -> int:
    """Main entry point for the CLI."""
    parser = create_parser()
    args = parser.parse_args(argv)
    
    if not args.command:
        parser.print_help()
        return 0
    
    # Initialize components
    book_manager = BookManager()
    orchestrator = GenerationOrchestrator(book_manager=book_manager)
    
    # Dispatch to command handler
    if args.command == "upload":
        return cmd_upload(args, book_manager)
    elif args.command == "list":
        return cmd_list(args, book_manager)
    elif args.command == "delete":
        return cmd_delete(args, book_manager)
    elif args.command == "chapters":
        return cmd_chapters(args, book_manager)
    elif args.command == "generate":
        return cmd_generate(args, orchestrator)
    else:
        parser.print_help()
        return 1


if __name__ == "__main__":
    sys.exit(main())
