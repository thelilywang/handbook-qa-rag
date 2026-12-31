"""All settings, read once from environment variables."""

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS_DIR = ROOT / "data" / "docs"
EMBEDDINGS_FILE = ROOT / "data" / "embeddings.json"

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL") or "gemini-3.5-flash-lite"
GEMINI_FALLBACK_MODEL = os.getenv("GEMINI_FALLBACK_MODEL") or "gemini-3.1-flash-lite"
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://app:app@localhost:5432/app")

# Changing either of these means re-running scripts.embed_corpus.
EMBEDDING_MODEL = "gemini-embedding-2"
EMBEDDING_DIM = 768

EMBED_TIMEOUT_S = 4.0
GENERATE_TIMEOUT_S = 10.0  # each call
GENERATE_TOTAL_S = 20.0  # main model, retry and fallback together
RETRY_PAUSE_S = 0.5
DB_CONNECT_TIMEOUT_S = 2.0
DB_STATEMENT_TIMEOUT_MS = 2000

MAX_QUESTION_CHARS = 500
TOP_K = 6  # passages sent to the model

# Below this cosine similarity we say "not in the documents" without calling the model.
# Pick the value from the output of scripts.evaluate.
MIN_SIMILARITY = float(os.getenv("MIN_SIMILARITY") or 0.60)
