"""Unit tests for BookManager."""

import os
import tempfile
import pytest
from pathlib import Path
from datetime import datetime
import PyPDF2
from src.storage.book_manager import BookManager
from src.models.enums import FileType


class TestBookManager:
    """Test suite for BookManager class."""
    
    @pytest.fixture
    def temp_storage(self):
        """Create a temporary storage directory for testing."""
        with tempfile.TemporaryDirectory() as tmpdir:
            yield tmpdir
    
    @pytest.fixture
    def book_manager(self, temp_storage):
        """Create a BookManager instance with temporary storage."""
        return BookManager(storage_path=temp_storage)
    
    @pytest.fixture
    def sample_text_file(self, temp_storage):
        """Create a sample text file for testing."""
        file_path = Path(temp_storage) / "sample_book.txt"
        content = """Chapter 1: Introduction to Python

Python is a high-level programming language. It is known for its simplicity and readability.

Chapter 2: Variables and Data Types

Variables are used to store data. Python supports various data types including integers, floats, and strings.
"""
        # Use newline='' to preserve exact line endings
        with open(file_path, 'w', encoding='utf-8', newline='') as f:
            f.write(content)
        return str(file_path)
    
    def test_upload_text_file_success(self, book_manager, sample_text_file):
        """Test successful upload of a text file."""
        user_id = "user123"
        title = "Python Basics"
        author = "John Doe"
        
        book = book_manager.upload_book(
            user_id=user_id,
            file_path=sample_text_file,
            title=title,
            author=author
        )
        
        # Verify book properties
        assert book.id is not None
        assert len(book.id) == 36  # UUID format
        assert book.user_id == user_id
        assert book.title == title
        assert book.author == author
        assert book.file_type == FileType.TEXT
        assert len(book.content) > 0
        assert "Python is a high-level programming language" in book.content
        assert isinstance(book.upload_date, datetime)
    
    def test_upload_text_file_default_title(self, book_manager, sample_text_file):
        """Test upload with default title (filename)."""
        user_id = "user123"
        
        book = book_manager.upload_book(
            user_id=user_id,
            file_path=sample_text_file
        )
        
        # Title should default to filename without extension
        assert book.title == "sample_book"
    
    def test_upload_nonexistent_file(self, book_manager):
        """Test upload of a file that doesn't exist."""
        with pytest.raises(FileNotFoundError):
            book_manager.upload_book(
                user_id="user123",
                file_path="/nonexistent/file.txt"
            )
    
    def test_upload_non_text_file(self, book_manager, temp_storage):
        """Test upload of a non-text file that's not a PDF."""
        # Create a file with unsupported extension (not .txt, .text, or .pdf)
        docx_file = Path(temp_storage) / "sample.docx"
        docx_file.write_text("fake docx content")
        
        with pytest.raises(ValueError, match="Unsupported file type"):
            book_manager.upload_book(
                user_id="user123",
                file_path=str(docx_file)
            )
    
    def test_get_book_success(self, book_manager, sample_text_file):
        """Test retrieving a book by ID."""
        # Upload a book first
        uploaded_book = book_manager.upload_book(
            user_id="user123",
            file_path=sample_text_file,
            title="Test Book"
        )
        
        # Retrieve the book
        retrieved_book = book_manager.get_book(uploaded_book.id)
        
        # Verify all properties match
        assert retrieved_book.id == uploaded_book.id
        assert retrieved_book.user_id == uploaded_book.user_id
        assert retrieved_book.title == uploaded_book.title
        assert retrieved_book.content == uploaded_book.content
        assert retrieved_book.file_type == uploaded_book.file_type
    
    def test_get_book_not_found(self, book_manager):
        """Test retrieving a non-existent book."""
        with pytest.raises(FileNotFoundError):
            book_manager.get_book("nonexistent-id")
    
    def test_list_books_single_user(self, book_manager, sample_text_file):
        """Test listing books for a single user."""
        user_id = "user123"
        
        # Upload multiple books
        book1 = book_manager.upload_book(user_id, sample_text_file, title="Book 1")
        book2 = book_manager.upload_book(user_id, sample_text_file, title="Book 2")
        
        # List books
        summaries = book_manager.list_books(user_id)
        
        # Verify results
        assert len(summaries) == 2
        assert all(s.user_id == user_id for s in summaries)
        
        # Check that both books are in the list
        book_ids = {s.id for s in summaries}
        assert book1.id in book_ids
        assert book2.id in book_ids
    
    def test_list_books_multiple_users(self, book_manager, sample_text_file):
        """Test that users only see their own books."""
        user1_id = "user1"
        user2_id = "user2"
        
        # Upload books for different users
        book1 = book_manager.upload_book(user1_id, sample_text_file, title="User1 Book")
        book2 = book_manager.upload_book(user2_id, sample_text_file, title="User2 Book")
        
        # List books for user1
        user1_books = book_manager.list_books(user1_id)
        assert len(user1_books) == 1
        assert user1_books[0].id == book1.id
        assert user1_books[0].user_id == user1_id
        
        # List books for user2
        user2_books = book_manager.list_books(user2_id)
        assert len(user2_books) == 1
        assert user2_books[0].id == book2.id
        assert user2_books[0].user_id == user2_id
    
    def test_list_books_empty(self, book_manager):
        """Test listing books when user has no books."""
        summaries = book_manager.list_books("user_with_no_books")
        assert len(summaries) == 0
    
    def test_delete_book_success(self, book_manager, sample_text_file):
        """Test successful deletion of a book."""
        # Upload a book
        book = book_manager.upload_book("user123", sample_text_file)
        
        # Verify it exists
        retrieved = book_manager.get_book(book.id)
        assert retrieved.id == book.id
        
        # Delete the book
        result = book_manager.delete_book(book.id)
        assert result is True
        
        # Verify it no longer exists
        with pytest.raises(FileNotFoundError):
            book_manager.get_book(book.id)
    
    def test_delete_book_not_found(self, book_manager):
        """Test deleting a non-existent book."""
        result = book_manager.delete_book("nonexistent-id")
        assert result is False
    
    def test_content_preservation(self, book_manager, sample_text_file):
        """Test that content is preserved exactly during upload and retrieval."""
        # Read original content with newline preservation
        with open(sample_text_file, 'r', encoding='utf-8', newline='') as f:
            original_content = f.read()
        
        # Upload and retrieve
        uploaded = book_manager.upload_book("user123", sample_text_file)
        retrieved = book_manager.get_book(uploaded.id)
        
        # Verify content is identical
        assert uploaded.content == original_content
        assert retrieved.content == original_content
    
    def test_unique_book_ids(self, book_manager, sample_text_file):
        """Test that each uploaded book gets a unique ID."""
        user_id = "user123"
        
        # Upload same file multiple times
        book1 = book_manager.upload_book(user_id, sample_text_file)
        book2 = book_manager.upload_book(user_id, sample_text_file)
        book3 = book_manager.upload_book(user_id, sample_text_file)
        
        # Verify all IDs are unique
        ids = {book1.id, book2.id, book3.id}
        assert len(ids) == 3

    @pytest.fixture
    def sample_pdf_file(self, temp_storage):
        """Create a sample PDF file for testing using PyPDF2."""
        from PyPDF2 import PdfWriter
        from io import BytesIO
        
        file_path = Path(temp_storage) / "sample_book.pdf"
        
        # Create a PDF with text content using PyPDF2
        # Note: PyPDF2 doesn't easily create PDFs with text, so we'll use a workaround
        # We'll create a minimal valid PDF structure
        pdf_content = b"""%PDF-1.4
1 0 obj
<<
/Type /Catalog
/Pages 2 0 R
>>
endobj
2 0 obj
<<
/Type /Pages
/Kids [3 0 R 4 0 R]
/Count 2
>>
endobj
3 0 obj
<<
/Type /Page
/Parent 2 0 R
/Resources <<
/Font <<
/F1 <<
/Type /Font
/Subtype /Type1
/BaseFont /Helvetica
>>
>>
>>
/MediaBox [0 0 612 792]
/Contents 5 0 R
>>
endobj
4 0 obj
<<
/Type /Page
/Parent 2 0 R
/Resources <<
/Font <<
/F1 <<
/Type /Font
/Subtype /Type1
/BaseFont /Helvetica
>>
>>
>>
/MediaBox [0 0 612 792]
/Contents 6 0 R
>>
endobj
5 0 obj
<<
/Length 200
>>
stream
BT
/F1 12 Tf
50 750 Td
(Chapter 1: Introduction to Machine Learning) Tj
0 -20 Td
(Machine learning is a subset of artificial intelligence.) Tj
0 -20 Td
(It enables computers to learn from data.) Tj
ET
endstream
endobj
6 0 obj
<<
/Length 180
>>
stream
BT
/F1 12 Tf
50 750 Td
(Chapter 2: Neural Networks) Tj
0 -20 Td
(Neural networks are inspired by biological neural networks.) Tj
0 -20 Td
(They consist of layers of interconnected nodes.) Tj
ET
endstream
endobj
xref
0 7
0000000000 65535 f 
0000000009 00000 n 
0000000058 00000 n 
0000000115 00000 n 
0000000315 00000 n 
0000000515 00000 n 
0000000765 00000 n 
trailer
<<
/Size 7
/Root 1 0 R
>>
startxref
995
%%EOF
"""
        
        with open(file_path, 'wb') as f:
            f.write(pdf_content)
        
        return str(file_path)
    
    @pytest.fixture
    def empty_pdf_file(self, temp_storage):
        """Create an empty PDF file for testing."""
        file_path = Path(temp_storage) / "empty.pdf"
        
        # Create a minimal PDF with no text content
        pdf_content = b"""%PDF-1.4
1 0 obj
<<
/Type /Catalog
/Pages 2 0 R
>>
endobj
2 0 obj
<<
/Type /Pages
/Kids [3 0 R]
/Count 1
>>
endobj
3 0 obj
<<
/Type /Page
/Parent 2 0 R
/MediaBox [0 0 612 792]
/Contents 4 0 R
>>
endobj
4 0 obj
<<
/Length 0
>>
stream
endstream
endobj
xref
0 5
0000000000 65535 f 
0000000009 00000 n 
0000000058 00000 n 
0000000115 00000 n 
0000000214 00000 n 
trailer
<<
/Size 5
/Root 1 0 R
>>
startxref
263
%%EOF
"""
        
        with open(file_path, 'wb') as f:
            f.write(pdf_content)
        
        return str(file_path)
    
    @pytest.fixture
    def corrupted_pdf_file(self, temp_storage):
        """Create a corrupted PDF file for testing."""
        file_path = Path(temp_storage) / "corrupted.pdf"
        # Write invalid PDF content
        with open(file_path, 'w') as f:
            f.write("This is not a valid PDF file content")
        return str(file_path)
    
    # PDF Upload Tests
    
    def test_upload_pdf_file_success(self, book_manager, sample_pdf_file):
        """Test successful upload of a PDF file."""
        user_id = "user123"
        title = "ML Basics"
        author = "Jane Smith"
        
        book = book_manager.upload_book(
            user_id=user_id,
            file_path=sample_pdf_file,
            title=title,
            author=author
        )
        
        # Verify book properties
        assert book.id is not None
        assert len(book.id) == 36  # UUID format
        assert book.user_id == user_id
        assert book.title == title
        assert book.author == author
        assert book.file_type == FileType.PDF
        assert len(book.content) > 0
        assert "Machine learning" in book.content or "machine learning" in book.content.lower()
        assert isinstance(book.upload_date, datetime)
    
    def test_upload_pdf_file_default_title(self, book_manager, sample_pdf_file):
        """Test PDF upload with default title (filename)."""
        user_id = "user123"
        
        book = book_manager.upload_book(
            user_id=user_id,
            file_path=sample_pdf_file
        )
        
        # Title should default to filename without extension
        assert book.title == "sample_book"
        assert book.file_type == FileType.PDF
    
    def test_upload_pdf_extracts_text(self, book_manager, sample_pdf_file):
        """Test that PDF upload extracts text content."""
        book = book_manager.upload_book("user123", sample_pdf_file)
        
        # Verify content was extracted
        assert len(book.content) > 0
        content_lower = book.content.lower()
        
        # Check for expected content from both pages
        assert "machine learning" in content_lower or "introduction" in content_lower
    
    def test_upload_empty_pdf_fails(self, book_manager, empty_pdf_file):
        """Test that uploading an empty PDF fails with descriptive error."""
        with pytest.raises(ValueError) as exc_info:
            book_manager.upload_book("user123", empty_pdf_file)
        
        error_message = str(exc_info.value)
        assert "No text content could be extracted" in error_message or "PDF parsing failed" in error_message
    
    def test_upload_corrupted_pdf_fails(self, book_manager, corrupted_pdf_file):
        """Test that uploading a corrupted PDF fails with descriptive error."""
        with pytest.raises(ValueError) as exc_info:
            book_manager.upload_book("user123", corrupted_pdf_file)
        
        error_message = str(exc_info.value)
        assert "PDF parsing failed" in error_message
        assert "corrupted" in error_message or "not a valid PDF" in error_message
    
    def test_pdf_round_trip_preservation(self, book_manager, sample_pdf_file):
        """Test that PDF content is preserved during upload and retrieval."""
        # Upload PDF
        uploaded = book_manager.upload_book("user123", sample_pdf_file, title="Test PDF")
        
        # Retrieve the book
        retrieved = book_manager.get_book(uploaded.id)
        
        # Verify content is identical
        assert retrieved.content == uploaded.content
        assert retrieved.file_type == FileType.PDF
        assert len(retrieved.content) > 0
    
    def test_pdf_storage_and_retrieval(self, book_manager, sample_pdf_file):
        """Test that PDF books are stored and retrieved correctly."""
        # Upload PDF
        book = book_manager.upload_book("user123", sample_pdf_file, title="ML Book")
        
        # Verify storage files exist
        content_file = book_manager.content_path / f"{book.id}.pdf.txt"
        metadata_file = book_manager.metadata_path / f"{book.id}.json"
        
        assert content_file.exists()
        assert metadata_file.exists()
        
        # Retrieve and verify
        retrieved = book_manager.get_book(book.id)
        assert retrieved.id == book.id
        assert retrieved.file_type == FileType.PDF
        assert retrieved.content == book.content
    
    def test_delete_pdf_book(self, book_manager, sample_pdf_file):
        """Test deletion of PDF books."""
        # Upload PDF
        book = book_manager.upload_book("user123", sample_pdf_file)
        
        # Verify it exists
        retrieved = book_manager.get_book(book.id)
        assert retrieved.id == book.id
        
        # Delete the book
        result = book_manager.delete_book(book.id)
        assert result is True
        
        # Verify it no longer exists
        with pytest.raises(FileNotFoundError):
            book_manager.get_book(book.id)
        
        # Verify files are deleted
        content_file = book_manager.content_path / f"{book.id}.pdf.txt"
        metadata_file = book_manager.metadata_path / f"{book.id}.json"
        assert not content_file.exists()
        assert not metadata_file.exists()
    
    def test_list_books_includes_pdfs(self, book_manager, sample_text_file, sample_pdf_file):
        """Test that list_books includes both text and PDF books."""
        user_id = "user123"
        
        # Upload both text and PDF
        text_book = book_manager.upload_book(user_id, sample_text_file, title="Text Book")
        pdf_book = book_manager.upload_book(user_id, sample_pdf_file, title="PDF Book")
        
        # List books
        summaries = book_manager.list_books(user_id)
        
        # Verify both are in the list
        assert len(summaries) == 2
        
        book_ids = {s.id for s in summaries}
        assert text_book.id in book_ids
        assert pdf_book.id in book_ids
        
        # Verify file types
        file_types = {s.file_type for s in summaries}
        assert FileType.TEXT in file_types
        assert FileType.PDF in file_types
    
    def test_unsupported_file_type(self, book_manager, temp_storage):
        """Test that unsupported file types are rejected."""
        # Create a file with unsupported extension
        unsupported_file = Path(temp_storage) / "document.docx"
        unsupported_file.write_text("Some content")
        
        with pytest.raises(ValueError) as exc_info:
            book_manager.upload_book("user123", str(unsupported_file))
        
        error_message = str(exc_info.value)
        assert "Unsupported file type" in error_message
        assert ".docx" in error_message


