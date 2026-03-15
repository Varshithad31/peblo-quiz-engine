"""
POST /generate-quiz  — trigger LLM question generation for an ingested source.
GET  /quiz           — retrieve questions with optional filters.
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import Optional

from app.database import get_db, QuizQuestion, SourceDocument
from app.schemas import GenerateQuizRequest, GenerateQuizResponse, QuizQuestionOut
from app.services.quiz_generator import generate_questions_for_source

router = APIRouter()


@router.post("/generate-quiz", response_model=GenerateQuizResponse, summary="Generate quiz questions from an ingested source")
def generate_quiz(
    req: GenerateQuizRequest,
    db: Session = Depends(get_db),
):
    """
    Calls the Anthropic Claude API to generate MCQ, True/False, and
    Fill-in-the-blank questions for every chunk of the given source document.
    """
    doc = db.query(SourceDocument).get(req.source_id)
    if not doc:
        raise HTTPException(status_code=404, detail=f"Source {req.source_id!r} not found.")

    questions = generate_questions_for_source(
        source_id=req.source_id,
        db=db,
        num_per_chunk=req.num_per_chunk,
    )

    return GenerateQuizResponse(
        source_id=req.source_id,
        num_generated=len(questions),
        questions=[QuizQuestionOut.model_validate(q) for q in questions],
    )


@router.get("/quiz", response_model=list[QuizQuestionOut], summary="Retrieve quiz questions")
def get_quiz(
    topic:      Optional[str] = Query(None, description="Filter by topic (partial match)"),
    subject:    Optional[str] = Query(None, description="Filter by subject"),
    difficulty: Optional[str] = Query(None, description="Filter by difficulty: easy | medium | hard"),
    grade:      Optional[int] = Query(None, description="Filter by grade level"),
    source_id:  Optional[str] = Query(None, description="Filter by source document ID"),
    limit:      int           = Query(20, ge=1, le=100),
    offset:     int           = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    """
    Returns a filtered, paginated list of quiz questions.
    All filters are optional and combinable.
    """
    q = db.query(QuizQuestion)

    if topic:
        q = q.filter(QuizQuestion.topic.ilike(f"%{topic}%"))
    if subject:
        q = q.filter(QuizQuestion.subject.ilike(f"%{subject}%"))
    if difficulty:
        q = q.filter(QuizQuestion.difficulty == difficulty.lower())
    if grade is not None:
        q = q.filter(QuizQuestion.grade == grade)
    if source_id:
        from app.database import ContentChunk
        chunk_ids = [
            c.id for c in db.query(ContentChunk).filter_by(source_id=source_id).all()
        ]
        q = q.filter(QuizQuestion.chunk_id.in_(chunk_ids))

    questions = q.offset(offset).limit(limit).all()
    return [QuizQuestionOut.model_validate(q) for q in questions]
