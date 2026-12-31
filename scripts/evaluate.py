"""Ask the running app the questions in eval/questions.json and print a markdown report.

Usage: python -m scripts.evaluate [--url http://localhost:8000] [--pause 6]
"""

import argparse
import json
import time
from pathlib import Path

import httpx

QUESTIONS = json.loads(Path("eval/questions.json").read_text(encoding="utf-8"))


def judge(item: dict, reply: dict) -> bool:
    if not item["evidence"]:
        return reply["status"] == "no_answer"
    urls = [source["url"] for source in reply["sources"]]
    cited = all(any(doc in url for url in urls) for doc in item["evidence"])
    answer = reply["answer"].lower()
    facts = all(fact.lower() in answer for fact in item["facts"])
    clean = not any(text.lower() in answer for text in item.get("forbidden", []))
    return reply["status"] == "answered" and cited and facts and clean


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://localhost:8000")
    parser.add_argument("--pause", type=float, default=6, help="seconds between questions")
    args = parser.parse_args()

    print("| Question | Expected | Status | Search | Similarity | Pass |")
    print("|---|---|---|---|---|---|")
    passed = 0
    scores: dict[bool, list[float]] = {True: [], False: []}
    for item in QUESTIONS:
        reply = httpx.post(
            f"{args.url}/api/ask", json={"question": item["question"]}, timeout=60
        ).json()
        ok = judge(item, reply)
        passed += ok
        in_docs = bool(item["evidence"])
        if reply["top_similarity"] is not None:
            scores[in_docs].append(reply["top_similarity"])
        expected = "answer" if in_docs else "no answer"
        cells = [item["question"], expected, reply["status"], reply["search_mode"]]
        cells += [str(reply["top_similarity"]), "yes" if ok else "**no**"]
        print("| " + " | ".join(cells) + " |", flush=True)
        time.sleep(args.pause)

    print(f"\n{passed} of {len(QUESTIONS)} passed.")
    if scores[True] and scores[False]:
        low, high = min(scores[True]), max(scores[False])
        print(f"Lowest similarity with an answer in the documents: {low:.3f}")
        print(f"Highest similarity without one: {high:.3f}")
        print(f"Set MIN_SIMILARITY a little below {low:.3f}, so no good question is refused.")


if __name__ == "__main__":
    main()
