"""
FastAPI REST API for Question Paper Generation System.
Production-ready API for deployment on AWS ECS/EKS/App Runner.
"""

import os
import uuid
import tempfile
import logging
import traceback
from datetime import datetime
from typing import List, Optional
from pathlib import Path

from fastapi import FastAPI, HTTPException, UploadFile, File, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

from src.storage.book_manager import BookManager
from src.application.generation_orchestrator import GenerationOrchestrator
from src.processing.question_paper_assembler import QuestionPaperAssembler
from src.models.enums import DifficultyLevel, QuestionType, OrganizationStrategy, OutputFormat
from src.models.question import GenerationParams

# Initialize FastAPI app
app = FastAPI(
    title="Question Paper Generator API",
    description="Generate question papers from educational content using AI",
    version="1.0.0"
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize services
DATA_PATH = os.environ.get("DATA_PATH", "/app/data/books")
S3_BUCKET = os.environ.get("S3_BUCKET", "question-paper-generator-books-501046919037")

# Ensure data directories exist and are writable
try:
    os.makedirs(os.path.join(DATA_PATH, "content"), exist_ok=True)
    os.makedirs(os.path.join(DATA_PATH, "metadata"), exist_ok=True)
    # Test write permissions
    test_file = os.path.join(DATA_PATH, ".write_test")
    with open(test_file, 'w') as f:
        f.write("test")
    os.remove(test_file)
    logger.info(f"Data path {DATA_PATH} is writable")
except Exception as e:
    logger.error(f"Data path {DATA_PATH} is not writable: {e}")

logger.info(f"Using S3 bucket: {S3_BUCKET}")
book_manager = BookManager(storage_path=DATA_PATH, s3_bucket=S3_BUCKET)
orchestrator = GenerationOrchestrator(book_manager=book_manager)
assembler = QuestionPaperAssembler()

# Job storage (use Redis/DynamoDB in production)
jobs = {}

# Static files directory
STATIC_DIR = Path(__file__).parent / "static"


# Request/Response Models
class BookUploadResponse(BaseModel):
    id: str
    title: str
    chapter_count: int
    chapters: List[dict]


class ChapterInfo(BaseModel):
    id: str
    title: str


class BookListItem(BaseModel):
    id: str
    title: str
    chapter_count: int


class GenerateRequest(BaseModel):
    book_id: str
    chapter_ids: List[str]
    question_count: int = Field(default=10, ge=1, le=100)
    difficulty: str = Field(default="medium")  # easy, medium, hard, mixed
    question_types: List[str] = Field(default=["multiple_choice", "short_answer"])
    organization: str = Field(default="by_difficulty")
    output_format: str = Field(default="text")  # text, json


class JobStatus(BaseModel):
    job_id: str
    status: str  # pending, processing, completed, failed
    progress: float
    result: Optional[dict] = None
    error: Optional[str] = None


# Root - serve frontend
@app.get("/")
async def root():
    """Serve the frontend application."""
    index_file = STATIC_DIR / "index.html"
    if index_file.exists():
        return FileResponse(index_file)
    from fastapi.responses import RedirectResponse
    return RedirectResponse(url="/docs")


# Health check
@app.get("/health")
async def health_check():
    return {"status": "healthy", "timestamp": datetime.utcnow().isoformat()}


# Book endpoints
@app.post("/books/upload", response_model=BookUploadResponse)
async def upload_book(
    file: UploadFile = File(...),
    title: str = None,
    user_id: str = "default"
):
    """Upload a book (PDF or TXT) for question generation."""
    if not file.filename:
        raise HTTPException(400, "No file provided")
    
    # Validate file type
    ext = Path(file.filename).suffix.lower()
    if ext not in ['.pdf', '.txt']:
        raise HTTPException(400, f"Unsupported file type: {ext}. Use .pdf or .txt")
    
    # Save to temp file
    with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as tmp:
        content = await file.read()
        tmp.write(content)
        tmp_path = tmp.name
    
    try:
        logger.info(f"Uploading book from temp file: {tmp_path}")
        logger.info(f"Storage path: {DATA_PATH}")
        logger.info(f"Storage path exists: {os.path.exists(DATA_PATH)}")
        
        book = book_manager.upload_book(
            user_id=user_id,
            file_path=tmp_path,
            title=title or Path(file.filename).stem
        )
        
        logger.info(f"Book uploaded successfully: {book.id}")
        
        return BookUploadResponse(
            id=book.id,
            title=book.title,
            chapter_count=len(book.chapters),
            chapters=[{"id": ch.id, "title": ch.title} for ch in book.chapters]
        )
    except Exception as e:
        logger.error(f"Upload failed: {str(e)}")
        logger.error(f"Traceback: {traceback.format_exc()}")
        raise HTTPException(500, f"Upload failed: {str(e)}")
    finally:
        try:
            os.unlink(tmp_path)
        except Exception as e:
            logger.warning(f"Failed to delete temp file: {e}")


@app.get("/books", response_model=List[BookListItem])
async def list_books(user_id: str = "default"):
    """List all uploaded books."""
    books = book_manager.list_books(user_id)
    return [
        BookListItem(id=b.id, title=b.title, chapter_count=b.chapter_count)
        for b in books
    ]


@app.get("/books/{book_id}")
async def get_book(book_id: str):
    """Get book details including chapters."""
    book = book_manager.get_book(book_id)
    if not book:
        raise HTTPException(404, "Book not found")
    
    return {
        "id": book.id,
        "title": book.title,
        "chapters": [{"id": ch.id, "title": ch.title} for ch in book.chapters]
    }


@app.delete("/books/{book_id}")
async def delete_book(book_id: str):
    """Delete a book."""
    try:
        book_manager.delete_book(book_id)
        return {"message": "Book deleted"}
    except Exception as e:
        raise HTTPException(500, f"Delete failed: {str(e)}")


# Generation endpoints
@app.post("/generate", response_model=JobStatus)
async def generate_questions(request: GenerateRequest, background_tasks: BackgroundTasks):
    """Start async question paper generation."""
    job_id = str(uuid.uuid4())
    
    jobs[job_id] = {
        "status": "pending",
        "progress": 0.0,
        "result": None,
        "error": None
    }
    
    background_tasks.add_task(run_generation, job_id, request)
    
    return JobStatus(job_id=job_id, status="pending", progress=0.0)


@app.get("/generate/{job_id}", response_model=JobStatus)
async def get_job_status(job_id: str):
    """Get generation job status."""
    if job_id not in jobs:
        raise HTTPException(404, "Job not found")
    
    job = jobs[job_id]
    return JobStatus(
        job_id=job_id,
        status=job["status"],
        progress=job["progress"],
        result=job["result"],
        error=job["error"]
    )


@app.post("/generate/sync")
async def generate_questions_sync(request: GenerateRequest):
    """Synchronous question paper generation (for smaller requests)."""
    try:
        # Map parameters
        diff_map = {
            "easy": [DifficultyLevel.EASY],
            "medium": [DifficultyLevel.MEDIUM],
            "hard": [DifficultyLevel.HARD],
            "mixed": [DifficultyLevel.EASY, DifficultyLevel.MEDIUM, DifficultyLevel.HARD]
        }
        
        type_map = {
            "multiple_choice": QuestionType.MULTIPLE_CHOICE,
            "short_answer": QuestionType.SHORT_ANSWER,
            "essay": QuestionType.ESSAY
        }
        
        org_map = {
            "by_difficulty": OrganizationStrategy.BY_DIFFICULTY,
            "by_type": OrganizationStrategy.BY_TYPE,
            "by_topic": OrganizationStrategy.BY_TOPIC
        }
        
        params = GenerationParams(
            difficulty_levels=diff_map.get(request.difficulty, [DifficultyLevel.MEDIUM]),
            question_types=[type_map[t] for t in request.question_types if t in type_map],
            total_count=request.question_count,
            organization_strategy=org_map.get(request.organization, OrganizationStrategy.BY_DIFFICULTY)
        )
        
        paper = orchestrator.generate_question_paper(
            book_id=request.book_id,
            chapter_ids=request.chapter_ids,
            params=params
        )
        
        # Format output
        fmt = OutputFormat.JSON if request.output_format == "json" else OutputFormat.TEXT
        formatted = assembler.format_output(paper, fmt)
        
        return {
            "success": True,
            "total_questions": paper.metadata.total_questions,
            "total_points": paper.metadata.total_points,
            "content": formatted
        }
        
    except Exception as e:
        raise HTTPException(500, f"Generation failed: {str(e)}")


# Background task for async generation
def run_generation(job_id: str, request: GenerateRequest):
    """Run generation in background."""
    try:
        jobs[job_id]["status"] = "processing"
        
        def update_progress(progress: float):
            jobs[job_id]["progress"] = progress
        
        # Map parameters
        diff_map = {
            "easy": [DifficultyLevel.EASY],
            "medium": [DifficultyLevel.MEDIUM],
            "hard": [DifficultyLevel.HARD],
            "mixed": [DifficultyLevel.EASY, DifficultyLevel.MEDIUM, DifficultyLevel.HARD]
        }
        
        type_map = {
            "multiple_choice": QuestionType.MULTIPLE_CHOICE,
            "short_answer": QuestionType.SHORT_ANSWER,
            "essay": QuestionType.ESSAY
        }
        
        org_map = {
            "by_difficulty": OrganizationStrategy.BY_DIFFICULTY,
            "by_type": OrganizationStrategy.BY_TYPE,
            "by_topic": OrganizationStrategy.BY_TOPIC
        }
        
        params = GenerationParams(
            difficulty_levels=diff_map.get(request.difficulty, [DifficultyLevel.MEDIUM]),
            question_types=[type_map[t] for t in request.question_types if t in type_map],
            total_count=request.question_count,
            organization_strategy=org_map.get(request.organization, OrganizationStrategy.BY_DIFFICULTY)
        )
        
        paper = orchestrator.generate_question_paper(
            book_id=request.book_id,
            chapter_ids=request.chapter_ids,
            params=params,
            progress_callback=update_progress
        )
        
        # Format output
        fmt = OutputFormat.JSON if request.output_format == "json" else OutputFormat.TEXT
        formatted = assembler.format_output(paper, fmt)
        
        jobs[job_id]["status"] = "completed"
        jobs[job_id]["progress"] = 1.0
        jobs[job_id]["result"] = {
            "total_questions": paper.metadata.total_questions,
            "total_points": paper.metadata.total_points,
            "content": formatted
        }
        
    except Exception as e:
        jobs[job_id]["status"] = "failed"
        jobs[job_id]["error"] = str(e)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
