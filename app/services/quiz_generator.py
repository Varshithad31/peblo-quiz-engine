"""
Quiz generation service.
Uses Groq API (free) with llama3 to generate MCQ, True/False,
and Fill-in-the-blank questions from each content chunk.
"""
import json
import os
import re
from groq import Groq
from sqlalchemy.orm import Session
from app.database import ContentChunk, QuizQuestion

client = Groq(api_key=os.environ["GROQ_API_KEY"])

SYSTEM_PROMPT = """\
You are an expert educational quiz designer for K-8 students.
Given a passage of educational text, generate high-quality quiz questions.

Rules:
- Write questions appropriate for the stated grade level.
- Use clear, simple language students will understand.
- Each question must be directly answerable from the given passage.
- Vary the difficulty: include easy, medium, and hard questions.
- Return ONLY a valid JSON array — no markdown, no explanation.

JSON schema for each question:
{
  "question":     string,
  "type":         "MCQ" | "TrueFalse" | "FillBlank",
  "options":      [string] or null,
  "answer":       string,
  "difficulty":   "easy" | "medium" | "hard"
}
"""

def _build_user_prompt(chunk: ContentChunk, num_questions: int = 5) -> str:
    return (
        f"Grade level: {chunk.grade or 'unknown'}\n"
        f"Subject: {chunk.subject or 'General'}\n"
        f"Topic hint: {chunk.topic or 'N/A'}\n\n"
        f"Passage:\n{chunk.text}\n\n"
        f"Generate exactly {num_questions} questions (mix of MCQ, TrueFalse, FillBlank)."
    )

def _next_question_id(db: Session) -> str:
    count = db.query(QuizQuestion).count()
    return f"Q_{count + 1:04d}"

def _is_duplicate(question_text: str, db: Session, threshold: int = 10) -> bool:
    existing = db.query(QuizQuestion.question).all()
    q_words = set(question_text.lower().split())
    for (eq,) in existing:
        e_words = set(eq.lower().split())
        if len(q_words & e_words) >= threshold:
            return True
    return False

def _call_llm(chunk: ContentChunk, num_questions: int) -> list[dict]:
    """Call Groq API and parse the JSON response."""
    response = client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": _build_user_prompt(chunk, num_questions)}
        ],
        temperature=0.7,
    )
    raw = response.choices[0].message.content.strip()
    raw = re.sub(r"^```(?:json)?\s*", "", raw, flags=re.MULTILINE)
    raw = re.sub(r"\s*```$", "", raw, flags=re.MULTILINE)
    return json.loads(raw)

def generate_questions_for_chunk(
    chunk: ContentChunk,
    db: Session,
    num_questions: int = 5,
) -> list[QuizQuestion]:
    raw_questions = _call_llm(chunk, num_questions)
    saved: list[QuizQuestion] = []
    for raw in raw_questions:
        q_text = raw.get("question", "").strip()
        if not q_text or _is_duplicate(q_text, db):
            continue
        q = QuizQuestion(
            id=_next_question_id(db),
            chunk_id=chunk.id,
            question=q_text,
            question_type=raw.get("type", "MCQ"),
            options=raw.get("options"),
            answer=str(raw.get("answer", "")),
            difficulty=raw.get("difficulty", "medium"),
            subject=chunk.subject,
            topic=chunk.topic,
            grade=chunk.grade,
        )
        db.add(q)
        db.flush()
        saved.append(q)
    db.commit()
    return saved

def generate_questions_for_source(
    source_id: str,
    db: Session,
    num_per_chunk: int = 5,
) -> list[QuizQuestion]:
    chunks = (
        db.query(ContentChunk)
        .filter(ContentChunk.source_id == source_id)
        .order_by(ContentChunk.chunk_idx)
        .all()
    )
    all_questions: list[QuizQuestion] = []
    for chunk in chunks:
        all_questions.extend(generate_questions_for_chunk(chunk, db, num_per_chunk))
    return all_questions