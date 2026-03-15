from dotenv import load_dotenv
load_dotenv()

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.database import init_db
from app.routers import ingest, quiz, answers

app = FastAPI(
    title="Peblo Quiz Engine",
    description="AI-powered content ingestion and adaptive quiz generation platform",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.on_event("startup")
async def startup():
    init_db()

app.include_router(ingest.router, tags=["Ingestion"])
app.include_router(quiz.router, tags=["Quiz"])
app.include_router(answers.router, tags=["Answers"])

@app.get("/", tags=["Health"])
def root():
    return {"status": "ok", "service": "Peblo Quiz Engine"}