class TestChapterDetection:
    """Test suite for chapter detection functionality."""
    
    @pytest.fixture
    def temp_storage(self):
        """Create a temporary storage directory for testing."""
        with tempfile.TemporaryDirectory() as tmpdir:
            yield tmpdir
    
    @pytest.fixture
    def book_manager(self, temp_storage):
        """Create a BookManager instance with temporary storage."""
        return BookManager(storage_path=temp_storage)
    
    @pytest.fixture
    def numbered_chapters_file(self, temp_storage):
        """Create a text file with numbered chapters."""
        file_path = Path(temp_storage) / "numbered_chapters.txt"
        content = """Chapter 1: Introduction to Python

Python is a high-level programming language. It is known for its simplicity and readability.
Python was created by Guido van Rossum and first released in 1991.

Chapter 2: Variables and Data Types

Variables are used to store data. Python supports various data types including integers, floats, and strings.
You can assign values to variables using the equals sign.

Chapter 3: Control Flow

Control flow statements allow you to control the execution of your program.
Python supports if statements, for loops, and while loops.
"""
        with open(file_path, 'w', encoding='utf-8', newline='') as f:
            f.write(content)
        return str(file_path)
    
    @pytest.fixture
    def section_headings_file(self, temp_storage):
        """Create a text file with section headings."""
        file_path = Path(temp_storage) / "section_headings.txt"
        content = """1. Introduction to Machine Learning

Machine learning is a subset of artificial intelligence that enables computers to learn from data.
It has applications in many fields including healthcare, finance, and transportation.

2. Supervised Learning

Supervised learning involves training a model on labeled data.
The model learns to map inputs to outputs based on example input-output pairs.

3. Unsupervised Learning

Unsupervised learning involves finding patterns in unlabeled data.
Common techniques include clustering and dimensionality reduction.
"""
        with open(file_path, 'w', encoding='utf-8', newline='') as f:
            f.write(content)
        return str(file_path)
    
    @pytest.fixture
    def caps_headings_file(self, temp_storage):
        """Create a text file with all-caps headings."""
        file_path = Path(temp_storage) / "caps_headings.txt"
        content = """INTRODUCTION TO NEURAL NETWORKS

Neural networks are computational models inspired by biological neural networks.
They consist of layers of interconnected nodes that process information.

FEEDFORWARD NEURAL NETWORKS

Feedforward networks are the simplest type of neural network.
Information flows in one direction from input to output.

BACKPROPAGATION ALGORITHM

Backpropagation is used to train neural networks.
It calculates gradients and updates weights to minimize error.
"""
        with open(file_path, 'w', encoding='utf-8', newline='') as f:
            f.write(content)
        return str(file_path)
    
    @pytest.fixture
    def no_chapters_file(self, temp_storage):
        """Create a text file with no detectable chapter structure."""
        file_path = Path(temp_storage) / "no_chapters.txt"
        content = """This is a simple document without any chapter structure.
It contains several paragraphs of text but no clear chapter boundaries.

The content flows continuously without section breaks or numbered headings.
This type of document should be treated as a single chapter.

Even though there are multiple paragraphs, there are no markers that indicate
separate chapters or sections in the traditional sense.
"""
        with open(file_path, 'w', encoding='utf-8', newline='') as f:
            f.write(content)
        return str(file_path)
    
    def test_detect_numbered_chapters(self, book_manager, numbered_chapters_file):
        """Test detection of numbered chapters (Chapter 1, Chapter 2, etc.)."""
        # Upload book
        book = book_manager.upload_book("user123", numbered_chapters_file, title="Python Book")
        
        # Extract chapters
        chapters = book_manager.extract_chapters(book.id)
        
        # Verify chapters were detected
        assert len(chapters) == 3
        
        # Verify chapter properties
        assert chapters[0].chapter_number == 1
        assert "Introduction to Python" in chapters[0].title
        assert "high-level programming language" in chapters[0].content
        
        assert chapters[1].chapter_number == 2
        assert "Variables and Data Types" in chapters[1].title
        assert "store data" in chapters[1].content
        
        assert chapters[2].chapter_number == 3
        assert "Control Flow" in chapters[2].title
        assert "if statements" in chapters[2].content
    
    def test_detect_section_headings(self, book_manager, section_headings_file):
        """Test detection of section headings (1. Title, 2. Title, etc.)."""
        # Upload book
        book = book_manager.upload_book("user123", section_headings_file, title="ML Book")
        
        # Extract chapters
        chapters = book_manager.extract_chapters(book.id)
        
        # Verify chapters were detected
        assert len(chapters) == 3
        
        # Verify chapter properties
        assert chapters[0].chapter_number == 1
        assert "Introduction to Machine Learning" in chapters[0].title
        assert "artificial intelligence" in chapters[0].content
        
        assert chapters[1].chapter_number == 2
        assert "Supervised Learning" in chapters[1].title
        assert "labeled data" in chapters[1].content
        
        assert chapters[2].chapter_number == 3
        assert "Unsupervised Learning" in chapters[2].title
        assert "unlabeled data" in chapters[2].content
    
    def test_detect_caps_headings(self, book_manager, caps_headings_file):
        """Test detection of all-caps headings."""
        # Upload book
        book = book_manager.upload_book("user123", caps_headings_file, title="Neural Networks")
        
        # Extract chapters
        chapters = book_manager.extract_chapters(book.id)
        
        # Verify chapters were detected
        assert len(chapters) == 3
        
        # Verify chapter properties
        assert chapters[0].chapter_number == 1
        assert "Introduction To Neural Networks" in chapters[0].title or "INTRODUCTION TO NEURAL NETWORKS" in chapters[0].title
        assert "computational models" in chapters[0].content
        
        assert chapters[1].chapter_number == 2
        assert "Feedforward" in chapters[1].title
        
        assert chapters[2].chapter_number == 3
        assert "Backpropagation" in chapters[2].title
    
    def test_no_chapters_detected_creates_default(self, book_manager, no_chapters_file):
        """Test that books with no detectable chapters get a single default chapter."""
        # Upload book
        book = book_manager.upload_book("user123", no_chapters_file, title="Simple Document")
        
        # Extract chapters
        chapters = book_manager.extract_chapters(book.id)
        
        # Verify single default chapter was created
        assert len(chapters) == 1
        assert chapters[0].chapter_number == 1
        assert chapters[0].title == "Simple Document"  # Uses book title
        assert "simple document without any chapter structure" in chapters[0].content
        assert len(chapters[0].content) == len(book.content)
    
    def test_manual_chapter_specification(self, book_manager, no_chapters_file):
        """Test manual chapter specification by position."""
        # Upload book
        book = book_manager.upload_book("user123", no_chapters_file, title="Manual Chapters")
        
        # Define manual chapters by position
        manual_chapters = [
            ("First Section", 0, 150),
            ("Second Section", 150, 300),
            ("Third Section", 300, len(book.content))
        ]
        
        # Extract chapters with manual specification
        chapters = book_manager.extract_chapters(book.id, manual_chapters=manual_chapters)
        
        # Verify chapters were created
        assert len(chapters) == 3
        
        # Verify chapter properties
        assert chapters[0].title == "First Section"
        assert chapters[0].chapter_number == 1
        assert len(chapters[0].content) > 0
        
        assert chapters[1].title == "Second Section"
        assert chapters[1].chapter_number == 2
        
        assert chapters[2].title == "Third Section"
        assert chapters[2].chapter_number == 3
    
    def test_manual_chapter_invalid_positions(self, book_manager, no_chapters_file):
        """Test that invalid manual chapter positions raise errors."""
        # Upload book
        book = book_manager.upload_book("user123", no_chapters_file)
        
        # Define invalid manual chapters (end position beyond content length)
        manual_chapters = [
            ("Chapter 1", 0, 100),
            ("Chapter 2", 100, 99999)  # Invalid: beyond content length
        ]
        
        # Should raise ValueError
        with pytest.raises(ValueError, match="Invalid chapter positions"):
            book_manager.extract_chapters(book.id, manual_chapters=manual_chapters)
    
    def test_chapter_content_coverage(self, book_manager, numbered_chapters_file):
        """Test that extracted chapters cover all book content."""
        # Upload book
        book = book_manager.upload_book("user123", numbered_chapters_file)
        
        # Extract chapters
        chapters = book_manager.extract_chapters(book.id)
        
        # Concatenate all chapter content
        combined_content = "\n".join(ch.content for ch in chapters)
        
        # Verify all major content is present
        assert "Introduction to Python" in combined_content
        assert "Variables and Data Types" in combined_content
        assert "Control Flow" in combined_content
        assert "high-level programming language" in combined_content
        assert "store data" in combined_content
        assert "if statements" in combined_content
    
    def test_chapter_ids_are_unique(self, book_manager, numbered_chapters_file):
        """Test that all chapter IDs are unique."""
        # Upload book
        book = book_manager.upload_book("user123", numbered_chapters_file)
        
        # Extract chapters
        chapters = book_manager.extract_chapters(book.id)
        
        # Verify all IDs are unique
        chapter_ids = [ch.id for ch in chapters]
        assert len(chapter_ids) == len(set(chapter_ids))
    
    def test_chapter_book_id_matches(self, book_manager, numbered_chapters_file):
        """Test that chapter book_id matches the parent book."""
        # Upload book
        book = book_manager.upload_book("user123", numbered_chapters_file)
        
        # Extract chapters
        chapters = book_manager.extract_chapters(book.id)
        
        # Verify all chapters have correct book_id
        for chapter in chapters:
            assert chapter.book_id == book.id
    
    def test_chapters_stored_with_book(self, book_manager, numbered_chapters_file):
        """Test that chapters are stored and retrieved with the book."""
        # Upload book
        book = book_manager.upload_book("user123", numbered_chapters_file)
        
        # Extract chapters
        chapters = book_manager.extract_chapters(book.id)
        
        # Retrieve book
        retrieved_book = book_manager.get_book(book.id)
        
        # Verify chapters are included
        assert len(retrieved_book.chapters) == len(chapters)
        assert retrieved_book.chapters[0].title == chapters[0].title
    
    def test_automatic_chapter_extraction_on_upload(self, book_manager, numbered_chapters_file):
        """Test that chapters are automatically extracted during upload."""
        # Upload book
        book = book_manager.upload_book("user123", numbered_chapters_file, title="Auto Extract")
        
        # Chapters should already be extracted
        assert len(book.chapters) > 0
        assert book.chapters[0].chapter_number == 1
    
    def test_word_numbered_chapters(self, book_manager, temp_storage):
        """Test detection of chapters with word numbers (Chapter One, Chapter Two)."""
        file_path = Path(temp_storage) / "word_chapters.txt"
        content = """Chapter One: Getting Started

This is the first chapter of the book.

Chapter Two: Advanced Topics

This is the second chapter of the book.

Chapter Three: Conclusion

This is the final chapter.
"""
        with open(file_path, 'w', encoding='utf-8', newline='') as f:
            f.write(content)
        
        # Upload and extract
        book = book_manager.upload_book("user123", str(file_path))
        chapters = book_manager.extract_chapters(book.id)
        
        # Verify detection
        assert len(chapters) == 3
        assert chapters[0].chapter_number == 1
        assert "Getting Started" in chapters[0].title
        assert chapters[1].chapter_number == 2
        assert "Advanced Topics" in chapters[1].title
        assert chapters[2].chapter_number == 3
        assert "Conclusion" in chapters[2].title


