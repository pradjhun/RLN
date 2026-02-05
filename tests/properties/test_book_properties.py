"""Property-based tests for Book Manager using Hypothesis.

This module contains property-based tests that validate universal correctness
properties of the Book Manager component across randomly generated inputs.
"""

import tempfile
import pytest
from pathlib import Path
from datetime import datetime
from hypothesis import given, strategies as st, settings
from src.storage.book_manager import BookManager
from src.models.enums import FileType


@pytest.fixture
def temp_book_manager():
    """Create a BookManager with temporary storage for property tests."""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield BookManager(storage_path=tmpdir)


@pytest.mark.property
@given(
    content=st.text(min_size=1, max_size=10000),
    user_id=st.text(min_size=1, max_size=100),
    title=st.text(min_size=1, max_size=200),
)
@settings(max_examples=20)
def test_text_file_round_trip_preservation(content, user_id, title):
    """
    **Feature: question-paper-generation, Property 1: Text File Round-Trip Preservation**
    
    **Validates: Requirements 1.2, 1.5**
    
    For any text content, storing it as a book and then retrieving it should 
    return content that is identical to the original.
    
    This property ensures that the BookManager preserves text content exactly
    during the upload and retrieval cycle, with no data loss or corruption.
    """
    # Create a temporary BookManager for this test
    with tempfile.TemporaryDirectory() as tmpdir:
        book_manager = BookManager(storage_path=tmpdir)
        
        # Create a temporary text file with the generated content
        # Use newline='' to preserve exact line endings
        with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False, encoding='utf-8', newline='') as f:
            f.write(content)
            temp_file_path = f.name
        
        try:
            # Upload the book
            uploaded_book = book_manager.upload_book(
                user_id=user_id,
                file_path=temp_file_path,
                title=title
            )
            
            # Retrieve the book
            retrieved_book = book_manager.get_book(uploaded_book.id)
            
            # Property: Retrieved content must be identical to original content
            assert retrieved_book.content == content, \
                f"Content mismatch: expected {len(content)} chars, got {len(retrieved_book.content)} chars"
            
            # Additional invariants that should hold
            assert retrieved_book.id == uploaded_book.id, "Book ID should be preserved"
            assert retrieved_book.user_id == user_id, "User ID should be preserved"
            assert retrieved_book.title == title, "Title should be preserved"
            
        finally:
            # Clean up temporary file
            Path(temp_file_path).unlink(missing_ok=True)



# PDF Generation Strategies for Property Testing

def create_valid_pdf_with_text(text_content: str) -> bytes:
    """
    Create a valid PDF with the given text content.
    
    Args:
        text_content: Text to include in the PDF
    
    Returns:
        PDF file content as bytes
    """
    # Filter text to only include ASCII characters that can be encoded in latin-1
    # This ensures we can create valid PDFs without encoding errors
    safe_text = ''.join(c for c in text_content if ord(c) < 256)
    
    # If filtering removed all characters, use a default text
    if not safe_text or len(safe_text.strip()) == 0:
        safe_text = "Sample PDF text content for testing"
    
    # Escape special characters in text for PDF
    # Replace parentheses and backslashes which are special in PDF strings
    safe_text = safe_text.replace('\\', '\\\\').replace('(', '\\(').replace(')', '\\)')
    
    # Limit text length to avoid creating huge PDFs
    if len(safe_text) > 500:
        safe_text = safe_text[:500]
    
    # Create a minimal valid PDF with text content
    pdf_content = f"""%PDF-1.4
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
/Contents 4 0 R
>>
endobj
4 0 obj
<<
/Length {len(safe_text) + 50}
>>
stream
BT
/F1 12 Tf
50 750 Td
({safe_text}) Tj
ET
endstream
endobj
xref
0 5
0000000000 65535 f 
0000000009 00000 n 
0000000058 00000 n 
0000000115 00000 n 
0000000315 00000 n 
trailer
<<
/Size 5
/Root 1 0 R
>>
startxref
{400 + len(safe_text)}
%%EOF
"""
    return pdf_content.encode('latin-1')


def create_empty_pdf() -> bytes:
    """
    Create a valid PDF with no text content.
    
    Returns:
        PDF file content as bytes
    """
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
    return pdf_content


