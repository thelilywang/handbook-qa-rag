"""HTTP layer: the web page, POST /api/ask and GET /healthz."""

import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

import psycopg
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, StringConstraints

from app import config, corpus, db, rag
from app.gemini import Gemini

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
for noisy in ("httpx", "httpx2", "google_genai"):
    logging.getLogger(noisy).setLevel(logging.WARNING)
log = logging.getLogger("handbook")

INDEX_PAGE = Path(__file__).parent / "static" / "index.html"


class Question(BaseModel):
    question: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=3, max_length=config.MAX_QUESTION_CHARS
        ),
    ]


@asynccontextmanager
async def lifespan(app: FastAPI):
    chunks = corpus.load_chunks()
    embedded = corpus.attach_embeddings(chunks, corpus.read_embeddings())
    app.state.gemini = Gemini()
    app.state.pool = db.make_pool()
    await app.state.pool.open()
    await db.load(app.state.pool, chunks)
    log.info("loaded %d chunks, %d with vectors", len(chunks), embedded)
    if embedded < len(chunks):
        log.warning(
            "%d chunks have no vector, so normal search misses them: run scripts.embed_corpus",
            len(chunks) - embedded,
        )
    if not config.GEMINI_API_KEY:
        log.warning("GEMINI_API_KEY is not set: only keyword search will work")
    yield
    await app.state.pool.close()


app = FastAPI(title="Handbook Q&A", lifespan=lifespan)


@app.exception_handler(RequestValidationError)
async def invalid_input(_: Request, __: RequestValidationError) -> JSONResponse:
    message = f"Please enter a question of 3 to {config.MAX_QUESTION_CHARS} characters."
    return JSONResponse({"error": message}, status_code=422)


@app.exception_handler(psycopg.Error)
async def database_down(_: Request, exc: psycopg.Error) -> JSONResponse:
    log.error("database error: %s: %s", type(exc).__name__, exc)
    message = "The document database is unavailable. Please try again shortly."
    return JSONResponse({"error": message}, status_code=503)


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(INDEX_PAGE)


@app.get("/healthz")
async def healthz(request: Request) -> dict:
    return {"status": "ok", **await db.count(request.app.state.pool)}


@app.post("/api/ask")
async def ask(body: Question, request: Request) -> dict:
    # A NUL byte is valid JSON but Postgres rejects it in text.
    question = body.question.replace("\x00", " ")
    return await rag.ask(request.app.state.pool, request.app.state.gemini, question)
