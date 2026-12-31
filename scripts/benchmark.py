"""Measure where the time goes, using the timings the app reports, as a markdown table.

Usage: python -m scripts.benchmark [--url http://localhost:8000] [--rounds 3] [--pause 6]
Prints one table for answered requests and one for all of them, so slow failures stay visible.
"""

import argparse
import json
import statistics
import time
from pathlib import Path

import httpx

from app import config

STEPS = ["embed", "search", "generate", "total"]


def percentile(values: list[float], p: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, round(p * (len(ordered) - 1)))]


def print_table(title: str, replies: list[dict]) -> None:
    timings = [r["timings_ms"] for r in replies]
    if not timings:
        return print(f"\n{title}: none")
    total = statistics.median(t["total"] for t in timings)
    print(f"\n{title} ({len(timings)}):\n")
    print("| Step | p50 | p95 | Share of p50 total |")
    print("|---|---|---|---|")
    for step in STEPS:
        # A request can lack a step, such as "generate" when search found nothing similar.
        if values := [t[step] for t in timings if step in t]:
            p50, p95 = statistics.median(values), percentile(values, 0.95)
            print(f"| {step} | {p50:.0f} ms | {p95:.0f} ms | {p50 / total:.0%} |")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://localhost:8000")
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--pause", type=float, default=6, help="seconds between questions")
    args = parser.parse_args()

    items = json.loads(Path("eval/questions.json").read_text(encoding="utf-8"))
    # The original questions only ("kind" marks later ones), so that runs stay comparable.
    questions = [i["question"] for i in items if i["evidence"] and "kind" not in i]
    replies = []
    with httpx.Client(timeout=60) as client:
        for _ in range(args.rounds):
            for question in questions:
                started = time.perf_counter()
                reply = client.post(f"{args.url}/api/ask", json={"question": question}).json()
                elapsed = (time.perf_counter() - started) * 1000
                # An error reply, such as a database outage, carries no timings of its own.
                replies.append({"timings_ms": {"total": elapsed}, "status": "error"} | reply)
                time.sleep(args.pause)

    answered = [r for r in replies if r["status"] == "answered"]
    print(f"Answered: {len(answered)} of {len(replies)} ({len(answered) / len(replies):.0%})")
    print(f"Keyword search only: {sum(r.get('search_mode') == 'keyword' for r in replies)}")

    main_model, fallback = config.GEMINI_MODEL, config.GEMINI_FALLBACK_MODEL
    tried = [(r.get("models_tried", []), r.get("model")) for r in replies]
    retried = [model for models, model in tried if models.count(main_model) > 1]
    fell_back = [model for models, model in tried if fallback in models]
    print(f"Main model retried: {len(retried)}, {retried.count(main_model)} of them successful")
    print(f"Fallback used: {len(fell_back)}, {fell_back.count(fallback)} of them successful")

    tokens = [r["tokens"] for r in replies if r.get("tokens", {}).get("input")]
    if tokens:
        mean = {k: statistics.mean(t[k] for t in tokens) for k in ("input", "output")}
        print(f"Mean tokens per question: {mean['input']:.0f} input, {mean['output']:.0f} output")
        print(f"(over {len(tokens)} requests that reported tokens)")

    print_table("Answered requests", answered)
    print_table("All requests", replies)


if __name__ == "__main__":
    main()