def create_corrupted_pdf(corruption_type: str) -> bytes:
    """
    Create various types of corrupted PDF files.
    
    Args:
        corruption_type: Type of corruption to apply
    
    Returns:
        Corrupted PDF file content as bytes
    """
    if corruption_type == "invalid_header":
        # PDF with invalid header
        return b"Not a PDF file\nJust some random text"
    
    elif corruption_type == "truncated":
        # PDF that's cut off in the middle
        return b"""%PDF-1.4
1 0 obj
<<
/Type /Catalog
/Pages 2 0 R
>>
endobj
2 0 obj
<<
/Type /Pages
"""
    
    elif corruption_type == "missing_xref":
        # PDF without proper xref table
        return b"""%PDF-1.4
1 0 obj
<<
/Type /Catalog
>>
endobj
%%EOF
"""
    
    else:  # "random_bytes"
        # Random binary data
        return b"\x00\x01\x02\x03\x04\x05\x06\x07\x08\x09" * 10


# Hypothesis strategies for PDF generation

@st.composite
def pdf_scenario(draw):
    """
    Generate various PDF scenarios for testing.
    
    Returns a tuple of (pdf_bytes, expected_outcome) where:
    - pdf_bytes: The PDF file content
    - expected_outcome: "success" or "error"
    """
    scenario_type = draw(st.sampled_from([
        "valid_with_text",
        "valid_empty",
        "corrupted_invalid_header",
        "corrupted_truncated",
        "corrupted_missing_xref",
        "corrupted_random_bytes"
    ]))
    
    if scenario_type == "valid_with_text":
        # Generate valid PDF with text content
        # Use ASCII-compatible characters to avoid encoding issues
        text = draw(st.text(
            min_size=10, 
            max_size=500, 
            alphabet=st.characters(
                min_codepoint=32,  # Space
                max_codepoint=126,  # Tilde (printable ASCII)
                blacklist_characters='\\()'  # Exclude PDF special chars
            )
        ))
        pdf_bytes = create_valid_pdf_with_text(text)
        return (pdf_bytes, "success")
    
    elif scenario_type == "valid_empty":
        # Valid PDF but no text content
        pdf_bytes = create_empty_pdf()
        return (pdf_bytes, "error")  # Should fail with descriptive error
    
    else:
        # Corrupted PDF scenarios
        corruption_type = scenario_type.replace("corrupted_", "")
        pdf_bytes = create_corrupted_pdf(corruption_type)
        return (pdf_bytes, "error")  # Should fail with descriptive error


@pytest.mark.property
@given(
    scenario=pdf_scenario(),
    user_id=st.text(min_size=1, max_size=100),
    title=st.text(min_size=1, max_size=200),
)
@settings(max_examples=20, deadline=None)
def test_pdf_parsing_robustness(scenario, user_id, title):
    """
    **Feature: question-paper-generation, Property 2: PDF Parsing Robustness**
    
    **Validates: Requirements 1.1, 1.3**
    
    For any valid PDF file, parsing should either successfully extract non-empty 
    text content or return a descriptive error message, but never crash or hang.
    
    This property ensures that the BookManager handles all PDF scenarios gracefully:
    - Valid PDFs with text: Successfully extract content
    - Valid PDFs without text: Return descriptive error
    - Corrupted PDFs: Return descriptive error (never crash)
    """
    pdf_bytes, expected_outcome = scenario
    
    # Create a temporary BookManager for this test
    with tempfile.TemporaryDirectory() as tmpdir:
        book_manager = BookManager(storage_path=tmpdir)
        
        # Create a temporary PDF file with the generated content
        with tempfile.NamedTemporaryFile(mode='wb', suffix='.pdf', delete=False) as f:
            f.write(pdf_bytes)
            temp_file_path = f.name
        
        try:
            if expected_outcome == "success":
                # Should successfully upload and extract text
                try:
                    uploaded_book = book_manager.upload_book(
                        user_id=user_id,
                        file_path=temp_file_path,
                        title=title
                    )
                    
                    # Property 1: Book should be created with PDF file type
                    assert uploaded_book.file_type == FileType.PDF, \
                        "Uploaded PDF should have file_type=PDF"
                    
                    # Property 2: Content should be non-empty
                    assert len(uploaded_book.content) > 0, \
                        "Successfully parsed PDF should have non-empty content"
                    
                    # Property 3: Content should contain some text (not just whitespace)
                    assert len(uploaded_book.content.strip()) > 0, \
                        "Successfully parsed PDF should have non-whitespace content"
                    
                except Exception as e:
                    # If parsing fails for a valid PDF with text, this is a bug
                    pytest.fail(
                        f"Valid PDF with text should not raise exception. "
                        f"Got: {type(e).__name__}: {str(e)}"
                    )
            
            else:  # expected_outcome == "error"
                # Should fail with a descriptive error (ValueError)
                try:
                    uploaded_book = book_manager.upload_book(
                        user_id=user_id,
                        file_path=temp_file_path,
                        title=title
                    )
                    
                    # If we get here with empty/corrupted PDF, it should have failed
                    # But some corrupted PDFs might accidentally parse to empty content
                    # In that case, verify it was caught
                    if len(uploaded_book.content.strip()) == 0:
                        pytest.fail(
                            "Empty/corrupted PDF should raise ValueError, "
                            "not return empty content"
                        )
                    
                except ValueError as e:
                    # Property 4: Error message should be descriptive
                    error_message = str(e)
                    assert len(error_message) > 0, \
                        "Error message should not be empty"
                    
                    # Property 5: Error message should mention PDF or parsing
                    assert any(keyword in error_message.lower() for keyword in 
                              ['pdf', 'parsing', 'extract', 'corrupted', 'invalid', 'empty']), \
                        f"Error message should be descriptive. Got: {error_message}"
                    
                except Exception as e:
                    # Property 6: Should not crash with unexpected exceptions
                    # ValueError is expected, but other exceptions indicate a bug
                    pytest.fail(
                        f"PDF parsing should raise ValueError with descriptive message, "
                        f"not {type(e).__name__}: {str(e)}"
                    )
        
        finally:
            # Clean up temporary file
            Path(temp_file_path).unlink(missing_ok=True)


