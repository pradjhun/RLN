"""
Verification script for Task 2.5: Book Storage and Retrieval

This script verifies that all requirements for Task 2.5 are met:
1. Storage layer exists (filesystem or database)
2. get_book() returns complete book with all required fields
3. list_books() properly filters by user_id (user isolation)
4. delete_book() removes all associated data
5. Storage layer is robust and handles edge cases
"""

import tempfile
from pathlib import Path
from src.storage.book_manager import BookManager
from src.models.enums import FileType


def verify_storage_layer():
    """Verify that storage layer is properly implemented."""
    print("✓ Verifying storage layer implementation...")
    
    with tempfile.TemporaryDirectory() as tmpdir:
        bm = BookManager(storage_path=tmpdir)
        
        # Check that storage directories are created
        assert bm.storage_path.exists(), "Storage path should exist"
        assert bm.content_path.exists(), "Content path should exist"
        assert bm.metadata_path.exists(), "Metadata path should exist"
        
        print("  ✓ Storage layer uses filesystem with proper directory structure")
        print(f"    - Storage path: {bm.storage_path}")
        print(f"    - Content path: {bm.content_path}")
        print(f"    - Metadata path: {bm.metadata_path}")


def verify_get_book():
    """Verify that get_book() returns complete book with all required fields."""
    print("\n✓ Verifying get_book() implementation...")
    
    with tempfile.TemporaryDirectory() as tmpdir:
        bm = BookManager(storage_path=tmpdir)
        
        # Create a test file
        test_file = Path(tmpdir) / "test.txt"
        test_content = "Test book content for verification"
        test_file.write_text(test_content)
        
        # Upload book
        uploaded = bm.upload_book(
            user_id="test_user",
            file_path=str(test_file),
            title="Test Book",
            author="Test Author"
        )
        
        # Retrieve book
        retrieved = bm.get_book(uploaded.id)
        
        # Verify all required fields are present
        assert hasattr(retrieved, 'id'), "Book should have 'id' field"
        assert hasattr(retrieved, 'user_id'), "Book should have 'user_id' field"
        assert hasattr(retrieved, 'title'), "Book should have 'title' field"
        assert hasattr(retrieved, 'author'), "Book should have 'author' field"
        assert hasattr(retrieved, 'upload_date'), "Book should have 'upload_date' field"
        assert hasattr(retrieved, 'file_type'), "Book should have 'file_type' field"
        assert hasattr(retrieved, 'content'), "Book should have 'content' field"
        assert hasattr(retrieved, 'chapters'), "Book should have 'chapters' field"
        assert hasattr(retrieved, 'metadata'), "Book should have 'metadata' field"
        
        # Verify field values are correct
        assert retrieved.id == uploaded.id, "Book ID should match"
        assert retrieved.user_id == "test_user", "User ID should match"
        assert retrieved.title == "Test Book", "Title should match"
        assert retrieved.author == "Test Author", "Author should match"
        assert retrieved.content == test_content, "Content should match"
        assert retrieved.file_type == FileType.TEXT, "File type should match"
        assert isinstance(retrieved.chapters, list), "Chapters should be a list"
        assert isinstance(retrieved.metadata, dict), "Metadata should be a dict"
        
        print("  ✓ get_book() returns complete book with all required fields:")
        print(f"    - id: {retrieved.id}")
        print(f"    - user_id: {retrieved.user_id}")
        print(f"    - title: {retrieved.title}")
        print(f"    - author: {retrieved.author}")
        print(f"    - upload_date: {retrieved.upload_date}")
        print(f"    - file_type: {retrieved.file_type}")
        print(f"    - content: {len(retrieved.content)} characters")
        print(f"    - chapters: {len(retrieved.chapters)} chapters")
        print(f"    - metadata: {retrieved.metadata}")


