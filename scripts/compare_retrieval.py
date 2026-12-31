"""Compare keyword, vector and hybrid search on questions whose right passage is known.

Usage: python -m scripts.compare_retrieval   (in the app container, which can reach the database)
Calls Gemini once per question, for the embedding only.

A question's rank is the position at which every passage it needs has appeared. hit@6 is the share
of questions with a rank of 6 or better, and MRR is the mean of 1/rank (0 if not in the top 20).

The questions are the answerable ones in eval/questions.json plus eval/exact_term_questions.json,
five about an exact name or code. Those five were chosen from the text of the documents, before any
search was run on them.

Rule, set before the run: hybrid search stays only if its hit@6 is higher than that of vector
search. Otherwise the app uses vector search, and keyword search only when embedding fails.
Result on 2026-12-30: vector search. The app no longer merges the two, so the merging code lives
here, only to repeat the comparison.
"""

import asyncio
import json
import sys
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

from app import config, db
from app.gemini import Gemini, GeminiError

CANDIDATES = 20  # taken from each search


def merge_rankings(*rankings: list[int], k: int = 60) -> list[int]:
    """Reciprocal rank fusion: uses positions only, so the two score scales never mix."""
    scores: dict[int, float] = {}
    for ranking in rankings:
        for position, chunk_id in enumerate(ranking, start=1):
            scores[chunk_id] = scores.get(chunk_id, 0) + 1 / (k + position)
    return sorted(scores, key=scores.get, reverse=True)


def rank_of_evidence(evidence: dict[str, list[str]], rows: list[dict]) -> int | None:
    """Each document needs one passage holding any of its quotes. Returns the last one's rank."""
    ranks = []
    for doc, quotes in evidence.items():
        found = (
            rank
            for rank, row in enumerate(rows, start=1)
            if doc in row["source"] and any(quote in row["body"] for quote in quotes)
        )
        ranks.append(next(found, None))
    return None if None in ranks else max(ranks)


async def main() -> None:
    files = [Path("eval/questions.json"), Path("eval/exact_term_questions.json")]
    items = [i for f in files for i in json.loads(f.read_text(encoding="utf-8")) if i["evidence"]]
    # Added after the comparison was decided. Left out so that it stays the same 22 questions.
    items = [i for i in items if i.get("kind") != "manual_test"]
    gemini = Gemini()
    try:
        vectors = [await gemini.embed_question(i["question"]) for i in items]
    except GeminiError as exc:
        sys.exit(f"stopped: {exc}")

    ranks: dict[str, list[int | None]] = {"keyword": [], "vector": [], "hybrid": []}
    with psycopg.connect(config.DATABASE_URL, row_factory=dict_row) as conn:
        chunks = {r["id"]: r for r in conn.execute("SELECT id, source, body FROM chunks")}
        for item, vector in zip(items, vectors, strict=True):
            params = {
                "question": item["question"],
                "vector": db._literal(vector),
                "limit": CANDIDATES,
            }
            keyword = [r["id"] for r in conn.execute(db.KEYWORD_SEARCH, params)]
            by_vector = [r["id"] for r in conn.execute(db.VECTOR_SEARCH, params)]
            hybrid = merge_rankings(by_vector, keyword)[:CANDIDATES]
            for name, ids in (("keyword", keyword), ("vector", by_vector), ("hybrid", hybrid)):
                ranks[name].append(rank_of_evidence(item["evidence"], [chunks[i] for i in ids]))

    print(f"{len(items)} questions\n\n| Search | hit@{config.TOP_K} | MRR |\n|---|---|---|")
    hits_by_search = {}
    for name, found in ranks.items():
        hits = sum(r is not None and r <= config.TOP_K for r in found)
        hits_by_search[name] = hits
        mrr = sum(1 / r for r in found if r) / len(found)
        print(f"| {name} | {hits} of {len(found)} ({hits / len(found):.0%}) | {mrr:.3f} |")

    keep = hits_by_search["hybrid"] > hits_by_search["vector"]
    print(f"\nBy the rule: {'keep hybrid search' if keep else 'use vector search'}")

    print("\n| Question | keyword | vector | hybrid |\n|---|---|---|---|")
    for item, *row in zip(items, *ranks.values(), strict=True):
        print(f"| {item['question']} | " + " | ".join(str(r or "-") for r in row) + " |")


if __name__ == "__main__":
    asyncio.run(main())