# Property 3: Book ID Uniqueness

@pytest.mark.property
@given(
    books_data=st.lists(
        st.tuples(
            st.text(min_size=1, max_size=100),  # user_id
            st.text(min_size=1, max_size=200),  # title
            st.text(min_size=1, max_size=1000)  # content
        ),
        min_size=1,
        max_size=20
    )
)
@settings(max_examples=20, deadline=None)
def test_book_id_uniqueness(books_data):
    """
    **Feature: question-paper-generation, Property 3: Book ID Uniqueness**
    
    **Validates: Requirements 1.4**
    
    For any set of books uploaded by any user, all assigned book IDs should be 
    unique across the entire system.
    
    This property ensures that the BookManager never assigns duplicate IDs,
    preventing data corruption and ensuring reliable book identification.
    """
    # Create a temporary BookManager for this test
    with tempfile.TemporaryDirectory() as tmpdir:
        book_manager = BookManager(storage_path=tmpdir)
        
        uploaded_books = []
        
        # Upload all books
        for user_id, title, content in books_data:
            # Create temporary text file
            with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False, encoding='utf-8', newline='') as f:
                f.write(content)
                temp_file_path = f.name
            
            try:
                book = book_manager.upload_book(
                    user_id=user_id,
                    file_path=temp_file_path,
                    title=title
                )
                uploaded_books.append(book)
            finally:
                Path(temp_file_path).unlink(missing_ok=True)
        
        # Property: All book IDs must be unique
        book_ids = [book.id for book in uploaded_books]
        unique_ids = set(book_ids)
        
        assert len(book_ids) == len(unique_ids), \
            f"Duplicate book IDs found: {len(book_ids)} books but only {len(unique_ids)} unique IDs"
        
        # Additional invariant: All IDs should be non-empty strings
        for book_id in book_ids:
            assert isinstance(book_id, str), f"Book ID should be string, got {type(book_id)}"
            assert len(book_id) > 0, "Book ID should not be empty"


# Property 4: User Book Isolation

