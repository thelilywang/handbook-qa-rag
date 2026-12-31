"""Embed the corpus once and save the vectors to data/embeddings.json, which is committed.

Run again after changing the documents, the chunking or the embedding model. Chunks that
already have a vector are skipped, so an interrupted run continues where it stopped.
"""

import asyncio
import sys

from app import corpus
from app.gemini import Gemini, GeminiError

BATCH = 20
MAX_WAITS = 10


async def main() -> None:
    gemini = Gemini()
    chunks = corpus.load_chunks()
    known = corpus.read_embeddings()
    vectors = {c.key: known[c.key] for c in chunks if c.key in known}
    todo = [c for c in chunks if c.key not in vectors]
    print(f"{len(chunks)} chunks, {len(todo)} to embed")

    waits = 0
    while todo:
        batch = todo[:BATCH]
        try:
            result = await gemini.embed([c.embed_input for c in batch], timeout=60)
        except GeminiError as exc:
            waits += 1
            if exc.reason == "auth" or waits > MAX_WAITS:
                sys.exit(f"stopped: {exc}")
            print(f"{exc.reason}, waiting 30 s ({waits}/{MAX_WAITS})")
            await asyncio.sleep(30)
            continue
        vectors |= {c.key: v for c, v in zip(batch, result, strict=True)}
        corpus.save_embeddings(vectors)
        todo = todo[BATCH:]
        print(f"{len(todo)} left")
    corpus.save_embeddings(vectors)
    print(f"saved {len(vectors)} vectors")


if __name__ == "__main__":
    asyncio.run(main())