class TestChapterContentExtraction:
    """Test suite for chapter content extraction functionality (Task 3.2)."""
    
    @pytest.fixture
    def temp_storage(self):
        """Create a temporary storage directory for testing."""
        with tempfile.TemporaryDirectory() as tmpdir:
            yield tmpdir
    
    @pytest.fixture
    def book_manager(self, temp_storage):
        """Create a BookManager instance with temporary storage."""
        return BookManager(storage_path=temp_storage)
    
    @pytest.fixture
    def multi_chapter_file(self, temp_storage):
        """Create a text file with multiple chapters for testing."""
        file_path = Path(temp_storage) / "multi_chapter.txt"
        content = """Chapter 1: Introduction to Data Science

Data science is an interdisciplinary field that uses scientific methods, processes, algorithms and systems to extract knowledge and insights from structured and unstructured data.

Chapter 2: Python for Data Science

Python is one of the most popular programming languages for data science. It has a rich ecosystem of libraries including NumPy, Pandas, and Scikit-learn.

Chapter 3: Machine Learning Basics

Machine learning is a subset of artificial intelligence that enables computers to learn from data without being explicitly programmed.

Chapter 4: Deep Learning

Deep learning is a subset of machine learning that uses neural networks with multiple layers to learn hierarchical representations of data.
"""
        with open(file_path, 'w', encoding='utf-8', newline='') as f:
            f.write(content)
        return str(file_path)
    
    def test_get_all_chapters(self, book_manager, multi_chapter_file):
        """Test retrieving all chapters from a book."""
        # Upload book
        book = book_manager.upload_book("user123", multi_chapter_file, title="Data Science Book")
        
        # Get all chapters (no chapter_ids specified)
        chapters = book_manager.get_chapters(book.id)
        
        # Verify all chapters returned
        assert len(chapters) == 4
        assert chapters[0].chapter_number == 1
        assert "Introduction to Data Science" in chapters[0].title
        assert chapters[1].chapter_number == 2
        assert "Python for Data Science" in chapters[1].title
        assert chapters[2].chapter_number == 3
        assert "Machine Learning Basics" in chapters[2].title
        assert chapters[3].chapter_number == 4
        assert "Deep Learning" in chapters[3].title
    
    def test_get_specific_chapters_by_id(self, book_manager, multi_chapter_file):
        """Test retrieving specific chapters by their IDs."""
        # Upload book
        book = book_manager.upload_book("user123", multi_chapter_file, title="Data Science Book")
        
        # Get all chapters first to know their IDs
        all_chapters = book_manager.get_chapters(book.id)
        
        # Select specific chapters (1st and 3rd)
        selected_ids = [all_chapters[0].id, all_chapters[2].id]
        selected_chapters = book_manager.get_chapters(book.id, chapter_ids=selected_ids)
        
        # Verify correct chapters returned
        assert len(selected_chapters) == 2
        assert selected_chapters[0].id == all_chapters[0].id
        assert selected_chapters[1].id == all_chapters[2].id
        assert "Introduction to Data Science" in selected_chapters[0].title
        assert "Machine Learning Basics" in selected_chapters[1].title
    
    def test_get_chapters_by_number(self, book_manager, multi_chapter_file):
        """Test retrieving specific chapters by their chapter numbers."""
        # Upload book
        book = book_manager.upload_book("user123", multi_chapter_file, title="Data Science Book")
        
        # Get chapters 2 and 4
        selected_chapters = book_manager.get_chapters_by_number(book.id, [2, 4])
        
        # Verify correct chapters returned
        assert len(selected_chapters) == 2
        assert selected_chapters[0].chapter_number == 2
        assert selected_chapters[1].chapter_number == 4
        assert "Python for Data Science" in selected_chapters[0].title
        assert "Deep Learning" in selected_chapters[1].title
    
    def test_get_chapters_by_number_maintains_order(self, book_manager, multi_chapter_file):
        """Test that chapters are returned in numerical order regardless of request order."""
        # Upload book
        book = book_manager.upload_book("user123", multi_chapter_file, title="Data Science Book")
        
        # Request chapters in non-sequential order
        selected_chapters = book_manager.get_chapters_by_number(book.id, [4, 1, 3])
        
        # Verify chapters are sorted by chapter number
        assert len(selected_chapters) == 3
        assert selected_chapters[0].chapter_number == 1
        assert selected_chapters[1].chapter_number == 3
        assert selected_chapters[2].chapter_number == 4
    
    def test_get_chapters_invalid_id(self, book_manager, multi_chapter_file):
        """Test that requesting invalid chapter ID raises error."""
        # Upload book
        book = book_manager.upload_book("user123", multi_chapter_file, title="Data Science Book")
        
        # Try to get non-existent chapter
        with pytest.raises(ValueError, match="Chapter not found"):
            book_manager.get_chapters(book.id, chapter_ids=["invalid_chapter_id"])
    
    def test_get_chapters_invalid_number(self, book_manager, multi_chapter_file):
        """Test that requesting invalid chapter number raises error."""
        # Upload book
        book = book_manager.upload_book("user123", multi_chapter_file, title="Data Science Book")
        
        # Try to get non-existent chapter number
        with pytest.raises(ValueError, match="Chapter number not found: 99"):
            book_manager.get_chapters_by_number(book.id, [99])
    
    def test_chapter_content_is_complete(self, book_manager, multi_chapter_file):
        """Test that extracted chapter content is complete and accurate."""
        # Upload book
        book = book_manager.upload_book("user123", multi_chapter_file, title="Data Science Book")
        
        # Get specific chapter
        chapters = book_manager.get_chapters_by_number(book.id, [2])
        
        # Verify content is complete
        assert len(chapters) == 1
        chapter = chapters[0]
        assert "Python is one of the most popular programming languages" in chapter.content
        assert "NumPy, Pandas, and Scikit-learn" in chapter.content
        assert len(chapter.content) > 100  # Substantial content
    
    def test_chapter_structure_preserved(self, book_manager, multi_chapter_file):
        """Test that chapter structure and ordering is preserved."""
        # Upload book
        book = book_manager.upload_book("user123", multi_chapter_file, title="Data Science Book")
        
        # Get all chapters
        chapters = book_manager.get_chapters(book.id)
        
        # Verify structure is preserved
        for i, chapter in enumerate(chapters):
            assert chapter.chapter_number == i + 1
            assert chapter.book_id == book.id
            assert chapter.id is not None
            assert chapter.content is not None
            assert len(chapter.content) > 0
    
    def test_get_chapters_from_book_without_chapters(self, book_manager, temp_storage):
        """Test getting chapters from a book that hasn't had chapters extracted yet."""
        # Create a simple file
        file_path = Path(temp_storage) / "simple.txt"
        content = """Chapter 1: First Chapter

This is the first chapter.

Chapter 2: Second Chapter

This is the second chapter.
"""
        with open(file_path, 'w', encoding='utf-8', newline='') as f:
            f.write(content)
        
        # Upload book but manually clear chapters to simulate no extraction
        book = book_manager.upload_book("user123", str(file_path))
        book.chapters = []
        book_manager._store_book(book)
        
        # Get chapters should automatically extract them
        chapters = book_manager.get_chapters(book.id)
        
        # Verify chapters were extracted
        assert len(chapters) > 0
        assert chapters[0].content is not None
    
    def test_selected_chapters_content_coverage(self, book_manager, multi_chapter_file):
        """Test that selected chapters contain all their content without overlap."""
        # Upload book
        book = book_manager.upload_book("user123", multi_chapter_file, title="Data Science Book")
        
        # Get chapters 1 and 3
        selected = book_manager.get_chapters_by_number(book.id, [1, 3])
        
        # Verify chapter 1 content
        assert "Data science is an interdisciplinary field" in selected[0].content
        assert "Python" not in selected[0].content  # Should not contain chapter 2 content
        
        # Verify chapter 3 content
        assert "Machine learning is a subset of artificial intelligence" in selected[1].content
        assert "Deep learning" not in selected[1].content  # Should not contain chapter 4 content
    
    def test_get_single_chapter(self, book_manager, multi_chapter_file):
        """Test retrieving a single chapter."""
        # Upload book
        book = book_manager.upload_book("user123", multi_chapter_file, title="Data Science Book")
        
        # Get single chapter by number
        chapters = book_manager.get_chapters_by_number(book.id, [3])
        
        # Verify single chapter returned
        assert len(chapters) == 1
        assert chapters[0].chapter_number == 3
        assert "Machine Learning Basics" in chapters[0].title
    
    def test_get_chapters_preserves_metadata(self, book_manager, multi_chapter_file):
        """Test that chapter metadata is preserved during extraction."""
        # Upload book
        book = book_manager.upload_book("user123", multi_chapter_file, title="Data Science Book")
        
        # Get chapters
        chapters = book_manager.get_chapters(book.id)
        
        # Verify all metadata fields are present
        for chapter in chapters:
            assert chapter.id is not None
            assert chapter.book_id == book.id
            assert chapter.title is not None
            assert chapter.chapter_number > 0
            assert chapter.content is not None
            # start_page and end_page may be None for text files
    
    def test_multiple_users_chapter_isolation(self, book_manager, multi_chapter_file):
        """Test that chapter extraction respects user isolation."""
        # Upload same book for two different users
        book1 = book_manager.upload_book("user1", multi_chapter_file, title="User1 Book")
        book2 = book_manager.upload_book("user2", multi_chapter_file, title="User2 Book")
        
        # Get chapters for each book
        chapters1 = book_manager.get_chapters(book1.id)
        chapters2 = book_manager.get_chapters(book2.id)
        
        # Verify chapters are separate
        assert len(chapters1) == len(chapters2)
        assert chapters1[0].book_id == book1.id
        assert chapters2[0].book_id == book2.id
        assert chapters1[0].id != chapters2[0].id  # Different chapter IDs