def verify_list_books_user_isolation():
    """Verify that list_books() properly filters by user_id."""
    print("\n✓ Verifying list_books() user isolation...")
    
    with tempfile.TemporaryDirectory() as tmpdir:
        bm = BookManager(storage_path=tmpdir)
        
        # Create test files
        test_file1 = Path(tmpdir) / "test1.txt"
        test_file1.write_text("User 1 Book 1")
        test_file2 = Path(tmpdir) / "test2.txt"
        test_file2.write_text("User 1 Book 2")
        test_file3 = Path(tmpdir) / "test3.txt"
        test_file3.write_text("User 2 Book 1")
        
        # Upload books for different users
        user1_book1 = bm.upload_book("user1", str(test_file1), title="User1 Book1")
        user1_book2 = bm.upload_book("user1", str(test_file2), title="User1 Book2")
        user2_book1 = bm.upload_book("user2", str(test_file3), title="User2 Book1")
        
        # List books for user1
        user1_books = bm.list_books("user1")
        assert len(user1_books) == 2, "User1 should have 2 books"
        assert all(b.user_id == "user1" for b in user1_books), "All books should belong to user1"
        user1_ids = {b.id for b in user1_books}
        assert user1_book1.id in user1_ids, "User1's first book should be in list"
        assert user1_book2.id in user1_ids, "User1's second book should be in list"
        assert user2_book1.id not in user1_ids, "User2's book should NOT be in user1's list"
        
        # List books for user2
        user2_books = bm.list_books("user2")
        assert len(user2_books) == 1, "User2 should have 1 book"
        assert all(b.user_id == "user2" for b in user2_books), "All books should belong to user2"
        user2_ids = {b.id for b in user2_books}
        assert user2_book1.id in user2_ids, "User2's book should be in list"
        assert user1_book1.id not in user2_ids, "User1's books should NOT be in user2's list"
        assert user1_book2.id not in user2_ids, "User1's books should NOT be in user2's list"
        
        # List books for non-existent user
        user3_books = bm.list_books("user3")
        assert len(user3_books) == 0, "Non-existent user should have 0 books"
        
        print("  ✓ list_books() properly filters by user_id (user isolation verified)")
        print(f"    - User1 sees only their 2 books")
        print(f"    - User2 sees only their 1 book")
        print(f"    - User3 (non-existent) sees 0 books")


def verify_delete_book():
    """Verify that delete_book() removes all associated data."""
    print("\n✓ Verifying delete_book() implementation...")
    
    with tempfile.TemporaryDirectory() as tmpdir:
        bm = BookManager(storage_path=tmpdir)
        
        # Create test file
        test_file = Path(tmpdir) / "test.txt"
        test_file.write_text("Test content for deletion")
        
        # Upload book
        book = bm.upload_book("user1", str(test_file), title="Book to Delete")
        book_id = book.id
        
        # Verify files exist
        content_file = bm.content_path / f"{book_id}.txt"
        metadata_file = bm.metadata_path / f"{book_id}.json"
        assert content_file.exists(), "Content file should exist before deletion"
        assert metadata_file.exists(), "Metadata file should exist before deletion"
        
        # Verify book is in list
        books_before = bm.list_books("user1")
        assert len(books_before) == 1, "Should have 1 book before deletion"
        
        # Delete book
        result = bm.delete_book(book_id)
        assert result is True, "delete_book() should return True on success"
        
        # Verify files are deleted
        assert not content_file.exists(), "Content file should be deleted"
        assert not metadata_file.exists(), "Metadata file should be deleted"
        
        # Verify book is not in list
        books_after = bm.list_books("user1")
        assert len(books_after) == 0, "Should have 0 books after deletion"
        
        # Verify get_book raises error
        try:
            bm.get_book(book_id)
            assert False, "get_book() should raise FileNotFoundError for deleted book"
        except FileNotFoundError:
            pass  # Expected
        
        # Verify deleting non-existent book returns False
        result2 = bm.delete_book("nonexistent-id")
        assert result2 is False, "delete_book() should return False for non-existent book"
        
        print("  ✓ delete_book() removes all associated data:")
        print(f"    - Content file deleted")
        print(f"    - Metadata file deleted")
        print(f"    - Book removed from list_books()")
        print(f"    - get_book() raises FileNotFoundError")
        print(f"    - Returns False for non-existent books")