@pytest.mark.property
@given(
    users_books=st.lists(
        st.tuples(
            st.text(min_size=1, max_size=50),  # user_id
            st.lists(
                st.tuples(
                    st.text(min_size=1, max_size=100),  # title
                    st.text(min_size=1, max_size=500)   # content
                ),
                min_size=1,
                max_size=5
            )
        ),
        min_size=2,  # At least 2 users to test isolation
        max_size=5,
        unique_by=lambda x: x[0]  # Ensure unique user IDs
    )
)
@settings(max_examples=20, deadline=None)
def test_user_book_isolation(users_books):
    """
    **Feature: question-paper-generation, Property 4: User Book Isolation**
    
    **Validates: Requirements 2.1**
    
    For any user and any set of books in the system, listing books for that user 
    should return exactly the books belonging to that user and no books belonging 
    to other users.
    
    This property ensures proper data isolation between users, preventing
    unauthorized access to other users' books.
    """
    # Create a temporary BookManager for this test
    with tempfile.TemporaryDirectory() as tmpdir:
        book_manager = BookManager(storage_path=tmpdir)
        
        # Track which books belong to which user
        user_to_book_ids = {}
        
        # Upload books for all users
        for user_id, books_data in users_books:
            user_to_book_ids[user_id] = []
            
            for title, content in books_data:
                # Create temporary text file
                with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False, encoding='utf-8', newline='') as f:
                    f.write(content)
                    temp_file_path = f.name
                
                try:
                    book = book_manager.upload_book(
                        user_id=user_id,
                        file_path=temp_file_path,
                        title=title
                    )
                    user_to_book_ids[user_id].append(book.id)
                finally:
                    Path(temp_file_path).unlink(missing_ok=True)
        
        # Property: For each user, list_books should return exactly their books
        for user_id, expected_book_ids in user_to_book_ids.items():
            user_books = book_manager.list_books(user_id)
            actual_book_ids = [book.id for book in user_books]
            
            # Convert to sets for comparison (order doesn't matter)
            expected_set = set(expected_book_ids)
            actual_set = set(actual_book_ids)
            
            # Property 1: All expected books are returned
            assert expected_set == actual_set, \
                f"User {user_id}: Expected {len(expected_set)} books, got {len(actual_set)}. " \
                f"Missing: {expected_set - actual_set}, Extra: {actual_set - expected_set}"
            
            # Property 2: No books from other users are returned
            all_other_book_ids = set()
            for other_user_id, other_book_ids in user_to_book_ids.items():
                if other_user_id != user_id:
                    all_other_book_ids.update(other_book_ids)
            
            leaked_books = actual_set.intersection(all_other_book_ids)
            assert len(leaked_books) == 0, \
                f"User {user_id} can see books from other users: {leaked_books}"
            
            # Property 3: All returned books have correct user_id
            for book_summary in user_books:
                assert book_summary.user_id == user_id, \
                    f"Book {book_summary.id} has wrong user_id: {book_summary.user_id} != {user_id}"


# Property 5: Retrieved Book Completeness

