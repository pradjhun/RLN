"""Unit tests for data models."""

import pytest
from datetime import datetime
from src.models import (
    FileType,
    QuestionType,
    DifficultyLevel,
    ConceptType,
    JobStatus,
    Book,
    Chapter,
    Chunk,
    ChunkTree,
    Concept,
    ConceptSet,
    Question,
    QuestionPaper,
    QuestionSection,
    GenerationParams,
    GenerationJob,
    PaperMetadata,
)


class TestEnums:
    """Test enum definitions."""
    
    def test_file_type_enum(self):
        """Test FileType enum values."""
        assert FileType.PDF == "pdf"
        assert FileType.TEXT == "text"
    
    def test_question_type_enum(self):
        """Test QuestionType enum values."""
        assert QuestionType.MULTIPLE_CHOICE == "multiple_choice"
        assert QuestionType.SHORT_ANSWER == "short_answer"
        assert QuestionType.ESSAY == "essay"
    
    def test_difficulty_level_enum(self):
        """Test DifficultyLevel enum values."""
        assert DifficultyLevel.EASY == "easy"
        assert DifficultyLevel.MEDIUM == "medium"
        assert DifficultyLevel.HARD == "hard"
    
    def test_concept_type_enum(self):
        """Test ConceptType enum values."""
        assert ConceptType.TERM == "term"
        assert ConceptType.DEFINITION == "definition"
        assert ConceptType.RELATIONSHIP == "relationship"
        assert ConceptType.PROCESS == "process"
    
    def test_job_status_enum(self):
        """Test JobStatus enum values."""
        assert JobStatus.PENDING == "pending"
        assert JobStatus.PROCESSING == "processing"
        assert JobStatus.COMPLETED == "completed"
        assert JobStatus.FAILED == "failed"
        assert JobStatus.CANCELLED == "cancelled"


class TestBookModels:
    """Test Book and Chapter models."""
    
    def test_chapter_creation(self):
        """Test creating a Chapter instance."""
        chapter = Chapter(
            id="ch1",
            book_id="book1",
            title="Introduction",
            chapter_number=1,
            content="This is the introduction."
        )
        assert chapter.id == "ch1"
        assert chapter.book_id == "book1"
        assert chapter.title == "Introduction"
        assert chapter.chapter_number == 1
        assert chapter.content == "This is the introduction."
    
    def test_book_creation(self):
        """Test creating a Book instance."""
        book = Book(
            id="book1",
            user_id="user1",
            title="Test Book",
            author="Test Author",
            file_type=FileType.TEXT,
            content="Book content here."
        )
        assert book.id == "book1"
        assert book.user_id == "user1"
        assert book.title == "Test Book"
        assert book.author == "Test Author"
        assert book.file_type == FileType.TEXT
        assert book.content == "Book content here."
        assert len(book.chapters) == 0


