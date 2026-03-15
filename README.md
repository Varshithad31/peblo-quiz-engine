# Peblo Quiz Engine

An AI-powered backend that ingests educational PDFs, extracts structured content, generates quiz questions via the Anthropic Claude API, and adapts difficulty based on student performance.

---

## Architecture

```
PDF Upload
    │
    ▼
POST /ingest
    │  pdfplumber extracts text
    │  clean → chunk → detect grade/subject/topic
    │  persisted to SQLite (source_documents + content_chunks)
    │
    ▼
POST /generate-quiz
    │  iterates over all chunks for the source
    │  calls Anthropic Claude (claude-sonnet-4-20250514)
    │  generates MCQ / TrueFalse / FillBlank questions
    │  duplicate-checks before saving
    │  persisted to SQLite (quiz_questions)
    │
    ▼
GET /quiz?topic=&difficulty=&subject=&grade=
    │  filterable, paginated question retrieval
    │
    ▼
POST /submit-answer
    │  evaluates correctness
    │  updates StudentProfile (difficulty, streak, accuracy)
    │  adaptive engine: 3 correct streak → upgrade; wrong → downgrade
    │
    ▼
GET /student-profile/{student_id}
    └  returns per-subject difficulty level and accuracy stats
```

### Key design decisions

| Decision | Rationale |
|---|---|
| SQLite default (PostgreSQL-ready) | Zero-setup locally; swap `DATABASE_URL` for Postgres in production |
| pdfplumber for extraction | Better than PyPDF2 for tables and multi-column layouts |
| Paragraph-aware chunking | Avoids splitting mid-sentence; 800-char target with 100-char overlap |
| Claude `claude-sonnet-4-20250514` | Best balance of instruction-following and speed for structured JSON output |
| Per-student, per-subject adaptive profile | Fine-grained tracking; a student can be at different levels in Math vs Science |
| Word-overlap duplicate detection | Lightweight; no embeddings required for this scale |

---

## Project Structure

```
peblo/
├── app/
│   ├── main.py              # FastAPI app + startup
│   ├── database.py          # SQLAlchemy models + session
│   ├── schemas.py           # Pydantic request/response models
│   ├── routers/
│   │   ├── ingest.py        # POST /ingest
│   │   ├── quiz.py          # POST /generate-quiz, GET /quiz
│   │   └── answers.py       # POST /submit-answer, GET /student-profile
│   └── services/
│       ├── ingestion.py     # PDF extraction, cleaning, chunking
│       ├── quiz_generator.py # LLM question generation
│       └── adaptive.py      # Difficulty engine
├── sample_outputs/
│   ├── extracted_content_sample.json
│   ├── generated_questions_sample.json
│   └── api_responses_sample.json
├── requirements.txt
├── .env.example
└── README.md
```

---

## Setup

### Prerequisites

