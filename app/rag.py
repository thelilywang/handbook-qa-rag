"""One question from start to finish: embed, search, check evidence, write, check the answer."""

import logging
import re
import time

from psycopg_pool import AsyncConnectionPool

from app import config, db
from app.gemini import Gemini, GeminiError, Usage

log = logging.getLogger("handbook")

NO_ANSWER = "The documents do not contain an answer to this question."
SEARCH_LIMITED = "Search is limited right now and found nothing. Please try again later."
NOTICES = {
    "auth": "Gemini rejected the API key, or no key is set. Check GEMINI_API_KEY.",
    "rate_limited": "Gemini's rate limit was reached. Try again in a minute.",
    "timeout": "Gemini took too long to reply.",
    "unavailable": "Gemini is unavailable right now.",
    "bad_output": "Gemini's reply could not be checked against the documents.",
}


def cited_numbers(answer: str, passage_count: int) -> set[int]:
    """Passage numbers cited in the answer. Raises if one of them does not exist."""
    groups = re.findall(r"\[(\d+(?:\s*,\s*\d+)*)\]", answer)
    numbers = {int(n) for group in groups for n in group.split(",")}
    if not numbers or not numbers <= set(range(1, passage_count + 1)):
        raise GeminiError("bad_output", f"citations {sorted(numbers)} of {passage_count}")
    return numbers


def check_emails(answer: str, *seen: str) -> None:
    """Raises if the answer has an email address that is not in the texts the model saw."""

    # Whole addresses are compared: "tts@gsa.gov" is inside "leavingTTS@gsa.gov" but is not it.
    # Only ASCII counts as part of an address, since Chinese text may touch it without a space.
    def emails(text: str) -> set[str]:
        found = re.findall(r"[a-z0-9][\w.+-]*@[a-z0-9-]+(?:\.[a-z0-9-]+)+", text.lower(), re.ASCII)
        return set(found)

    if unknown := emails(answer) - emails("\n".join(seen)):
        raise GeminiError("bad_output", f"{len(unknown)} email address(es) not in the passages")


async def ask(pool: AsyncConnectionPool, gemini: Gemini, question: str) -> dict:
    timings: dict[str, float] = {}
    usage = Usage()
    started = time.perf_counter()

    def finish(status: str, answer: str = "", **extra) -> dict:
        timings["total"] = time.perf_counter() - started
        result = {
            "status": status,
            "answer": answer,
            "notice": "",
            "sources": [],
            "model": None,
            "models_tried": usage.models_tried,
            "tokens": {"input": usage.input_tokens, "output": usage.output_tokens},
            "search_mode": "keyword" if similarity is None else "vector",
            "top_similarity": similarity and round(similarity, 4),
            "timings_ms": {step: round(s * 1000, 1) for step, s in timings.items()},
        } | extra
        log.info(
            "ask status=%s search=%s similarity=%s model=%s tried=%s tokens=%s timings_ms=%s",
            *(result[k] for k in ("status", "search_mode", "top_similarity", "model")),
            *(result[k] for k in ("models_tried", "tokens", "timings_ms")),
        )
        return result

    async def timed(step: str, awaitable):
        step_started = time.perf_counter()
        try:
            return await awaitable
        finally:
            timings[step] = time.perf_counter() - step_started

    similarity: float | None = None

    # 1. Embed the question. If this fails, search by keyword instead.
    embed_error = None
    try:
        vector = await timed("embed", gemini.embed_question(question))
    except GeminiError as exc:
        log.warning("question embedding failed (%s), using keyword search only", exc)
        vector, embed_error = None, exc.reason

    # 2. Search. Database errors go up to the API layer, which returns 503.
    rows, similarity = await timed("search", db.search(pool, question, vector))

    # 3. Stop early. Finding nothing by keyword proves nothing: the wording or the language may
    # differ from the documents. Only a low similarity shows that nothing is close.
    if not rows:
        notice = NOTICES["auth"] if embed_error == "auth" else SEARCH_LIMITED
        return finish("search_limited", notice=notice)
    if similarity is not None and similarity < config.MIN_SIMILARITY:
        return finish("no_answer", NO_ANSWER)

    sources = [
        {
            "number": n,
            "title": row["title"],
            "section": row["section"],
            "text": row["body"],
            "url": row["source"],
        }
        for n, row in enumerate(rows, start=1)
    ]

    # 4. Write the answer, then check its citations and emails against what we actually sent.
    try:
        passages = [f"{s['title']} > {s['section']}\n{s['text']}" for s in sources]
        draft = await timed("generate", gemini.answer(question, passages, usage))
        if not draft.answerable:
            return finish("no_answer", NO_ANSWER, model=draft.model)
        cited = cited_numbers(draft.answer, len(sources))
        check_emails(draft.answer, question, *passages)
    except GeminiError as exc:
        log.warning("no usable answer (%s), returning passages only", exc)
        return finish("passages_only", notice=NOTICES[exc.reason], sources=sources[:3])

    return finish(
        "answered",
        draft.answer,
        model=draft.model,
        sources=[s for s in sources if s["number"] in cited],
    )