@pytest.mark.property
@given(
    user_id=st.text(min_size=1, max_size=100),
    title=st.text(min_size=1, max_size=200),
    author=st.one_of(st.none(), st.text(min_size=1, max_size=100)),
    content=st.text(min_size=1, max_size=5000)
)
@settings(max_examples=20, deadline=None)
def test_retrieved_book_completeness(user_id, title, author, content):
    """
    **Feature: question-paper-generation, Property 5: Retrieved Book Completeness**
    
    **Validates: Requirements 2.2, 2.3**
    
    For any book that has been successfully uploaded, retrieving it should return 
    an object containing all required fields: id, title, upload_date, content, 
    and chapters list.
    
    This property ensures that book retrieval returns complete and valid data,
    with no missing or corrupted fields.
    """
    # Create a temporary BookManager for this test
    with tempfile.TemporaryDirectory() as tmpdir:
        book_manager = BookManager(storage_path=tmpdir)
        
        # Create temporary text file
        with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False, encoding='utf-8', newline='') as f:
            f.write(content)
            temp_file_path = f.name
        
        try:
            # Upload the book
            uploaded_book = book_manager.upload_book(
                user_id=user_id,
                file_path=temp_file_path,
                title=title,
                author=author
            )
            
            # Retrieve the book
            retrieved_book = book_manager.get_book(uploaded_book.id)
            
            # Property 1: Required field 'id' is present and non-empty
            assert hasattr(retrieved_book, 'id'), "Retrieved book must have 'id' field"
            assert retrieved_book.id is not None, "Book ID must not be None"
            assert isinstance(retrieved_book.id, str), "Book ID must be a string"
            assert len(retrieved_book.id) > 0, "Book ID must not be empty"
            
            # Property 2: Required field 'title' is present and matches
            assert hasattr(retrieved_book, 'title'), "Retrieved book must have 'title' field"
            assert retrieved_book.title == title, \
                f"Title mismatch: expected '{title}', got '{retrieved_book.title}'"
            
            # Property 3: Required field 'upload_date' is present and valid
            assert hasattr(retrieved_book, 'upload_date'), "Retrieved book must have 'upload_date' field"
            assert retrieved_book.upload_date is not None, "Upload date must not be None"
            assert isinstance(retrieved_book.upload_date, datetime), \
                f"Upload date must be datetime, got {type(retrieved_book.upload_date)}"
            
            # Property 4: Required field 'content' is present and matches
            assert hasattr(retrieved_book, 'content'), "Retrieved book must have 'content' field"
            assert retrieved_book.content == content, \
                f"Content mismatch: expected {len(content)} chars, got {len(retrieved_book.content)} chars"
            
            # Property 5: Required field 'chapters' is present and is a list
            assert hasattr(retrieved_book, 'chapters'), "Retrieved book must have 'chapters' field"
            assert isinstance(retrieved_book.chapters, list), \
                f"Chapters must be a list, got {type(retrieved_book.chapters)}"
            
            # Property 6: Optional field 'author' is preserved correctly
            assert hasattr(retrieved_book, 'author'), "Retrieved book must have 'author' field"
            assert retrieved_book.author == author, \
                f"Author mismatch: expected '{author}', got '{retrieved_book.author}'"
            
            # Property 7: user_id is preserved
            assert hasattr(retrieved_book, 'user_id'), "Retrieved book must have 'user_id' field"
            assert retrieved_book.user_id == user_id, \
                f"User ID mismatch: expected '{user_id}', got '{retrieved_book.user_id}'"
            
            # Property 8: file_type is present and valid
            assert hasattr(retrieved_book, 'file_type'), "Retrieved book must have 'file_type' field"
            assert retrieved_book.file_type in [FileType.TEXT, FileType.PDF], \
                f"Invalid file type: {retrieved_book.file_type}"
            
        finally:
            Path(temp_file_path).unlink(missing_ok=True)


# Property 6: Deletion Completeness

@pytest.mark.property
@given(
    user_id=st.text(min_size=1, max_size=100),
    title=st.text(min_size=1, max_size=200),
    content=st.text(min_size=1, max_size=5000)
)
@settings(max_examples=20, deadline=None)
def test_deletion_completeness(user_id, title, content):
    """
    **Feature: question-paper-generation, Property 6: Deletion Completeness**
    
    **Validates: Requirements 2.4**
    
    For any book, after deletion, attempting to retrieve that book should fail 
    with an error, and the book should not appear in any user's book list.
    
    This property ensures that deletion is complete and irreversible, with no
    orphaned data or dangling references.
    """
    # Create a temporary BookManager for this test
    with tempfile.TemporaryDirectory() as tmpdir:
        book_manager = BookManager(storage_path=tmpdir)
        
        # Create temporary text file
        with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False, encoding='utf-8', newline='') as f:
            f.write(content)
            temp_file_path = f.name
        
        try:
            # Upload the book
            uploaded_book = book_manager.upload_book(
                user_id=user_id,
                file_path=temp_file_path,
                title=title
            )
            book_id = uploaded_book.id
            
            # Verify book exists before deletion
            retrieved_book = book_manager.get_book(book_id)
            assert retrieved_book.id == book_id, "Book should exist before deletion"
            
            # Verify book appears in user's list before deletion
            books_before = book_manager.list_books(user_id)
            book_ids_before = [b.id for b in books_before]
            assert book_id in book_ids_before, "Book should appear in user's list before deletion"
            
            # Delete the book
            deletion_result = book_manager.delete_book(book_id)
            
            # Property 1: Deletion should return True (success)
            assert deletion_result is True, "Deletion should return True for existing book"
            
            # Property 2: Attempting to retrieve deleted book should raise FileNotFoundError
            with pytest.raises(FileNotFoundError) as exc_info:
                book_manager.get_book(book_id)
            
            # Property 3: Error message should mention the book ID
            error_message = str(exc_info.value)
            assert book_id in error_message or "not found" in error_message.lower(), \
                f"Error message should be descriptive: {error_message}"
            
            # Property 4: Deleted book should not appear in user's book list
            books_after = book_manager.list_books(user_id)
            book_ids_after = [b.id for b in books_after]
            assert book_id not in book_ids_after, \
                "Deleted book should not appear in user's book list"
            
            # Property 5: Deleting the same book again should return False (not found)
            second_deletion = book_manager.delete_book(book_id)
            assert second_deletion is False, \
                "Deleting non-existent book should return False"
            
        finally:
            Path(temp_file_path).unlink(missing_ok=True)