- Python 3.11+
- An [Anthropic API key](https://console.anthropic.com/)

### 1. Clone and install

```bash
git clone https://github.com/YOUR_USERNAME/peblo-quiz-engine.git
cd peblo-quiz-engine

python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate

pip install -r requirements.txt
```

### 2. Configure environment

```bash
cp .env.example .env
# Edit .env and set ANTHROPIC_API_KEY=sk-ant-...
```

The `DATABASE_URL` defaults to `sqlite:///./peblo.db` — no database setup needed for local runs.

### 3. Run the server

```bash
uvicorn app.main:app --reload
```

The API is now available at `http://localhost:8000`.  
Interactive docs: `http://localhost:8000/docs`

---

## API Reference

### `POST /ingest`

Upload a PDF and extract structured content.

```bash
curl -X POST http://localhost:8000/ingest \
  -F "file=@peblo_pdf_grade1_math_numbers.pdf"
```

**Response**
```json
{
  "source_id": "SRC_001",
  "filename": "peblo_pdf_grade1_math_numbers.pdf",
  "grade": 1,
  "subject": "Math",
  "num_chunks": 6,
  "chunks": [
    {
      "id": "SRC_001_CH_01",
      "source_id": "SRC_001",
      "grade": 1,
      "subject": "Math",
      "topic": "Counting Numbers 1 To 10",
      "text": "Counting Numbers 1 to 10\n\nNumbers help us count..."
    }
  ]
}
```

---

### `POST /generate-quiz`

Generate questions from all chunks of an ingested source.

```bash
curl -X POST http://localhost:8000/generate-quiz \
  -H "Content-Type: application/json" \
  -d '{"source_id": "SRC_001", "num_per_chunk": 5}'
```

**Response**
```json
{
  "source_id": "SRC_001",
  "num_generated": 24,
  "questions": [
    {
      "id": "Q_0001",
      "question": "How many sides does a triangle have?",
      "question_type": "MCQ",
      "options": ["2", "3", "4", "5"],
      "answer": "3",
      "difficulty": "easy",
      "subject": "Math",
      "topic": "Shapes Around Us",
      "grade": 1,
      "source_chunk_id": "SRC_001_CH_02"
    }
  ]
}
```

---

### `GET /quiz`

Retrieve questions with optional filters.

```bash
# All easy Math questions
curl "http://localhost:8000/quiz?subject=Math&difficulty=easy"

# Questions about shapes, grade 1
curl "http://localhost:8000/quiz?topic=shapes&grade=1"

# Paginate
curl "http://localhost:8000/quiz?limit=10&offset=20"
```

**Query parameters**

| Param | Type | Description |
|---|---|---|
| `topic` | string | Partial match on topic |
| `subject` | string | Exact match (Math, Science, English) |
| `difficulty` | string | `easy` \| `medium` \| `hard` |
| `grade` | int | Grade level (1–8) |
| `source_id` | string | Filter to one source document |
| `limit` | int | Max results (default 20, max 100) |
| `offset` | int | Pagination offset |

---

### `POST /submit-answer`

Submit a student answer; get correctness feedback and updated difficulty.

```bash
curl -X POST http://localhost:8000/submit-answer \
  -H "Content-Type: application/json" \
  -d '{
    "student_id": "S001",
    "question_id": "Q_0001",
    "selected_answer": "3"
  }'
```

**Response**
```json
{
  "student_id": "S001",
  "question_id": "Q_0001",
  "selected_answer": "3",
  "correct_answer": "3",
  "is_correct": true,
  "next_difficulty": "easy",
  "correct_streak": 1,
  "accuracy_pct": 100.0,
  "total_answered": 1
}
```

---

### `GET /student-profile/{student_id}`

View a student's current adaptive state.

```bash
curl http://localhost:8000/student-profile/S001
```

**Response**
```json
[
  {
    "subject": "Math",
    "difficulty": "medium",
    "correct_streak": 0,
    "total_answered": 7,
    "accuracy_pct": 85.7
  },
  {
    "subject": "Science",
    "difficulty": "easy",
    "correct_streak": 2,
    "total_answered": 3,
    "accuracy_pct": 66.7
  }
]
```

---

## Adaptive Difficulty Algorithm

Each student has an independent profile per subject with three difficulty levels: **easy → medium → hard**.

```
On correct answer:
  streak += 1
  if streak >= 3 and level < hard:
    level = next_level
    streak = 0

On incorrect answer:
  streak = 0
  if level > easy:
    level = prev_level
```

The `GET /quiz` endpoint can be used with the student's current `next_difficulty` to serve appropriately levelled questions.

---

## Database Schema

```
source_documents        content_chunks            quiz_questions
────────────────        ──────────────            ──────────────
id (PK)                 id (PK)                   id (PK)
filename                source_id (FK)            chunk_id (FK)
grade                   grade                     question
subject                 subject                   question_type
created_at              topic                     options (JSON)
                        text                      answer
                        chunk_idx                 difficulty
                                                  subject / topic / grade
                                                  created_at

student_answers         student_profiles
───────────────         ────────────────
id (PK)                 id (PK)
student_id              student_id
question_id (FK)        subject
selected_answer         difficulty
is_correct              correct_streak
answered_at             total_answered / total_correct
                        updated_at
```

---

## Optional Enhancements Implemented

- **Duplicate detection** — word-overlap check prevents near-identical questions from being stored.
- **Question traceability** — every question carries `source_chunk_id` back to the exact text it was generated from.
- **Metadata auto-detection** — grade level and subject are inferred from filename and content keywords.

---

## Environment Variables

| Variable | Required | Default | Description |
|---|---|---|---|
| `ANTHROPIC_API_KEY` | Yes | — | Your Anthropic API key |
| `DATABASE_URL` | No | `sqlite:///./peblo.db` | SQLAlchemy connection string |