class TestChunkModels:
    """Test Chunk and ChunkTree models."""
    
    def test_chunk_creation(self):
        """Test creating a Chunk instance."""
        chunk = Chunk(
            id="chunk1",
            content="Sample content",
            start_position=0,
            end_position=14,
            depth=0
        )
        assert chunk.id == "chunk1"
        assert chunk.content == "Sample content"
        assert chunk.start_position == 0
        assert chunk.end_position == 14
        assert chunk.depth == 0
        assert chunk.is_leaf()
        assert chunk.size() == 14
    
    def test_chunk_with_children(self):
        """Test chunk with children is not a leaf."""
        chunk = Chunk(
            id="chunk1",
            content="Sample content",
            start_position=0,
            end_position=14,
            depth=0,
            children=["chunk2", "chunk3"]
        )
        assert not chunk.is_leaf()
    
    def test_chunk_tree_creation(self):
        """Test creating a ChunkTree instance."""
        root = Chunk(
            id="root",
            content="Root content",
            start_position=0,
            end_position=12,
            depth=0
        )
        tree = ChunkTree(
            root=root,
            chunks={"root": root},
            max_depth=0
        )
        assert tree.root.id == "root"
        assert len(tree.chunks) == 1
        assert tree.max_depth == 0
        assert len(tree.get_leaf_chunks()) == 1
    
    def test_chunk_tree_hierarchy(self):
        """Test ChunkTree hierarchical structure methods."""
        # Create a tree with parent and children
        root = Chunk(
            id="root",
            content="Root content",
            start_position=0,
            end_position=100,
            depth=0,
            children=["child1", "child2"]
        )
        
        child1 = Chunk(
            id="child1",
            content="Child 1 content",
            start_position=0,
            end_position=50,
            depth=1,
            parent_id="root",
            children=["grandchild1"]
        )
        
        child2 = Chunk(
            id="child2",
            content="Child 2 content",
            start_position=50,
            end_position=100,
            depth=1,
            parent_id="root"
        )
        
        grandchild1 = Chunk(
            id="grandchild1",
            content="Grandchild content",
            start_position=0,
            end_position=25,
            depth=2,
            parent_id="child1"
        )
        
        tree = ChunkTree(
            root=root,
            chunks={
                "root": root,
                "child1": child1,
                "child2": child2,
                "grandchild1": grandchild1
            },
            max_depth=2
        )
        
        # Test get_chunk_hierarchy (returns chunks organized by depth level)
        hierarchy = tree.get_chunk_hierarchy()
        assert 0 in hierarchy  # Depth 0 (root)
        assert 1 in hierarchy  # Depth 1 (children)
        assert 2 in hierarchy  # Depth 2 (grandchildren)
        assert len(hierarchy[0]) == 1
        assert hierarchy[0][0].id == "root"
        assert len(hierarchy[1]) == 2
        assert {c.id for c in hierarchy[1]} == {"child1", "child2"}
        assert len(hierarchy[2]) == 1
        assert hierarchy[2][0].id == "grandchild1"
        
        # Test get_chunk_parent_child_map (returns parent-child mapping)
        parent_child_map = tree.get_chunk_parent_child_map()
        assert parent_child_map["root"] == ["child1", "child2"]
        assert parent_child_map["child1"] == ["grandchild1"]
        assert parent_child_map["child2"] == []
        assert parent_child_map["grandchild1"] == []
        
        # Test get_parent_chunk
        assert tree.get_parent_chunk("child1").id == "root"
        assert tree.get_parent_chunk("grandchild1").id == "child1"
        assert tree.get_parent_chunk("root") is None
        
        # Test get_children_chunks
        root_children = tree.get_children_chunks("root")
        assert len(root_children) == 2
        assert {c.id for c in root_children} == {"child1", "child2"}
        
        child1_children = tree.get_children_chunks("child1")
        assert len(child1_children) == 1
        assert child1_children[0].id == "grandchild1"
        
        # Test get_leaf_chunks
        leaf_chunks = tree.get_leaf_chunks()
        assert len(leaf_chunks) == 2
        assert {c.id for c in leaf_chunks} == {"child2", "grandchild1"}
        
        # Test get_chunks_at_depth
        depth_0 = tree.get_chunks_at_depth(0)
        assert len(depth_0) == 1
        assert depth_0[0].id == "root"
        
        depth_1 = tree.get_chunks_at_depth(1)
        assert len(depth_1) == 2
        assert {c.id for c in depth_1} == {"child1", "child2"}
        
        depth_2 = tree.get_chunks_at_depth(2)
        assert len(depth_2) == 1
        assert depth_2[0].id == "grandchild1"
        
        # Test tree size
        assert tree.size() == 4
    
    def test_chunk_tree_edge_cases(self):
        """Test ChunkTree edge cases."""
        root = Chunk(
            id="root",
            content="Root content",
            start_position=0,
            end_position=12,
            depth=0
        )
        tree = ChunkTree(
            root=root,
            chunks={"root": root},
            max_depth=0
        )
        
        # Test get_chunk with non-existent ID
        assert tree.get_chunk("nonexistent") is None
        
        # Test get_parent_chunk with non-existent ID
        assert tree.get_parent_chunk("nonexistent") is None
        
        # Test get_children_chunks with non-existent ID
        assert tree.get_children_chunks("nonexistent") == []
        
        # Test get_chunks_at_depth with non-existent depth
        assert tree.get_chunks_at_depth(999) == []


class TestConceptModels:
    """Test Concept and ConceptSet models."""
    
    def test_concept_creation(self):
        """Test creating a Concept instance."""
        concept = Concept(
            text="Photosynthesis",
            relevance_score=0.9,
            concept_type=ConceptType.TERM,
            context="Plants convert light to energy",
            source_chunk_id="chunk1"
        )
        assert concept.text == "Photosynthesis"
        assert concept.relevance_score == 0.9
        assert concept.concept_type == ConceptType.TERM
    
    def test_concept_relevance_score_validation(self):
        """Test that relevance score must be in [0.0, 1.0]."""
        with pytest.raises(ValueError):
            Concept(
                text="Test",
                relevance_score=1.5,
                concept_type=ConceptType.TERM,
                context="Context",
                source_chunk_id="chunk1"
            )
        
        with pytest.raises(ValueError):
            Concept(
                text="Test",
                relevance_score=-0.1,
                concept_type=ConceptType.TERM,
                context="Context",
                source_chunk_id="chunk1"
            )
    
    def test_concept_set_operations(self):
        """Test ConceptSet operations."""
        concept_set = ConceptSet(chunk_id="chunk1")
        
        concept1 = Concept(
            text="Concept1",
            relevance_score=0.8,
            concept_type=ConceptType.TERM,
            context="Context1",
            source_chunk_id="chunk1"
        )
        concept2 = Concept(
            text="Concept2",
            relevance_score=0.6,
            concept_type=ConceptType.DEFINITION,
            context="Context2",
            source_chunk_id="chunk1"
        )
        
        concept_set.add_concept(concept1)
        concept_set.add_concept(concept2)
        
        assert len(concept_set.concepts) == 2
        
        top_concepts = concept_set.get_top_concepts(1)
        assert len(top_concepts) == 1
        assert top_concepts[0].text == "Concept1"
        
        terms = concept_set.filter_by_type(ConceptType.TERM)
        assert len(terms) == 1
        assert terms[0].text == "Concept1"