# Hypothesis strategies for chapter generation

@st.composite
def book_with_chapters(draw):
    """
    Generate a book with detectable chapter structure.
    
    Returns a tuple of (content, expected_chapters) where:
    - content: The complete book text with chapter markers
    - expected_chapters: List of (chapter_number, title, start_pos, end_pos) tuples
    """
    # Generate 2-5 chapters
    num_chapters = draw(st.integers(min_value=2, max_value=5))
    
    chapters_info = []
    content_parts = []
    current_pos = 0
    
    for i in range(1, num_chapters + 1):
        # Generate chapter title
        title_words = draw(st.lists(
            st.text(
                min_size=3,
                max_size=10,
                alphabet=st.characters(min_codepoint=65, max_codepoint=90)  # A-Z
            ),
            min_size=1,
            max_size=3
        ))
        title = " ".join(title_words)
        
        # Create chapter header
        chapter_header = f"Chapter {i}: {title}\n\n"
        
        # Generate chapter content (multiple paragraphs)
        num_paragraphs = draw(st.integers(min_value=2, max_value=5))
        paragraphs = []
        
        for _ in range(num_paragraphs):
            # Generate paragraph with sentences
            num_sentences = draw(st.integers(min_value=2, max_value=5))
            sentences = []
            
            for _ in range(num_sentences):
                # Generate sentence with words
                num_words = draw(st.integers(min_value=5, max_value=15))
                words = [
                    draw(st.text(
                        min_size=3,
                        max_size=10,
                        alphabet=st.characters(min_codepoint=97, max_codepoint=122)  # a-z
                    ))
                    for _ in range(num_words)
                ]
                sentence = " ".join(words).capitalize() + "."
                sentences.append(sentence)
            
            paragraph = " ".join(sentences)
            paragraphs.append(paragraph)
        
        chapter_content = "\n\n".join(paragraphs)
        
        # Record chapter start position
        start_pos = current_pos
        
        # Add chapter to content
        full_chapter = chapter_header + chapter_content + "\n\n"
        content_parts.append(full_chapter)
        
        # Record chapter end position (before next chapter or end of book)
        current_pos += len(full_chapter)
        end_pos = current_pos
        
        chapters_info.append((i, title, start_pos, end_pos))
    
    # Combine all chapters into complete book content
    complete_content = "".join(content_parts)
    
    return (complete_content, chapters_info)


# Property 7: Chapter Extraction Consistency

