"""
Content ingestion service.
Handles both real PDFs (via pdfplumber) and text-based files.
"""
import re
from pathlib import Path
from typing import Optional
from sqlalchemy.orm import Session
from app.database import SourceDocument, ContentChunk

SUBJECT_KEYWORDS = {
    "math":    ["math", "number", "shape", "count", "addition", "subtract", "multiply", "geometry"],
    "science": ["plant", "animal", "science", "biology", "photosynthesis", "ecosystem", "cell"],
    "english": ["grammar", "vocabulary", "noun", "verb", "sentence", "adjective", "spelling"],
}

GRADE_PATTERN = re.compile(r"grade\s*(\d+)", re.IGNORECASE)


def detect_grade(text: str, filename: str) -> Optional[int]:
    for source in (filename, text[:500]):
        m = GRADE_PATTERN.search(source)
        if m:
            return int(m.group(1))
    return None


def detect_subject(text: str, filename: str) -> Optional[str]:
    combined = (filename + " " + text[:1000]).lower()
    for subject, keywords in SUBJECT_KEYWORDS.items():
        if any(kw in combined for kw in keywords):
            return subject.capitalize()
    return None


def detect_topic(text: str) -> Optional[str]:
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    for line in lines[:10]:
        if 3 < len(line) < 60 and not line.endswith("."):
            return line.title()
    return None


def clean_text(raw: str) -> str:
    text = re.sub(r"\f", "\n", raw)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r"(?m)^\s*\d+\s*$", "", text)
    text = re.sub(r"[^\x20-\x7E\n]", "", text)
    return text.strip()


def chunk_text(text: str, max_chars: int = 800) -> list[str]:
    paragraphs = [p.strip() for p in re.split(r"\n{2,}", text) if p.strip()]
    chunks: list[str] = []
    current = ""

    for para in paragraphs:
        if len(current) + len(para) + 2 <= max_chars:
            current = (current + "\n\n" + para).strip() if current else para
        else:
            if current:
                chunks.append(current)
            if len(para) > max_chars:
                sentences = re.split(r"(?<=[.!?])\s+", para)
                buf = ""
                for sent in sentences:
                    if len(buf) + len(sent) + 1 <= max_chars:
                        buf = (buf + " " + sent).strip() if buf else sent
                    else:
                        if buf:
                            chunks.append(buf)
                        buf = sent
                current = buf
            else:
                current = para

    if current:
        chunks.append(current)

    return [c for c in chunks if len(c) > 40]


def extract_text(path: Path) -> str:
    """Try pdfplumber first, fall back to plain text reading."""
    try:
        import pdfplumber
        raw_pages = []
        with pdfplumber.open(path) as pdf:
            for page in pdf.pages:
                raw_pages.append(page.extract_text() or "")
        text = clean_text("\n\n".join(raw_pages))
        if text:
            return text
    except Exception:
        pass

    # Fallback: read as plain text
    try:
        return clean_text(path.read_text(encoding="utf-8", errors="ignore"))
    except Exception as e:
        raise ValueError(f"Could not read file: {e}")


def next_source_id(db: Session) -> str:
    count = db.query(SourceDocument).count()
    return f"SRC_{count + 1:03d}"


def ingest_pdf(file_path, db: Session) -> SourceDocument:
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"File not found: {file_path}")

    full_text = extract_text(path)
    if not full_text:
        raise ValueError("No readable text found in file.")

    filename_stem = path.stem
    grade   = detect_grade(full_text, filename_stem)
    subject = detect_subject(full_text, filename_stem)

    src_id = next_source_id(db)
    doc = SourceDocument(id=src_id, filename=path.name, grade=grade, subject=subject)
    db.add(doc)

    chunks = chunk_text(full_text)
    for idx, chunk_text_str in enumerate(chunks, start=1):
        topic = detect_topic(chunk_text_str)
        chunk = ContentChunk(
            id=f"{src_id}_CH_{idx:02d}",
            source_id=src_id,
            grade=grade,
            subject=subject,
            topic=topic,
            text=chunk_text_str,
            chunk_idx=idx,
        )
        db.add(chunk)

    db.commit()
    db.refresh(doc)
    return doc