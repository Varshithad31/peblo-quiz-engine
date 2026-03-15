"""
Database configuration and table definitions.
Uses SQLite via SQLAlchemy for portability; swap DATABASE_URL for Postgres in production.
"""
import os
from sqlalchemy import (
    create_engine, Column, String, Text, Integer, Float,
    DateTime, ForeignKey, Boolean, JSON
)
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, relationship
from datetime import datetime

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./peblo.db")

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {},
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


# ── Models ────────────────────────────────────────────────────────────────────

class SourceDocument(Base):
    """Tracks each ingested PDF file."""
    __tablename__ = "source_documents"

    id         = Column(String, primary_key=True)          # e.g. SRC_001
    filename   = Column(String, nullable=False)
    grade      = Column(Integer, nullable=True)
    subject    = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    chunks     = relationship("ContentChunk", back_populates="source", cascade="all, delete-orphan")


class ContentChunk(Base):
    """A logical segment of text extracted from a source document."""
    __tablename__ = "content_chunks"

    id        = Column(String, primary_key=True)           # e.g. SRC_001_CH_01
    source_id = Column(String, ForeignKey("source_documents.id"), nullable=False)
    grade     = Column(Integer, nullable=True)
    subject   = Column(String, nullable=True)
    topic     = Column(String, nullable=True)
    text      = Column(Text, nullable=False)
    chunk_idx = Column(Integer, nullable=False)

    source    = relationship("SourceDocument", back_populates="chunks")
    questions = relationship("QuizQuestion", back_populates="chunk", cascade="all, delete-orphan")


class QuizQuestion(Base):
    """A generated quiz question, fully traceable to its source chunk."""
    __tablename__ = "quiz_questions"

    id              = Column(String, primary_key=True)      # e.g. Q_001
    chunk_id        = Column(String, ForeignKey("content_chunks.id"), nullable=False)
    question        = Column(Text, nullable=False)
    question_type   = Column(String, nullable=False)        # MCQ | TrueFalse | FillBlank
    options         = Column(JSON, nullable=True)           # list[str] for MCQ
    answer          = Column(String, nullable=False)
    difficulty      = Column(String, default="medium")      # easy | medium | hard
    subject         = Column(String, nullable=True)
    topic           = Column(String, nullable=True)
    grade           = Column(Integer, nullable=True)
    created_at      = Column(DateTime, default=datetime.utcnow)

    chunk           = relationship("ContentChunk", back_populates="questions")
    student_answers = relationship("StudentAnswer", back_populates="question")


class StudentAnswer(Base):
    """Records a student's response to a question and adjusts difficulty."""
    __tablename__ = "student_answers"

    id              = Column(Integer, primary_key=True, autoincrement=True)
    student_id      = Column(String, nullable=False)
    question_id     = Column(String, ForeignKey("quiz_questions.id"), nullable=False)
    selected_answer = Column(String, nullable=False)
    is_correct      = Column(Boolean, nullable=False)
    answered_at     = Column(DateTime, default=datetime.utcnow)

    question        = relationship("QuizQuestion", back_populates="student_answers")


class StudentProfile(Base):
    """Tracks rolling difficulty level per student per subject."""
    __tablename__ = "student_profiles"

    id              = Column(Integer, primary_key=True, autoincrement=True)
    student_id      = Column(String, nullable=False)
    subject         = Column(String, nullable=False)
    difficulty      = Column(String, default="easy")   # easy | medium | hard
    correct_streak  = Column(Integer, default=0)
    total_answered  = Column(Integer, default=0)
    total_correct   = Column(Integer, default=0)
    updated_at      = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


def init_db():
    Base.metadata.create_all(bind=engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
