"""
Question Paper Generation System - Web UI
A Streamlit-based interface for generating question papers from educational content.
"""

import streamlit as st
import tempfile
import os
from pathlib import Path

from src.storage.book_manager import BookManager
from src.application.generation_orchestrator import GenerationOrchestrator
from src.models.enums import DifficultyLevel, QuestionType, OutputFormat, OrganizationStrategy
from src.models.question import GenerationParams

# Page config
st.set_page_config(
    page_title="Question Paper Generator",
    page_icon="📝",
    layout="wide"
)

# Constants - use same user_id as CLI for consistency
USER_ID = "testuser"

# Initialize session state
if 'book_manager' not in st.session_state:
    st.session_state.book_manager = BookManager(storage_path="data/books")
if 'orchestrator' not in st.session_state:
    st.session_state.orchestrator = GenerationOrchestrator(
        book_manager=st.session_state.book_manager
    )
if 'generated_paper' not in st.session_state:
    st.session_state.generated_paper = None

# Title
st.title("📝 Question Paper Generator")
st.markdown("Generate question papers from educational content using AI")

# Sidebar for book management
with st.sidebar:
    st.header("📚 Book Management")
    
    # Upload new book
    st.subheader("Upload New Book")
    uploaded_file = st.file_uploader(
        "Choose a file (PDF or TXT)",
        type=['pdf', 'txt'],
        help="Upload educational content to generate questions from"
    )
    
    book_title = st.text_input("Book Title", placeholder="Enter a title for the book")
    
    if st.button("Upload Book", type="primary", disabled=not uploaded_file or not book_title):
        if uploaded_file and book_title:
            with st.spinner("Uploading and processing book..."):
                # Save uploaded file temporarily
                suffix = '.pdf' if uploaded_file.type == 'application/pdf' else '.txt'
                with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
                    tmp.write(uploaded_file.getvalue())
                    tmp_path = tmp.name
                
                try:
                    book = st.session_state.book_manager.upload_book(
                        user_id=USER_ID,
                        file_path=tmp_path,
                        title=book_title
                    )
                    st.success(f"✅ Uploaded '{book.title}' with {len(book.chapters)} chapters")
                except Exception as e:
                    st.error(f"❌ Upload failed: {str(e)}")
                finally:
                    os.unlink(tmp_path)
    
    st.divider()
    
    # List existing books
    st.subheader("Available Books")
    books = st.session_state.book_manager.list_books(USER_ID)
    
    if not books:
        st.info("No books uploaded yet")
    else:
        for book in books:
            with st.expander(f"📖 {book.title}"):
                st.write(f"**ID:** `{book.id[:8]}...`")
                st.write(f"**Chapters:** {book.chapter_count}")
                if st.button("🗑️ Delete", key=f"del_{book.id}"):
                    st.session_state.book_manager.delete_book(book.id)
                    st.rerun()

# Main content area
col1, col2 = st.columns([1, 1])