class TestQuestionModels:
    """Test Question and QuestionPaper models."""
    
    def test_question_creation(self):
        """Test creating a Question instance."""
        question = Question(
            id="q1",
            text="What is photosynthesis?",
            question_type=QuestionType.SHORT_ANSWER,
            difficulty=DifficultyLevel.EASY,
            answer_key="The process by which plants convert light to energy"
        )
        assert question.id == "q1"
        assert question.text == "What is photosynthesis?"
        assert question.question_type == QuestionType.SHORT_ANSWER
        assert question.difficulty == DifficultyLevel.EASY
        assert question.is_complete()
    
    def test_mcq_question(self):
        """Test multiple choice question."""
        question = Question(
            id="q1",
            text="What is the powerhouse of the cell?",
            question_type=QuestionType.MULTIPLE_CHOICE,
            difficulty=DifficultyLevel.EASY,
            options=["Nucleus", "Mitochondria", "Ribosome", "Chloroplast"],
            answer_key="Mitochondria"
        )
        assert question.is_complete()
        assert len(question.options) == 4
    
    def test_incomplete_question(self):
        """Test that incomplete questions are detected."""
        question = Question(
            id="q1",
            text="",
            question_type=QuestionType.SHORT_ANSWER,
            difficulty=DifficultyLevel.EASY
        )
        assert not question.is_complete()
    
    def test_question_paper_creation(self):
        """Test creating a QuestionPaper instance."""
        metadata = PaperMetadata(
            title="Test Paper",
            total_questions=2,
            total_points=10
        )
        
        section = QuestionSection(
            title="Section 1",
            instructions="Answer all questions"
        )
        
        paper = QuestionPaper(
            title="Test Paper",
            metadata=metadata,
            sections=[section]
        )
        
        assert paper.title == "Test Paper"
        assert len(paper.sections) == 1
        assert paper.count_questions() == 0


class TestGenerationJob:
    """Test GenerationJob model."""
    
    def test_job_creation(self):
        """Test creating a GenerationJob instance."""
        params = GenerationParams(
            difficulty_levels=[DifficultyLevel.EASY],
            question_types=[QuestionType.SHORT_ANSWER],
            total_count=5
        )
        
        job = GenerationJob(
            id="job1",
            user_id="user1",
            book_id="book1",
            chapter_ids=["ch1"],
            params=params
        )
        
        assert job.id == "job1"
        assert job.status == JobStatus.PENDING
        assert job.progress == 0.0
    
    def test_job_progress_validation(self):
        """Test that progress must be in [0.0, 1.0]."""
        params = GenerationParams(
            difficulty_levels=[DifficultyLevel.EASY],
            question_types=[QuestionType.SHORT_ANSWER],
            total_count=5
        )
        
        job = GenerationJob(
            id="job1",
            user_id="user1",
            book_id="book1",
            chapter_ids=["ch1"],
            params=params
        )
        
        with pytest.raises(ValueError):
            job.update_progress(1.5)
        
        with pytest.raises(ValueError):
            job.update_progress(-0.1)
    
    def test_job_progress_monotonicity(self):
        """Test that progress cannot decrease."""
        params = GenerationParams(
            difficulty_levels=[DifficultyLevel.EASY],
            question_types=[QuestionType.SHORT_ANSWER],
            total_count=5
        )
        
        job = GenerationJob(
            id="job1",
            user_id="user1",
            book_id="book1",
            chapter_ids=["ch1"],
            params=params
        )
        
        job.update_progress(0.5)
        assert job.progress == 0.5
        
        with pytest.raises(ValueError):
            job.update_progress(0.3)
    
    def test_job_completion(self):
        """Test marking job as completed."""
        params = GenerationParams(
            difficulty_levels=[DifficultyLevel.EASY],
            question_types=[QuestionType.SHORT_ANSWER],
            total_count=5
        )
        
        job = GenerationJob(
            id="job1",
            user_id="user1",
            book_id="book1",
            chapter_ids=["ch1"],
            params=params
        )
        
        metadata = PaperMetadata(
            title="Test Paper",
            total_questions=5,
            total_points=5
        )
        paper = QuestionPaper(title="Test Paper", metadata=metadata)
        
        job.mark_completed(paper)
        
        assert job.status == JobStatus.COMPLETED
        assert job.progress == 1.0
        assert job.result is not None
        assert job.completed_at is not None