def verify_edge_cases():
    """Verify that storage layer handles edge cases robustly."""
    print("\n✓ Verifying edge case handling...")
    
    with tempfile.TemporaryDirectory() as tmpdir:
        bm = BookManager(storage_path=tmpdir)
        
        # Test 1: Empty content
        test_file = Path(tmpdir) / "empty.txt"
        test_file.write_text("")
        book = bm.upload_book("user1", str(test_file), title="Empty Book")
        retrieved = bm.get_book(book.id)
        assert retrieved.content == "", "Empty content should be preserved"
        print("  ✓ Handles empty content correctly")
        
        # Test 2: Special characters in content
        test_file2 = Path(tmpdir) / "special.txt"
        special_content = "Special chars: \n\t Unicode: 你好 Émoji: 😀"
        # Use newline='' to preserve exact line endings when writing test file
        with open(test_file2, 'w', encoding='utf-8', newline='') as f:
            f.write(special_content)
        book2 = bm.upload_book("user1", str(test_file2), title="Special Chars")
        retrieved2 = bm.get_book(book2.id)
        # Content should be preserved exactly as written with newline=''
        assert retrieved2.content == special_content, f"Special characters should be preserved. Expected {repr(special_content)}, got {repr(retrieved2.content)}"
        print("  ✓ Handles special characters and Unicode correctly")
        
        # Test 3: Very long title
        long_title = "A" * 500
        book3 = bm.upload_book("user1", str(test_file), title=long_title)
        retrieved3 = bm.get_book(book3.id)
        assert retrieved3.title == long_title, "Long titles should be preserved"
        print("  ✓ Handles long titles correctly")
        
        # Test 4: None author
        book4 = bm.upload_book("user1", str(test_file), title="No Author", author=None)
        retrieved4 = bm.get_book(book4.id)
        assert retrieved4.author is None, "None author should be preserved"
        print("  ✓ Handles None author correctly")
        
        # Test 5: Multiple books with same title (different IDs)
        book5 = bm.upload_book("user1", str(test_file), title="Same Title")
        book6 = bm.upload_book("user1", str(test_file), title="Same Title")
        assert book5.id != book6.id, "Books with same title should have different IDs"
        books = bm.list_books("user1")
        same_title_books = [b for b in books if b.title == "Same Title"]
        assert len(same_title_books) == 2, "Should be able to have multiple books with same title"
        print("  ✓ Handles multiple books with same title correctly")


def main():
    """Run all verification checks."""
    print("=" * 70)
    print("Task 2.5 Verification: Book Storage and Retrieval")
    print("=" * 70)
    
    try:
        verify_storage_layer()
        verify_get_book()
        verify_list_books_user_isolation()
        verify_delete_book()
        verify_edge_cases()
        
        print("\n" + "=" * 70)
        print("✓ ALL TASK 2.5 REQUIREMENTS VERIFIED SUCCESSFULLY!")
        print("=" * 70)
        print("\nSummary:")
        print("  ✓ Storage layer implemented (filesystem with content/ and metadata/)")
        print("  ✓ get_book() returns complete book with all required fields")
        print("  ✓ list_books() properly filters by user_id (user isolation)")
        print("  ✓ delete_book() removes all associated data")
        print("  ✓ Storage layer handles edge cases robustly")
        print("\nValidates Requirements: 1.5, 2.1, 2.2, 2.3, 2.4")
        
        return True
        
    except AssertionError as e:
        print(f"\n✗ VERIFICATION FAILED: {e}")
        return False
    except Exception as e:
        print(f"\n✗ UNEXPECTED ERROR: {e}")
        import traceback
        traceback.print_exc()
        return False


if __name__ == "__main__":
    success = main()
    exit(0 if success else 1)
