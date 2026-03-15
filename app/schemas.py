"""Pydantic request/response schemas."""
from __future__ import annotations
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field


# ── Ingestion ─────────────────────────────────────────────────────────────────

class ChunkOut(BaseModel):
    id:        str
    source_id: str
    grade:     Optional[int]
    subject:   Optional[str]
    topic:     Optional[str]
    text:      str

    class Config:
        from_attributes = True


class SourceDocOut(BaseModel):
    id:         str
    filename:   str
    grade:      Optional[int]
    subject:    Optional[str]
    created_at: datetime
    chunks:     list[ChunkOut] = []

    class Config:
        from_attributes = True


class IngestResponse(BaseModel):
    source_id:   str
    filename:    str
    grade:       Optional[int]
    subject:     Optional[str]
    num_chunks:  int
    chunks:      list[ChunkOut]


# ── Quiz ──────────────────────────────────────────────────────────────────────

class GenerateQuizRequest(BaseModel):
    source_id:      str
    num_per_chunk:  int = Field(default=5, ge=1, le=10)


class QuizQuestionOut(BaseModel):
    id:             str
    question:       str
    question_type:  str
    options:        Optional[list[str]]
    answer:         str
    difficulty:     str
    subject:        Optional[str]
    topic:          Optional[str]
    grade:          Optional[int]
    source_chunk_id: str = Field(alias="chunk_id")

    class Config:
        from_attributes = True
        populate_by_name = True


class GenerateQuizResponse(BaseModel):
    source_id:     str
    num_generated: int
    questions:     list[QuizQuestionOut]


# ── Answers ───────────────────────────────────────────────────────────────────

class SubmitAnswerRequest(BaseModel):
    student_id:      str
    question_id:     str
    selected_answer: str


class SubmitAnswerResponse(BaseModel):
    student_id:      str
    question_id:     str
    selected_answer: str
    correct_answer:  str
    is_correct:      bool
    next_difficulty: str
    correct_streak:  int
    accuracy_pct:    float
    total_answered:  int


class StudentProfileOut(BaseModel):
    subject:        str
    difficulty:     str
    correct_streak: int
    total_answered: int
    accuracy_pct:   float
