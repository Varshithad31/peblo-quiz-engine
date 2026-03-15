"""
Adaptive difficulty engine.

Algorithm:
  - Maintains a per-student, per-subject difficulty level: easy → medium → hard.
  - Tracks a correct-answer streak.
  - Rules:
      correct  & streak >= UPGRADE_AFTER  → upgrade difficulty (if not already hard)
      incorrect                           → downgrade difficulty (if not already easy)
                                            + reset streak to 0
  - Returns the recommended next difficulty for this student/subject.
"""
from datetime import datetime
from sqlalchemy.orm import Session

from app.database import StudentProfile, StudentAnswer, QuizQuestion

LEVELS      = ["easy", "medium", "hard"]
UPGRADE_AFTER = 3   # consecutive correct answers needed to go up a level


def _get_or_create_profile(student_id: str, subject: str, db: Session) -> StudentProfile:
    profile = (
        db.query(StudentProfile)
        .filter_by(student_id=student_id, subject=subject)
        .first()
    )
    if not profile:
        profile = StudentProfile(
            student_id=student_id,
            subject=subject,
            difficulty="easy",
            correct_streak=0,
            total_answered=0,
            total_correct=0,
        )
        db.add(profile)
        db.flush()
    return profile


def record_answer(
    student_id: str,
    question_id: str,
    selected_answer: str,
    db: Session,
) -> dict:
    """
    Persist the student's answer, evaluate correctness, update their adaptive
    profile, and return a result dict.
    """
    question: QuizQuestion | None = db.query(QuizQuestion).get(question_id)
    if not question:
        raise ValueError(f"Question {question_id!r} not found.")

    is_correct = selected_answer.strip().lower() == question.answer.strip().lower()
    subject    = question.subject or "general"

    # Persist answer record
    answer_rec = StudentAnswer(
        student_id=student_id,
        question_id=question_id,
        selected_answer=selected_answer,
        is_correct=is_correct,
    )
    db.add(answer_rec)

    # Update adaptive profile
    profile = _get_or_create_profile(student_id, subject, db)
    profile.total_answered += 1
    current_level = LEVELS.index(profile.difficulty)

    if is_correct:
        profile.total_correct  += 1
        profile.correct_streak += 1
        if profile.correct_streak >= UPGRADE_AFTER and current_level < len(LEVELS) - 1:
            profile.difficulty     = LEVELS[current_level + 1]
            profile.correct_streak = 0
    else:
        profile.correct_streak = 0
        if current_level > 0:
            profile.difficulty = LEVELS[current_level - 1]

    profile.updated_at = datetime.utcnow()
    db.commit()

    accuracy = round(profile.total_correct / profile.total_answered * 100, 1)

    return {
        "student_id":         student_id,
        "question_id":        question_id,
        "selected_answer":    selected_answer,
        "correct_answer":     question.answer,
        "is_correct":         is_correct,
        "next_difficulty":    profile.difficulty,
        "correct_streak":     profile.correct_streak,
        "accuracy_pct":       accuracy,
        "total_answered":     profile.total_answered,
    }


def get_student_profile(student_id: str, db: Session) -> list[dict]:
    """Return all subject profiles for a student."""
    profiles = (
        db.query(StudentProfile)
        .filter_by(student_id=student_id)
        .all()
    )
    return [
        {
            "subject":        p.subject,
            "difficulty":     p.difficulty,
            "correct_streak": p.correct_streak,
            "total_answered": p.total_answered,
            "accuracy_pct":   round(p.total_correct / p.total_answered * 100, 1)
                              if p.total_answered else 0,
        }
        for p in profiles
    ]
