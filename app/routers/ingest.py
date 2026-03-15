"""
POST /ingest  — upload a PDF file and extract structured content.
"""
from fastapi import APIRouter, Depends, File, UploadFile, HTTPException
from sqlalchemy.orm import Session
import tempfile, os, shutil

from app.database import get_db
from app.schemas import IngestResponse, ChunkOut
from app.services.ingestion import ingest_pdf

router = APIRouter()


@router.post("/ingest", response_model=IngestResponse, summary="Ingest a PDF file")
async def ingest(
    file: UploadFile = File(..., description="PDF file to ingest"),
    db: Session = Depends(get_db),
):
    """
    Accepts a PDF upload, extracts and cleans the text, splits it into
    semantic chunks, auto-detects grade / subject, and persists everything.
    Returns the source document with all extracted chunks.
    """
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")

    # Save upload to a temp file (pdfplumber needs a real path)
    suffix = os.path.splitext(file.filename)[1]
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        shutil.copyfileobj(file.file, tmp)
        tmp_path = tmp.name

    try:
        doc = ingest_pdf(tmp_path, db)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    finally:
        os.unlink(tmp_path)

    chunks_out = [
        ChunkOut(
            id=c.id,
            source_id=c.source_id,
            grade=c.grade,
            subject=c.subject,
            topic=c.topic,
            text=c.text,
        )
        for c in doc.chunks
    ]

    return IngestResponse(
        source_id=doc.id,
        filename=doc.filename,
        grade=doc.grade,
        subject=doc.subject,
        num_chunks=len(chunks_out),
        chunks=chunks_out,
    )
