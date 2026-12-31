"""Postgres access: load the chunks at startup, then search them by meaning or by keyword."""

from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from app import config
from app.corpus import Chunk

SCHEMA = f"""
CREATE EXTENSION IF NOT EXISTS vector;
DROP TABLE IF EXISTS chunks;
CREATE TABLE chunks (
    id        serial PRIMARY KEY,
    doc       text NOT NULL,
    title     text NOT NULL,
    source    text NOT NULL,
    section   text NOT NULL,
    body      text NOT NULL,
    embedding vector({config.EMBEDDING_DIM}),
    search    tsvector GENERATED ALWAYS AS (
        setweight(to_tsvector('english', title || ' ' || section), 'A') ||
        setweight(to_tsvector('english', body), 'B')
    ) STORED
);
CREATE INDEX ON chunks USING gin (search);
"""
# No vector index on purpose: an exact scan over a few hundred rows takes milliseconds
# and never misses a neighbour. See "Scale" in ARCHITECTURE.md for when that changes.

VECTOR_SEARCH = """
SELECT id, title, source, section, body, 1 - (embedding <=> %(vector)s::vector) AS similarity
FROM chunks WHERE embedding IS NOT NULL
ORDER BY embedding <=> %(vector)s::vector LIMIT %(limit)s
"""

# Natural questions rarely contain every word of the right passage, so terms are joined
# with OR and ts_rank_cd does the ordering.
KEYWORD_SEARCH = """
WITH q AS (
    SELECT string_agg(quote_literal(lexeme), ' | ')::tsquery AS query
    FROM unnest(to_tsvector('english', %(question)s))
)
SELECT id, title, source, section, body FROM chunks, q
WHERE search @@ q.query
ORDER BY ts_rank_cd(search, q.query, 1) DESC, id LIMIT %(limit)s
"""


def make_pool() -> AsyncConnectionPool:
    return AsyncConnectionPool(
        config.DATABASE_URL,
        min_size=1,
        max_size=10,
        timeout=config.DB_CONNECT_TIMEOUT_S,
        check=AsyncConnectionPool.check_connection,  # replaces connections a DB restart broke
        kwargs={
            "row_factory": dict_row,
            "connect_timeout": int(config.DB_CONNECT_TIMEOUT_S),
            "options": f"-c statement_timeout={config.DB_STATEMENT_TIMEOUT_MS}",
        },
        open=False,
    )


def _literal(vector: list[float] | None) -> str | None:
    return None if vector is None else "[" + ",".join(map(str, vector)) + "]"


async def load(pool: AsyncConnectionPool, chunks: list[Chunk]) -> None:
    """Rebuild the table in one transaction. The files in the repo are the source of truth."""
    async with pool.connection() as conn, conn.cursor() as cur:
        await cur.execute(SCHEMA)
        await cur.executemany(
            "INSERT INTO chunks (doc, title, source, section, body, embedding) "
            "VALUES (%s, %s, %s, %s, %s, %s::vector)",
            [(c.doc, c.title, c.source, c.section, c.text, _literal(c.embedding)) for c in chunks],
        )


async def search(
    pool: AsyncConnectionPool, question: str, vector: list[float] | None
) -> tuple[list[dict], float | None]:
    """Return the best passages and the highest cosine similarity (None for keyword search).

    Keyword search runs only when the question or every chunk has no vector.
    """
    params = {"question": question, "vector": _literal(vector), "limit": config.TOP_K}
    async with pool.connection() as conn:
        if vector is not None:
            rows = await (await conn.execute(VECTOR_SEARCH, params)).fetchall()
            if rows:
                return rows, rows[0]["similarity"]
        return await (await conn.execute(KEYWORD_SEARCH, params)).fetchall(), None


async def count(pool: AsyncConnectionPool) -> dict:
    async with pool.connection() as conn:
        cur = await conn.execute(
            "SELECT count(DISTINCT doc) AS documents, count(*) AS chunks, "
            "count(embedding) AS embedded FROM chunks"
        )
        return await cur.fetchone()