with col1:
    st.header("⚙️ Generation Settings")
    
    # Book selection
    books = st.session_state.book_manager.list_books(USER_ID)
    book_options = {f"{b.title} ({b.chapter_count} chapters)": b.id for b in books}
    
    if not book_options:
        st.warning("Please upload a book first using the sidebar")
        selected_book_id = None
        selected_chapter_ids = []
    else:
        selected_book = st.selectbox(
            "Select Book",
            options=list(book_options.keys()),
            help="Choose the book to generate questions from"
        )
        selected_book_id = book_options.get(selected_book)
        
        # Chapter selection
        if selected_book_id:
            book = st.session_state.book_manager.get_book(selected_book_id)
            if book and book.chapters:
                st.write("**Select Chapters**")
                chapter_options = {ch.title: ch.id for ch in book.chapters}
                
                # Select all checkbox
                select_all = st.checkbox("Select All Chapters", value=True)
                
                if select_all:
                    selected_chapters = list(chapter_options.keys())
                else:
                    selected_chapters = st.multiselect(
                        "Choose chapters to include",
                        options=list(chapter_options.keys()),
                        default=list(chapter_options.keys()),
                        help="Select specific chapters to generate questions from"
                    )
                
                selected_chapter_ids = [chapter_options[ch] for ch in selected_chapters]
                
                if selected_chapters:
                    st.caption(f"📚 {len(selected_chapters)} chapter(s) selected")
            else:
                selected_chapter_ids = []
                st.warning("No chapters found in this book")
        else:
            selected_chapter_ids = []
    
    # Question count
    question_count = st.slider(
        "Number of Questions",
        min_value=5,
        max_value=50,
        value=10,
        step=5,
        help="How many questions to generate"
    )
    
    # Difficulty
    difficulty = st.selectbox(
        "Difficulty Level",
        options=["Easy", "Medium", "Hard", "Mixed"],
        index=1,
        help="Select the difficulty level for questions"
    )
    
    # Question types
    st.write("**Question Types**")
    include_mc = st.checkbox("Multiple Choice", value=True)
    include_sa = st.checkbox("Short Answer", value=True)
    include_essay = st.checkbox("Essay", value=False)
    
    question_types = []
    if include_mc:
        question_types.append(QuestionType.MULTIPLE_CHOICE)
    if include_sa:
        question_types.append(QuestionType.SHORT_ANSWER)
    if include_essay:
        question_types.append(QuestionType.ESSAY)
    
    # Organization
    organization = st.selectbox(
        "Organize Questions By",
        options=["Difficulty", "Type", "Topic"],
        help="How to organize questions in the paper"
    )
    
    org_map = {
        "Difficulty": OrganizationStrategy.BY_DIFFICULTY,
        "Type": OrganizationStrategy.BY_TYPE,
        "Topic": OrganizationStrategy.BY_TOPIC
    }
    
    # Include answer key
    include_answers = st.checkbox("Include Answer Key", value=True)
    
    # Generate button
    st.divider()
    
    generate_disabled = not selected_book_id or not question_types or not selected_chapter_ids
    if st.button("🚀 Generate Question Paper", type="primary", disabled=generate_disabled, use_container_width=True):
        if not question_types:
            st.error("Please select at least one question type")
        elif not selected_chapter_ids:
            st.error("Please select at least one chapter")
        else:
            # Map difficulty
            diff_map = {
                "Easy": DifficultyLevel.EASY,
                "Medium": DifficultyLevel.MEDIUM,
                "Hard": DifficultyLevel.HARD,
                "Mixed": None
            }
            
            params = GenerationParams(
                difficulty_levels=[diff_map.get(difficulty)] if diff_map.get(difficulty) else [DifficultyLevel.EASY, DifficultyLevel.MEDIUM, DifficultyLevel.HARD],
                question_types=question_types,
                total_count=question_count,
                organization_strategy=org_map.get(organization, OrganizationStrategy.BY_DIFFICULTY)
            )
            
            progress_bar = st.progress(0, text="Starting generation...")
            
            def update_progress(progress: float, message: str = ""):
                progress_bar.progress(progress, text=message if message else f"Processing... {int(progress*100)}%")
            
            try:
                paper = st.session_state.orchestrator.generate_question_paper(
                    book_id=selected_book_id,
                    chapter_ids=selected_chapter_ids,  # Pass chapters separately
                    params=params,
                    progress_callback=update_progress
                )
                st.session_state.generated_paper = paper
                progress_bar.progress(1.0, text="✅ Generation complete!")
                st.success(f"Generated {paper.metadata.total_questions} questions!")
            except Exception as e:
                progress_bar.empty()
                st.error(f"❌ Generation failed: {str(e)}")

with col2:
    st.header("📄 Generated Question Paper")
    
    if st.session_state.generated_paper:
        paper = st.session_state.generated_paper
        
        # Paper stats
        col_a, col_b, col_c = st.columns(3)
        col_a.metric("Questions", paper.metadata.total_questions)
        col_b.metric("Total Points", paper.metadata.total_points)
        col_c.metric("Sections", len(paper.sections))
        
        # Format selection
        output_format = st.selectbox(
            "Output Format",
            options=["Text", "JSON"],
            help="Choose the output format"
        )
        
        format_map = {
            "Text": OutputFormat.TEXT,
            "JSON": OutputFormat.JSON
        }
        
        # Display paper
        from src.processing.question_paper_assembler import QuestionPaperAssembler
        assembler = QuestionPaperAssembler()
        
        formatted = assembler.format_output(paper, format_map.get(output_format, OutputFormat.TEXT))
        
        st.text_area(
            "Question Paper",
            value=formatted,
            height=500,
            help="Copy or download the generated question paper"
        )
        
        # Download button
        st.download_button(
            label="📥 Download Question Paper",
            data=formatted,
            file_name=f"question_paper.{'txt' if output_format == 'Text' else 'json'}",
            mime="text/plain" if output_format == "Text" else "application/json",
            use_container_width=True
        )
    else:
        st.info("👈 Configure settings and click 'Generate Question Paper' to create a question paper")
        
        # Show sample
        st.markdown("""
        ### How it works:
        1. **Upload** a book (PDF or text file) using the sidebar
        2. **Configure** generation settings (difficulty, question types, etc.)
        3. **Generate** questions using AI (Amazon Nova Pro)
        4. **Download** the formatted question paper
        
        The system uses recursive language model techniques to:
        - Extract key concepts from your content
        - Generate contextually relevant questions
        - Create appropriate answer keys
        """)

# Footer
st.divider()
st.markdown(
    "<div style='text-align: center; color: gray;'>"
    "Question Paper Generation System | Powered by AWS Bedrock (Amazon Nova Pro)"
    "</div>",
    unsafe_allow_html=True
)
