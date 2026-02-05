"""Book Manager for handling book upload, storage, and retrieval."""

import os
import re
import uuid
import logging
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Tuple
import PyPDF2
import pdfplumber
from ..models.book import Book, BookMetadata, BookSummary, Chapter
from ..models.enums import FileType

# Configure logging
logger = logging.getLogger(__name__)


class BookManager:
    """Manages book upload, storage, and retrieval operations."""
    
    def __init__(
        self,
        storage_path: str = "data/books",
        use_llm_detection: bool = True,
        s3_bucket: Optional[str] = None
    ):
        """
        Initialize the BookManager.
        
        Args:
            storage_path: Directory path for storing book files and metadata (local cache)
            use_llm_detection: Whether to use LLM for chapter detection (default: True)
            s3_bucket: Optional S3 bucket name for persistent storage
        """
        self.storage_path = Path(storage_path)
        self.storage_path.mkdir(parents=True, exist_ok=True)
        self.use_llm_detection = use_llm_detection
        self.s3_bucket = s3_bucket or os.environ.get("S3_BUCKET")
        
        # Lazy-load clients only when needed
        self._bedrock_client = None
        self._s3_storage = None
        
        # Create subdirectories for organization
        self.content_path = self.storage_path / "content"
        self.metadata_path = self.storage_path / "metadata"
        self.content_path.mkdir(exist_ok=True)
        self.metadata_path.mkdir(exist_ok=True)
        
        # Sync from S3 on startup if bucket is configured
        if self.s3_bucket:
            self._sync_from_s3()
    
    @property
    def bedrock_client(self):
        """Lazy initialization of Bedrock client."""
        if self._bedrock_client is None:
            from ..utils.bedrock_client import BedrockClient
            self._bedrock_client = BedrockClient()
        return self._bedrock_client
    
    @property
    def s3_storage(self):
        """Lazy initialization of S3 storage."""
        if self._s3_storage is None and self.s3_bucket:
            from .s3_storage import S3Storage
            self._s3_storage = S3Storage(bucket_name=self.s3_bucket)
        return self._s3_storage
    
    def _sync_from_s3(self):
        """Sync books from S3 to local storage on startup."""
        if not self.s3_storage:
            return
        
        try:
            logger.info("Syncing books from S3...")
            book_ids = self.s3_storage.list_books()
            
            for book_id in book_ids:
                # Check if already exists locally
                metadata_file = self.metadata_path / f"{book_id}.json"
                if metadata_file.exists():
                    continue
                
                # Load from S3
                metadata = self.s3_storage.load_metadata(book_id)
                if not metadata:
                    continue
                
                # Determine file type
                file_type = FileType(metadata.get("file_type", "text"))
                is_pdf = file_type == FileType.PDF
                
                # Load content
                content = self.s3_storage.load_content(book_id, is_pdf)
                if not content:
                    continue
                
                # Save locally
                import json
                with open(metadata_file, 'w', encoding='utf-8') as f:
                    json.dump(metadata, f, indent=2)
                
                content_ext = ".pdf.txt" if is_pdf else ".txt"
                content_file = self.content_path / f"{book_id}{content_ext}"
                with open(content_file, 'w', encoding='utf-8', newline='') as f:
                    f.write(content)
                
                logger.info(f"Synced book from S3: {book_id}")
            
            logger.info(f"S3 sync complete: {len(book_ids)} books")
        except Exception as e:
            logger.error(f"Failed to sync from S3: {e}")
    
    def upload_book(
        self,
        user_id: str,
        file_path: str,
        title: Optional[str] = None,
        author: Optional[str] = None
    ) -> Book:
        """
        Upload a book from a text or PDF file.
        
        Args:
            user_id: ID of the user uploading the book
            file_path: Path to the text or PDF file to upload
            title: Optional title for the book (defaults to filename)
            author: Optional author name
        
        Returns:
            Book object with assigned ID and metadata
        
        Raises:
            FileNotFoundError: If the file does not exist
            ValueError: If the file type is not supported or PDF parsing fails
            IOError: If there's an error reading the file
        """
        # Validate file exists
        file_path_obj = Path(file_path)
        if not file_path_obj.exists():
            raise FileNotFoundError(f"File not found: {file_path}")
        
        # Determine file type and extract content
        file_extension = file_path_obj.suffix.lower()
        
        if file_extension in ['.txt', '.text']:
            content = self._read_text_file(file_path_obj)
            file_type = FileType.TEXT
        elif file_extension == '.pdf':
            content = self._read_pdf_file(file_path_obj)
            file_type = FileType.PDF
        else:
            raise ValueError(
                f"Unsupported file type: {file_extension}. "
                f"Supported types: .txt, .text, .pdf"
            )
        
        # Generate unique book ID
        book_id = str(uuid.uuid4())
        
        # Use filename as title if not provided
        if title is None:
            title = file_path_obj.stem
        
        # Create book object
        book = Book(
            id=book_id,
            user_id=user_id,
            title=title,
            author=author,
            upload_date=datetime.now(),
            file_type=file_type,
            content=content,
            chapters=[],  # Will be populated by extract_chapters
            metadata={}
        )
        
        # Store book content and metadata
        self._store_book(book)
        
        # Automatically extract chapters
        try:
            chapters = self.extract_chapters(book_id)
            book.chapters = chapters
        except Exception:
            # If chapter extraction fails, continue with empty chapters list
            # User can manually specify chapters later
            pass
        
        return book
    
    def _read_text_file(self, file_path: Path) -> str:
        """
        Read content from a text file.
        
        Args:
            file_path: Path to the text file
        
        Returns:
            File content as string
        
        Raises:
            IOError: If there's an error reading the file
        """
        # Read file content with newline preservation
        # Use newline='' to preserve all line endings exactly as they are
        try:
            with open(file_path, 'r', encoding='utf-8', newline='') as f:
                content = f.read()
        except UnicodeDecodeError:
            # Try with different encoding
            try:
                with open(file_path, 'r', encoding='latin-1', newline='') as f:
                    content = f.read()
            except Exception as e:
                raise IOError(f"Error reading file with encoding: {str(e)}")
        except Exception as e:
            raise IOError(f"Error reading file: {str(e)}")
        
        return content
    
    def _read_pdf_file(self, file_path: Path) -> str:
        """
        Read content from a PDF file.
        
        Tries PyPDF2 first, then falls back to pdfplumber if needed.
        
        Args:
            file_path: Path to the PDF file
        
        Returns:
            Extracted text content as string
        
        Raises:
            ValueError: If PDF parsing fails or no text could be extracted
            IOError: If there's an error reading the file
        """
        try:
            # Try PyPDF2 first (faster for simple PDFs)
            content = self._extract_with_pypdf2(file_path)
            
            # If PyPDF2 returns empty or very short content, try pdfplumber
            if not content or len(content.strip()) < 10:
                content = self._extract_with_pdfplumber(file_path)
            
            # Validate that we extracted meaningful content
            if not content or len(content.strip()) == 0:
                raise ValueError(
                    f"PDF parsing failed: No text content could be extracted from {file_path.name}. "
                    "The PDF may be empty, image-based, or corrupted."
                )
            
            return content
            
        except ValueError:
            # Re-raise ValueError as-is (these are our descriptive errors)
            raise
        except Exception as e:
            # Wrap other exceptions with descriptive message
            raise ValueError(
                f"PDF parsing failed for {file_path.name}: {str(e)}. "
                "The file may be corrupted, password-protected, or not a valid PDF."
            )
    
    def _extract_with_pypdf2(self, file_path: Path) -> str:
        """
        Extract text from PDF using PyPDF2.
        
        Args:
            file_path: Path to the PDF file
        
        Returns:
            Extracted text content
        
        Raises:
            Exception: If extraction fails
        """
        try:
            with open(file_path, 'rb') as f:
                pdf_reader = PyPDF2.PdfReader(f)
                
                # Check if PDF is encrypted
                if pdf_reader.is_encrypted:
                    raise ValueError(
                        f"PDF is password-protected: {file_path.name}. "
                        "Please provide an unencrypted version."
                    )
                
                # Extract text from all pages
                text_parts = []
                for page_num, page in enumerate(pdf_reader.pages):
                    try:
                        page_text = page.extract_text()
                        if page_text:
                            text_parts.append(page_text)
                    except Exception as e:
                        # Log page extraction error but continue
                        # Some pages might fail while others succeed
                        continue
                
                return '\n'.join(text_parts)
                
        except ValueError:
            # Re-raise our custom ValueError messages
            raise
        except Exception as e:
            # Return empty string to trigger fallback to pdfplumber
            return ""
    
    def _extract_with_pdfplumber(self, file_path: Path) -> str:
        """
        Extract text from PDF using pdfplumber (fallback method).
        
        Args:
            file_path: Path to the PDF file
        
        Returns:
            Extracted text content
        
        Raises:
            Exception: If extraction fails
        """
        try:
            with pdfplumber.open(file_path) as pdf:
                text_parts = []
                for page in pdf.pages:
                    try:
                        page_text = page.extract_text()
                        if page_text:
                            text_parts.append(page_text)
                    except Exception:
                        # Skip pages that fail to extract
                        continue
                
                return '\n'.join(text_parts)
                
        except Exception as e:
            # Return empty string if pdfplumber also fails
            return ""
    
    def _store_book(self, book: Book) -> None:
        """
        Store book content and metadata to filesystem and S3.
        
        Args:
            book: Book object to store
        """
        # Store content with newline preservation
        # Use newline='' to preserve all line endings exactly as they are
        # Use appropriate extension based on file type
        is_pdf = book.file_type == FileType.PDF
        if is_pdf:
            content_file = self.content_path / f"{book.id}.pdf.txt"
        else:
            content_file = self.content_path / f"{book.id}.txt"
        
        with open(content_file, 'w', encoding='utf-8', newline='') as f:
            f.write(book.content)
        
        # Store metadata (JSON format)
        import json
        metadata_file = self.metadata_path / f"{book.id}.json"
        
        # Create metadata dict (exclude content to save space)
        metadata = {
            "id": book.id,
            "user_id": book.user_id,
            "title": book.title,
            "author": book.author,
            "upload_date": book.upload_date.isoformat(),
            "file_type": book.file_type.value,
            "chapters": [
                {
                    "id": ch.id,
                    "book_id": ch.book_id,
                    "title": ch.title,
                    "chapter_number": ch.chapter_number,
                    "start_page": ch.start_page,
                    "end_page": ch.end_page,
                    # Chapter content stored separately if needed
                }
                for ch in book.chapters
            ],
            "metadata": book.metadata
        }
        
        with open(metadata_file, 'w', encoding='utf-8') as f:
            json.dump(metadata, f, indent=2)
        
        # Also save to S3 for persistence
        if self.s3_storage:
            try:
                self.s3_storage.save_content(book.id, book.content, is_pdf)
                self.s3_storage.save_metadata(book.id, metadata)
                logger.info(f"Book saved to S3: {book.id}")
            except Exception as e:
                logger.error(f"Failed to save book to S3: {e}")
    
    def get_book(self, book_id: str) -> Book:
        """
        Retrieve a book by its ID.
        
        Args:
            book_id: Unique identifier of the book
        
        Returns:
            Book object with complete content and metadata
        
        Raises:
            FileNotFoundError: If the book does not exist
        """
        # Load metadata
        metadata_file = self.metadata_path / f"{book_id}.json"
        if not metadata_file.exists():
            raise FileNotFoundError(f"Book not found: {book_id}")
        
        import json
        with open(metadata_file, 'r', encoding='utf-8') as f:
            metadata = json.load(f)
        
        # Load content with newline preservation
        # Use newline='' to preserve all line endings exactly as they are
        # Determine content file based on file type
        file_type = FileType(metadata["file_type"])
        if file_type == FileType.PDF:
            content_file = self.content_path / f"{book_id}.pdf.txt"
        else:
            content_file = self.content_path / f"{book_id}.txt"
        
        if not content_file.exists():
            raise FileNotFoundError(f"Book content not found: {book_id}")
        
        with open(content_file, 'r', encoding='utf-8', newline='') as f:
            content = f.read()
        
        # Reconstruct book object
        book = Book(
            id=metadata["id"],
            user_id=metadata["user_id"],
            title=metadata["title"],
            author=metadata.get("author"),
            upload_date=datetime.fromisoformat(metadata["upload_date"]),
            file_type=FileType(metadata["file_type"]),
            content=content,
            chapters=[
                Chapter(
                    id=ch["id"],
                    book_id=ch["book_id"],
                    title=ch["title"],
                    chapter_number=ch["chapter_number"],
                    start_page=ch.get("start_page"),
                    end_page=ch.get("end_page"),
                    content=""  # Content loaded separately if needed
                )
                for ch in metadata.get("chapters", [])
            ],
            metadata=metadata.get("metadata", {})
        )
        
        return book
    
    def list_books(self, user_id: str) -> List[BookSummary]:
        """
        List all books for a specific user.
        
        Args:
            user_id: ID of the user
        
        Returns:
            List of BookSummary objects for the user's books
        """
        summaries = []
        
        # Iterate through all metadata files
        import json
        for metadata_file in self.metadata_path.glob("*.json"):
            try:
                with open(metadata_file, 'r', encoding='utf-8') as f:
                    metadata = json.load(f)
                
                # Filter by user_id
                if metadata.get("user_id") == user_id:
                    summary = BookSummary(
                        id=metadata["id"],
                        user_id=metadata["user_id"],
                        title=metadata["title"],
                        author=metadata.get("author"),
                        upload_date=datetime.fromisoformat(metadata["upload_date"]),
                        file_type=FileType(metadata["file_type"]),
                        chapter_count=len(metadata.get("chapters", []))
                    )
                    summaries.append(summary)
            except Exception:
                # Skip corrupted metadata files
                continue
        
        # Sort by upload date (newest first)
        summaries.sort(key=lambda x: x.upload_date, reverse=True)
        
        return summaries
    
    def delete_book(self, book_id: str) -> bool:
        """
        Delete a book and all associated data from local storage and S3.
        
        Args:
            book_id: Unique identifier of the book to delete
        
        Returns:
            True if deletion was successful, False if book not found
        """
        metadata_file = self.metadata_path / f"{book_id}.json"
        content_file_txt = self.content_path / f"{book_id}.txt"
        content_file_pdf = self.content_path / f"{book_id}.pdf.txt"
        
        deleted = False
        
        # Delete metadata file
        if metadata_file.exists():
            metadata_file.unlink()
            deleted = True
        
        # Delete content file (try both extensions)
        if content_file_txt.exists():
            content_file_txt.unlink()
            deleted = True
        
        if content_file_pdf.exists():
            content_file_pdf.unlink()
            deleted = True
        
        # Also delete from S3
        if self.s3_storage:
            try:
                self.s3_storage.delete_book(book_id)
                logger.info(f"Book deleted from S3: {book_id}")
            except Exception as e:
                logger.error(f"Failed to delete book from S3: {e}")
        
        return deleted
    
    def extract_chapters(
        self,
        book_id: str,
        manual_chapters: Optional[List[Tuple[str, int, int]]] = None
    ) -> List[Chapter]:
        """
        Extract chapters from a book using automatic detection or manual specification.
        
        Args:
            book_id: Unique identifier of the book
            manual_chapters: Optional list of (title, start_pos, end_pos) tuples for manual chapter specification
        
        Returns:
            List of Chapter objects with content and metadata
        
        Raises:
            FileNotFoundError: If the book does not exist
        """
        # Retrieve the book
        book = self.get_book(book_id)
        
        # If manual chapters provided, use them
        if manual_chapters:
            return self._create_manual_chapters(book, manual_chapters)
        
        # Otherwise, attempt automatic chapter detection
        chapters = self._detect_chapters_automatically(book)
        
        # If no chapters detected, create a single chapter with all content
        if not chapters:
            chapters = [self._create_default_chapter(book)]
        
        # Update book with extracted chapters
        book.chapters = chapters
        self._store_book(book)
        
        return chapters
    
    def _detect_chapters_automatically(self, book: Book) -> List[Chapter]:
        """
        Automatically detect chapter boundaries using heuristics.
        
        Tries multiple detection strategies in order:
        1. LLM-based detection (most accurate, uses Amazon Nova Pro)
        2. Numbered chapters (e.g., "Chapter 1", "Chapter One")
        3. Unit/Module/Part/Lesson patterns
        4. Section headings with numbers (e.g., "1. Introduction", "1.1 Overview")
        5. All-caps headings on separate lines
        6. Page-based splitting for PDFs
        
        Args:
            book: Book object to analyze
        
        Returns:
            List of detected Chapter objects (may be empty if no chapters detected)
        """
        content = book.content
        
        # Strategy 1: LLM-based detection (most accurate)
        if self.use_llm_detection:
            chapters = self._detect_chapters_with_llm(book, content)
            if chapters:
                logger.info(f"LLM detected {len(chapters)} chapters")
                return chapters
        
        # Strategy 2: Detect numbered chapters
        chapters = self._detect_numbered_chapters(book, content)
        if chapters:
            return chapters
        
        # Strategy 3: Detect Unit/Module/Part/Lesson patterns
        chapters = self._detect_unit_module_patterns(book, content)
        if chapters:
            return chapters
        
        # Strategy 4: Detect section headings with numbers
        chapters = self._detect_section_headings(book, content)
        if chapters:
            return chapters
        
        # Strategy 5: Detect all-caps headings
        chapters = self._detect_caps_headings(book, content)
        if chapters:
            return chapters
        
        # Strategy 6: Split by page breaks (for PDFs)
        chapters = self._detect_page_breaks(book, content)
        if chapters:
            return chapters
        
        # No chapters detected
        return []
    
    def _detect_chapters_with_llm(self, book: Book, content: str) -> List[Chapter]:
        """
        Use LLM to detect chapters in the document.
        
        This is the most accurate method as it understands document structure
        semantically rather than relying on rigid regex patterns.
        
        Args:
            book: Book object
            content: Book content to analyze
        
        Returns:
            List of Chapter objects or empty list if detection fails
        """
        try:
            # Call LLM to detect chapters
            detected_chapters = self.bedrock_client.detect_chapters(content)
            
            if not detected_chapters:
                logger.info("LLM did not detect any chapters")
                return []
            
            # Find chapter positions in the content
            chapters = []
            for i, ch_info in enumerate(detected_chapters):
                title = ch_info["title"]
                number = ch_info["number"]
                snippet = ch_info.get("title_snippet", "")
                
                # Find the position of this chapter title in the content
                # Try exact match first
                start_pos = content.find(title)
                
                # If not found, try case-insensitive search
                if start_pos == -1:
                    content_lower = content.lower()
                    title_lower = title.lower()
                    start_pos = content_lower.find(title_lower)
                
                # If still not found, try partial match (first significant words)
                if start_pos == -1:
                    # Extract key words from title
                    words = title.split()[:4]  # First 4 words
                    search_pattern = r'\b' + r'\s+'.join(re.escape(w) for w in words)
                    match = re.search(search_pattern, content, re.IGNORECASE)
                    if match:
                        start_pos = match.start()
                
                if start_pos == -1:
                    logger.warning(f"Could not find position for chapter: {title}")
                    # Use estimated position based on chapter number
                    total_chapters = len(detected_chapters)
                    start_pos = int((number - 1) / total_chapters * len(content))
                
                chapters.append({
                    "number": number,
                    "title": title,
                    "start_pos": start_pos
                })
            
            # Sort by position
            chapters.sort(key=lambda x: x["start_pos"])
            
            # Create Chapter objects with content
            result = []
            for i, ch in enumerate(chapters):
                # Determine end position
                if i < len(chapters) - 1:
                    end_pos = chapters[i + 1]["start_pos"]
                else:
                    end_pos = len(content)
                
                chapter_content = content[ch["start_pos"]:end_pos].strip()
                
                chapter = Chapter(
                    id=f"{book.id}_ch{ch['number']}",
                    book_id=book.id,
                    title=ch["title"],
                    chapter_number=ch["number"],
                    start_page=None,
                    end_page=None,
                    content=chapter_content
                )
                result.append(chapter)
            
            return result
            
        except Exception as e:
            logger.warning(f"LLM chapter detection failed: {e}, falling back to regex")
            return []
    
    def _detect_unit_module_patterns(self, book: Book, content: str) -> List[Chapter]:
        """
        Detect chapters with Unit/Module/Part/Lesson/Section patterns.
        
        Patterns matched:
        - "Unit 1", "Unit 1:", "Unit 1 - Title"
        - "Module 1", "Module 1:", "Module 1 - Title"
        - "Part 1", "Part I", "Part One"
        - "Lesson 1", "Lesson 1:", "Lesson 1 - Title"
        - "Section 1", "Section 1:", "Section 1 - Title"
        - "Topic 1", "Topic 1:", "Topic 1 - Title"
        
        Args:
            book: Book object
            content: Book content to analyze
        
        Returns:
            List of Chapter objects or empty list if no matches
        """
        # Regex patterns for unit/module detection
        patterns = [
            # "Unit 1", "Unit 1:", "Unit 1 - Title", "UNIT 1"
            r'(?:^|\n)\s*(?:Unit|UNIT)\s+(\d+)(?:\s*[:\-\.]?\s*([^\n]+))?',
            # "Module 1", "Module 1:", "Module 1 - Title"
            r'(?:^|\n)\s*(?:Module|MODULE)\s+(\d+)(?:\s*[:\-\.]?\s*([^\n]+))?',
            # "Part 1", "Part I", "Part One", "PART 1"
            r'(?:^|\n)\s*(?:Part|PART)\s+(\d+|[IVX]+|One|Two|Three|Four|Five|Six|Seven|Eight|Nine|Ten)(?:\s*[:\-\.]?\s*([^\n]+))?',
            # "Lesson 1", "Lesson 1:", "Lesson 1 - Title"
            r'(?:^|\n)\s*(?:Lesson|LESSON)\s+(\d+)(?:\s*[:\-\.]?\s*([^\n]+))?',
            # "Section 1", "Section 1:", "Section 1 - Title" (but not 1.1)
            r'(?:^|\n)\s*(?:Section|SECTION)\s+(\d+)(?!\.)(?:\s*[:\-\.]?\s*([^\n]+))?',
            # "Topic 1", "Topic 1:", "Topic 1 - Title"
            r'(?:^|\n)\s*(?:Topic|TOPIC)\s+(\d+)(?:\s*[:\-\.]?\s*([^\n]+))?',
        ]
        
        # Roman numeral to number mapping
        roman_to_num = {
            'i': 1, 'ii': 2, 'iii': 3, 'iv': 4, 'v': 5,
            'vi': 6, 'vii': 7, 'viii': 8, 'ix': 9, 'x': 10
        }
        
        # Word to number mapping
        word_to_num = {
            'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5,
            'six': 6, 'seven': 7, 'eight': 8, 'nine': 9, 'ten': 10
        }
        
        all_matches = []
        pattern_type = None
        
        for pattern in patterns:
            matches = list(re.finditer(pattern, content, re.IGNORECASE | re.MULTILINE))
            if len(matches) >= 2:  # Need at least 2 matches
                for match in matches:
                    num_str = match.group(1)
                    
                    # Convert to integer
                    if num_str.lower() in roman_to_num:
                        chapter_num = roman_to_num[num_str.lower()]
                    elif num_str.lower() in word_to_num:
                        chapter_num = word_to_num[num_str.lower()]
                    else:
                        try:
                            chapter_num = int(num_str)
                        except ValueError:
                            continue
                    
                    # Extract title
                    title = match.group(2) if len(match.groups()) > 1 and match.group(2) else None
                    if title:
                        title = title.strip().strip(':').strip('-').strip()
                    
                    # Determine pattern type from the match
                    match_text = match.group(0).lower()
                    if 'unit' in match_text:
                        pattern_type = 'Unit'
                    elif 'module' in match_text:
                        pattern_type = 'Module'
                    elif 'part' in match_text:
                        pattern_type = 'Part'
                    elif 'lesson' in match_text:
                        pattern_type = 'Lesson'
                    elif 'section' in match_text:
                        pattern_type = 'Section'
                    elif 'topic' in match_text:
                        pattern_type = 'Topic'
                    else:
                        pattern_type = 'Chapter'
                    
                    if not title:
                        title = f"{pattern_type} {chapter_num}"
                    
                    all_matches.append((chapter_num, title, match.start()))
                
                if all_matches:
                    break
        
        if not all_matches:
            return []
        
        # Sort by position in text
        all_matches.sort(key=lambda x: x[2])
        
        # Validate sequential (allow more gaps for units/modules)
        chapter_nums = [m[0] for m in all_matches]
        if not self._is_sequential(chapter_nums, max_gap=3):
            return []
        
        # Create Chapter objects
        chapters = []
        for i, (chapter_num, title, start_pos) in enumerate(all_matches):
            if i < len(all_matches) - 1:
                end_pos = all_matches[i + 1][2]
            else:
                end_pos = len(content)
            
            chapter_content = content[start_pos:end_pos].strip()
            
            chapter = Chapter(
                id=f"{book.id}_{pattern_type.lower()}{chapter_num}",
                book_id=book.id,
                title=title,
                chapter_number=chapter_num,
                start_page=None,
                end_page=None,
                content=chapter_content
            )
            chapters.append(chapter)
        
        return chapters
    
    def _detect_page_breaks(self, book: Book, content: str) -> List[Chapter]:
        """
        Detect chapters based on page breaks (common in PDFs).
        
        Looks for patterns like:
        - Form feed characters
        - Multiple newlines followed by a heading
        - "Page X" markers
        
        Args:
            book: Book object
            content: Book content to analyze
        
        Returns:
            List of Chapter objects or empty list if no clear structure
        """
        # Only use this for PDFs or if content is long enough
        if book.file_type != FileType.PDF or len(content) < 5000:
            return []
        
        # Look for form feed characters or multiple newlines as page breaks
        # Then look for headings after them
        pattern = r'(?:\f|\n{3,})([A-Z][A-Za-z0-9\s\-:]{5,60})(?:\n)'
        
        matches = list(re.finditer(pattern, content))
        
        if len(matches) < 2:
            return []
        
        # Filter to keep only likely chapter headings
        valid_matches = []
        for match in matches:
            heading = match.group(1).strip()
            # Skip if it looks like a page number or footer
            if re.match(r'^(Page\s+\d+|\d+|[ivxIVX]+)$', heading):
                continue
            # Skip very short headings
            if len(heading) < 5:
                continue
            valid_matches.append((heading, match.start()))
        
        if len(valid_matches) < 2:
            return []
        
        # Create chapters
        chapters = []
        for i, (title, start_pos) in enumerate(valid_matches):
            if i < len(valid_matches) - 1:
                end_pos = valid_matches[i + 1][1]
            else:
                end_pos = len(content)
            
            chapter_content = content[start_pos:end_pos].strip()
            
            # Skip very short chapters (likely false positives)
            if len(chapter_content) < 500:
                continue
            
            chapter = Chapter(
                id=f"{book.id}_ch{len(chapters)+1}",
                book_id=book.id,
                title=title,
                chapter_number=len(chapters) + 1,
                start_page=None,
                end_page=None,
                content=chapter_content
            )
            chapters.append(chapter)
        
        return chapters if len(chapters) >= 2 else []
    
    def _detect_numbered_chapters(self, book: Book, content: str) -> List[Chapter]:
        """
        Detect chapters with explicit numbering like "Chapter 1", "Chapter One", etc.
        
        Patterns matched:
        - "Chapter 1", "Chapter 2", etc.
        - "Chapter One", "Chapter Two", etc.
        - "CHAPTER 1", "CHAPTER ONE", etc.
        - "Ch. 1", "Ch 1", etc.
        - "1. Chapter Title", "2. Chapter Title", etc.
        
        Args:
            book: Book object
            content: Book content to analyze
        
        Returns:
            List of Chapter objects or empty list if no matches
        """
        # Regex patterns for chapter detection
        patterns = [
            # "Chapter 1", "Chapter 1:", "Chapter 1 -", "Chapter 1: Title"
            r'(?:^|\n)(?:Chapter|CHAPTER|Ch\.|Ch)\s+(\d+)(?:\s*[:\-\.]?\s*([^\n]+))?',
            # "Chapter One", "Chapter Two", etc.
            r'(?:^|\n)(?:Chapter|CHAPTER)\s+(One|Two|Three|Four|Five|Six|Seven|Eight|Nine|Ten|Eleven|Twelve|Thirteen|Fourteen|Fifteen|Sixteen|Seventeen|Eighteen|Nineteen|Twenty)(?:\s*[:\-\.]?\s*([^\n]+))?',
            # "1. Title", "2. Title" at start of line (with substantial title)
            r'(?:^|\n)(\d+)\.\s+([A-Z][^\n]{10,})',
        ]
        
        # Word to number mapping
        word_to_num = {
            'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5,
            'six': 6, 'seven': 7, 'eight': 8, 'nine': 9, 'ten': 10,
            'eleven': 11, 'twelve': 12, 'thirteen': 13, 'fourteen': 14, 'fifteen': 15,
            'sixteen': 16, 'seventeen': 17, 'eighteen': 18, 'nineteen': 19, 'twenty': 20
        }
        
        all_matches = []
        
        for pattern in patterns:
            matches = list(re.finditer(pattern, content, re.IGNORECASE | re.MULTILINE))
            if matches:
                # Convert matches to (chapter_num, title, start_pos) tuples
                for match in matches:
                    chapter_num_str = match.group(1)
                    
                    # Convert word numbers to integers
                    if chapter_num_str.lower() in word_to_num:
                        chapter_num = word_to_num[chapter_num_str.lower()]
                    else:
                        try:
                            chapter_num = int(chapter_num_str)
                        except ValueError:
                            continue
                    
                    # Extract title (group 2 if exists, otherwise use default)
                    title = match.group(2) if len(match.groups()) > 1 and match.group(2) else f"Chapter {chapter_num}"
                    title = title.strip().strip(':').strip('-').strip()
                    
                    # Store match info
                    all_matches.append((chapter_num, title, match.start()))
                
                # If we found matches with this pattern, use them
                if all_matches:
                    break
        
        if not all_matches:
            return []
        
        # Sort by position in text
        all_matches.sort(key=lambda x: x[2])
        
        # Validate that chapter numbers are sequential (or close to it)
        chapter_nums = [m[0] for m in all_matches]
        if not self._is_sequential(chapter_nums):
            # Not a valid chapter sequence
            return []
        
        # Create Chapter objects
        chapters = []
        for i, (chapter_num, title, start_pos) in enumerate(all_matches):
            # Determine end position (start of next chapter or end of book)
            if i < len(all_matches) - 1:
                end_pos = all_matches[i + 1][2]
            else:
                end_pos = len(content)
            
            # Extract chapter content
            chapter_content = content[start_pos:end_pos].strip()
            
            # Create Chapter object
            chapter = Chapter(
                id=f"{book.id}_ch{chapter_num}",
                book_id=book.id,
                title=title,
                chapter_number=chapter_num,
                start_page=None,  # Page numbers not available for text content
                end_page=None,
                content=chapter_content
            )
            chapters.append(chapter)
        
        return chapters
    
    def _detect_section_headings(self, book: Book, content: str) -> List[Chapter]:
        """
        Detect chapters based on section headings like "1. Introduction", "2. Methods".
        
        Args:
            book: Book object
            content: Book content to analyze
        
        Returns:
            List of Chapter objects or empty list if no matches
        """
        # Pattern: Number followed by period and capitalized heading
        # Must be at start of line and heading must be substantial (not just a few words)
        pattern = r'(?:^|\n)(\d+)\.\s+([A-Z][A-Za-z\s]{5,50})(?:\n|$)'
        
        matches = list(re.finditer(pattern, content, re.MULTILINE))
        
        if len(matches) < 2:  # Need at least 2 sections to consider it a chapter structure
            return []
        
        # Check if numbers are sequential
        section_nums = [int(m.group(1)) for m in matches]
        if not self._is_sequential(section_nums):
            return []
        
        # Create Chapter objects
        chapters = []
        for i, match in enumerate(matches):
            section_num = int(match.group(1))
            title = match.group(2).strip()
            start_pos = match.start()
            
            # Determine end position
            if i < len(matches) - 1:
                end_pos = matches[i + 1].start()
            else:
                end_pos = len(content)
            
            # Extract chapter content
            chapter_content = content[start_pos:end_pos].strip()
            
            # Create Chapter object
            chapter = Chapter(
                id=f"{book.id}_sec{section_num}",
                book_id=book.id,
                title=title,
                chapter_number=section_num,
                start_page=None,
                end_page=None,
                content=chapter_content
            )
            chapters.append(chapter)
        
        return chapters
    
    def _detect_caps_headings(self, book: Book, content: str) -> List[Chapter]:
        """
        Detect chapters based on all-caps headings on separate lines.
        
        Args:
            book: Book object
            content: Book content to analyze
        
        Returns:
            List of Chapter objects or empty list if no matches
        """
        # Pattern: All-caps heading on its own line (at least 3 words, max 10 words)
        pattern = r'(?:^|\n)([A-Z][A-Z\s]{10,80})(?:\n|$)'
        
        matches = list(re.finditer(pattern, content, re.MULTILINE))
        
        if len(matches) < 2:  # Need at least 2 headings
            return []
        
        # Filter out matches that are too short or contain too many non-letter characters
        valid_matches = []
        for match in matches:
            heading = match.group(1).strip()
            # Must be mostly letters and spaces
            letter_ratio = sum(c.isalpha() or c.isspace() for c in heading) / len(heading)
            if letter_ratio > 0.8 and len(heading.split()) >= 2:
                valid_matches.append(match)
        
        if len(valid_matches) < 2:
            return []
        
        # Create Chapter objects
        chapters = []
        for i, match in enumerate(valid_matches):
            title = match.group(1).strip()
            start_pos = match.start()
            
            # Determine end position
            if i < len(valid_matches) - 1:
                end_pos = valid_matches[i + 1].start()
            else:
                end_pos = len(content)
            
            # Extract chapter content
            chapter_content = content[start_pos:end_pos].strip()
            
            # Create Chapter object
            chapter = Chapter(
                id=f"{book.id}_ch{i+1}",
                book_id=book.id,
                title=title.title(),  # Convert to title case for readability
                chapter_number=i + 1,
                start_page=None,
                end_page=None,
                content=chapter_content
            )
            chapters.append(chapter)
        
        return chapters
    
    def _is_sequential(self, numbers: List[int], max_gap: int = 2) -> bool:
        """
        Check if a list of numbers is roughly sequential.
        
        Allows for small gaps (e.g., missing chapters) but rejects random numbers.
        
        Args:
            numbers: List of chapter/section numbers
            max_gap: Maximum allowed gap between consecutive numbers
        
        Returns:
            True if numbers are sequential, False otherwise
        """
        if len(numbers) < 2:
            return True
        
        # Check if numbers are in ascending order
        if numbers != sorted(numbers):
            return False
        
        # Check gaps between consecutive numbers
        for i in range(len(numbers) - 1):
            gap = numbers[i + 1] - numbers[i]
            if gap < 1 or gap > max_gap:
                return False
        
        return True
    
    def _create_manual_chapters(
        self,
        book: Book,
        manual_chapters: List[Tuple[str, int, int]]
    ) -> List[Chapter]:
        """
        Create chapters from manual specification.
        
        Args:
            book: Book object
            manual_chapters: List of (title, start_pos, end_pos) tuples
        
        Returns:
            List of Chapter objects
        """
        chapters = []
        
        for i, (title, start_pos, end_pos) in enumerate(manual_chapters):
            # Validate positions
            if start_pos < 0 or end_pos > len(book.content) or start_pos >= end_pos:
                raise ValueError(
                    f"Invalid chapter positions: start={start_pos}, end={end_pos}, "
                    f"content_length={len(book.content)}"
                )
            
            # Extract chapter content
            chapter_content = book.content[start_pos:end_pos].strip()
            
            # Create Chapter object
            chapter = Chapter(
                id=f"{book.id}_manual{i+1}",
                book_id=book.id,
                title=title,
                chapter_number=i + 1,
                start_page=None,
                end_page=None,
                content=chapter_content
            )
            chapters.append(chapter)
        
        return chapters
    
    def _create_default_chapter(self, book: Book) -> Chapter:
        """
        Create a single default chapter containing all book content.
        
        Used when no chapter structure can be detected.
        
        Args:
            book: Book object
        
        Returns:
            Single Chapter object with all content
        """
        return Chapter(
            id=f"{book.id}_ch1",
            book_id=book.id,
            title=book.title,
            chapter_number=1,
            start_page=None,
            end_page=None,
            content=book.content
        )
    
    def get_chapters(
        self,
        book_id: str,
        chapter_ids: Optional[List[str]] = None
    ) -> List[Chapter]:
        """
        Get specific chapters from a book by their IDs.
        
        If chapter_ids is None, returns all chapters for the book.
        If chapter_ids is provided, returns only the specified chapters.
        
        Args:
            book_id: Unique identifier of the book
            chapter_ids: Optional list of chapter IDs to retrieve. If None, returns all chapters.
        
        Returns:
            List of Chapter objects with content
        
        Raises:
            FileNotFoundError: If the book does not exist
            ValueError: If any chapter_id is not found in the book
        """
        # Retrieve the book
        book = self.get_book(book_id)
        
        # If book has no chapters, extract them first
        if not book.chapters:
            book.chapters = self.extract_chapters(book_id)
        
        # Ensure chapters have content (they may be loaded from metadata without content)
        chapters_with_content = self._ensure_chapter_content(book)
        
        # If no specific chapters requested, return all chapters
        if chapter_ids is None:
            return chapters_with_content
        
        # Filter chapters by requested IDs
        chapter_map = {ch.id: ch for ch in chapters_with_content}
        selected_chapters = []
        
        for chapter_id in chapter_ids:
            if chapter_id not in chapter_map:
                raise ValueError(
                    f"Chapter not found: {chapter_id}. "
                    f"Available chapters: {list(chapter_map.keys())}"
                )
            selected_chapters.append(chapter_map[chapter_id])
        
        # Preserve the order from chapter_ids
        return selected_chapters
    
    def _ensure_chapter_content(self, book: Book) -> List[Chapter]:
        """
        Ensure all chapters have their content populated.
        
        If chapters were loaded from metadata without content, this method
        re-extracts them to populate the content field.
        
        Args:
            book: Book object with chapters
        
        Returns:
            List of Chapter objects with content populated
        """
        # Check if chapters already have content
        if book.chapters and all(ch.content for ch in book.chapters):
            return book.chapters
        
        # If chapters exist but don't have content, re-extract them
        if book.chapters:
            return self.extract_chapters(book.id)
        
        # No chapters at all
        return []
    
    def get_chapters_by_number(
        self,
        book_id: str,
        chapter_numbers: List[int]
    ) -> List[Chapter]:
        """
        Get specific chapters from a book by their chapter numbers.
        
        Args:
            book_id: Unique identifier of the book
            chapter_numbers: List of chapter numbers to retrieve (e.g., [1, 3, 5])
        
        Returns:
            List of Chapter objects with content, ordered by chapter number
        
        Raises:
            FileNotFoundError: If the book does not exist
            ValueError: If any chapter_number is not found in the book
        """
        # Retrieve the book
        book = self.get_book(book_id)
        
        # If book has no chapters, extract them first
        if not book.chapters:
            book.chapters = self.extract_chapters(book_id)
        
        # Ensure chapters have content
        chapters_with_content = self._ensure_chapter_content(book)
        
        # Create mapping from chapter number to chapter
        chapter_map = {ch.chapter_number: ch for ch in chapters_with_content}
        selected_chapters = []
        
        for chapter_num in chapter_numbers:
            if chapter_num not in chapter_map:
                available_nums = sorted(chapter_map.keys())
                raise ValueError(
                    f"Chapter number not found: {chapter_num}. "
                    f"Available chapter numbers: {available_nums}"
                )
            selected_chapters.append(chapter_map[chapter_num])
        
        # Sort by chapter number to maintain logical order
        selected_chapters.sort(key=lambda ch: ch.chapter_number)
        
        return selected_chapters

