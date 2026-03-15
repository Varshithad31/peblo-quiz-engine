"""
POST /submit-answer   — student submits an answer; triggers adaptive difficulty update.
GET  /student-profile — view a student's current difficulty levels and stats.
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas import SubmitAnswerRequest, SubmitAnswerResponse, StudentProfileOut
from app.services.adaptive import record_answer, get_student_profile

router = APIRouter()


@router.post(
    "/submit-answer",
    response_model=SubmitAnswerResponse,
    summary="Submit a student answer and get adaptive feedback",
)
def submit_answer(
    req: SubmitAnswerRequest,
    db: Session = Depends(get_db),
):
    """
    Records the student's answer, marks it correct/incorrect, and adjusts
    their difficulty level for the question's subject using the adaptive engine.

    Adaptive rules:
    - 3 consecutive correct answers → upgrade difficulty (easy→medium or medium→hard)
    - Any incorrect answer         → downgrade difficulty (hard→medium or medium→easy)
    """
    try:
        result = record_answer(
            student_id=req.student_id,
            question_id=req.question_id,
            selected_answer=req.selected_answer,
            db=db,
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

    return SubmitAnswerResponse(**result)


@router.get(
    "/student-profile/{student_id}",
    response_model=list[StudentProfileOut],
    summary="Get a student's adaptive profile",
)
def student_profile(
    student_id: str,
    db: Session = Depends(get_db),
):
    """
    Returns the student's current difficulty level, accuracy, and streak
    for every subject they have answered questions in.
    """
    profiles = get_student_profile(student_id=student_id, db=db)
    if not profiles:
        raise HTTPException(status_code=404, detail=f"No data found for student {student_id!r}.")
    return profiles