@pytest.mark.property
@given(
    user_id=st.text(min_size=1, max_size=100),
    title=st.text(min_size=1, max_size=200),
    book_data=book_with_chapters()
)
@settings(max_examples=20, deadline=None)
def test_chapter_extraction_consistency(user_id, title, book_data):
    """
    **Feature: question-paper-generation, Property 7: Chapter Extraction Consistency**
    
    **Validates: Requirements 3.3**
    
    For any book and any selected set of chapters from that book, the extracted 
    chapter content should match the corresponding sections of the original book content.
    
    This property ensures that chapter extraction preserves content exactly,
    with no data loss, corruption, or duplication.
    """
    content, expected_chapters = book_data
    
    # Create a temporary BookManager for this test
    with tempfile.TemporaryDirectory() as tmpdir:
        book_manager = BookManager(storage_path=tmpdir)
        
        # Create temporary text file with the generated book content
        with tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False, encoding='utf-8', newline='') as f:
            f.write(content)
            temp_file_path = f.name
        
        try:
            # Upload the book
            uploaded_book = book_manager.upload_book(
                user_id=user_id,
                file_path=temp_file_path,
                title=title
            )
            book_id = uploaded_book.id
            
            # Extract chapters automatically
            extracted_chapters = book_manager.extract_chapters(book_id)
            
            # Property 1: Should extract the expected number of chapters
            assert len(extracted_chapters) == len(expected_chapters), \
                f"Expected {len(expected_chapters)} chapters, got {len(extracted_chapters)}"
            
            # Property 2: Each extracted chapter should have content
            for chapter in extracted_chapters:
                assert len(chapter.content) > 0, \
                    f"Chapter {chapter.chapter_number} has empty content"
            
            # Property 3: All content from original book should be present in chapters
            # (allowing for whitespace normalization at chapter boundaries)
            # Concatenate with separator to account for boundary whitespace
            concatenated_content = "\n\n".join(ch.content.strip() for ch in extracted_chapters)
            
            # Normalize whitespace for comparison
            normalized_original = content.strip()
            normalized_concatenated = concatenated_content.strip()
            
            # The concatenated content should contain all the meaningful content
            # We verify this by checking that all non-whitespace content is preserved
            original_words = normalized_original.split()
            concatenated_words = normalized_concatenated.split()
            
            assert concatenated_words == original_words, \
                f"Chapter content doesn't preserve all words from original. " \
                f"Original words: {len(original_words)}, " \
                f"Concatenated words: {len(concatenated_words)}"
            
            # Property 4: Each chapter's content should correspond to the expected section
            # We verify that the chapter contains the key content from its section
            for i, (expected_num, expected_title, start_pos, end_pos) in enumerate(expected_chapters):
                # Find the corresponding extracted chapter
                extracted_chapter = next(
                    (ch for ch in extracted_chapters if ch.chapter_number == expected_num),
                    None
                )
                
                assert extracted_chapter is not None, \
                    f"Chapter {expected_num} not found in extracted chapters"
                
                # Extract the expected content from original book
                expected_section = content[start_pos:end_pos]
                
                # The chapter content should contain the key elements from the expected section
                # We verify this by checking that the chapter header and content words are present
                chapter_words = extracted_chapter.content.split()
                expected_words = expected_section.split()
                
                # Most words from the expected section should be in the chapter
                # (allowing for some whitespace/formatting differences)
                matching_words = sum(1 for word in expected_words if word in chapter_words)
                match_ratio = matching_words / len(expected_words) if expected_words else 1.0
                
                assert match_ratio > 0.9, \
                    f"Chapter {expected_num} content doesn't match expected section. " \
                    f"Match ratio: {match_ratio:.2f}"
            
            # Property 5: Test selective chapter retrieval
            # Select a subset of chapters (e.g., first and last)
            if len(extracted_chapters) >= 2:
                selected_chapter_ids = [
                    extracted_chapters[0].id,
                    extracted_chapters[-1].id
                ]
                
                selected_chapters = book_manager.get_chapters(
                    book_id=book_id,
                    chapter_ids=selected_chapter_ids
                )
                
                # Should return exactly the requested chapters
                assert len(selected_chapters) == 2, \
                    f"Expected 2 selected chapters, got {len(selected_chapters)}"
                
                # Content should still match original sections
                for selected_chapter in selected_chapters:
                    original_chapter = next(
                        ch for ch in extracted_chapters 
                        if ch.id == selected_chapter.id
                    )
                    assert selected_chapter.content == original_chapter.content, \
                        f"Selected chapter {selected_chapter.id} content doesn't match original"
            
            # Property 6: Test chapter retrieval by number
            chapter_numbers = [ch.chapter_number for ch in extracted_chapters]
            if len(chapter_numbers) >= 2:
                # Select first and last chapter by number
                selected_numbers = [chapter_numbers[0], chapter_numbers[-1]]
                
                chapters_by_number = book_manager.get_chapters_by_number(
                    book_id=book_id,
                    chapter_numbers=selected_numbers
                )
                
                # Should return exactly the requested chapters
                assert len(chapters_by_number) == 2, \
                    f"Expected 2 chapters by number, got {len(chapters_by_number)}"
                
                # Chapters should be in order by chapter number
                assert chapters_by_number[0].chapter_number <= chapters_by_number[-1].chapter_number, \
                    "Chapters should be ordered by chapter number"
                
                # Content should match
                for chapter_by_num in chapters_by_number:
                    original_chapter = next(
                        ch for ch in extracted_chapters 
                        if ch.chapter_number == chapter_by_num.chapter_number
                    )
                    assert chapter_by_num.content == original_chapter.content, \
                        f"Chapter {chapter_by_num.chapter_number} content doesn't match"
            
        finally:
            Path(temp_file_path).unlink(missing_ok=True)
