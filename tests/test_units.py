import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from google.genai import errors

from app import config, corpus
from app.gemini import Gemini, GeminiError, Usage
from app.rag import check_emails, cited_numbers
from scripts.compare_retrieval import merge_rankings, rank_of_evidence

MAIN, FALLBACK = config.GEMINI_MODEL, config.GEMINI_FALLBACK_MODEL


def test_corpus_has_enough_documents_and_unique_chunks():
    chunks = corpus.load_chunks()
    assert len({c.doc for c in chunks}) >= 20
    assert len({c.key for c in chunks}) == len(chunks)
    assert max(len(c.text) for c in chunks) < 2 * corpus.MAX_CHARS


def test_chunks_keep_their_heading_path():
    long = "word " * 80
    raw = f"title: T\nsource: http://x\n\n# A\n\n{long}\n\n## B\n\n{long}\n\n# C\n\n{long}"
    assert [c.section for c in corpus.chunk_document("d", raw)] == ["A", "A > B", "C"]


def test_embeddings_round_trip_and_edited_chunks_lose_their_vector(tmp_path):
    chunk = corpus.Chunk("d", "T", "http://x", "S", "text")
    path = tmp_path / "e.json"
    corpus.save_embeddings({chunk.key: [0.5] * 768}, path)
    vectors = corpus.read_embeddings(path)
    assert corpus.attach_embeddings([chunk], vectors) == 1
    chunk.text = "edited"
    assert corpus.attach_embeddings([chunk], vectors) == 0


def test_fusion_prefers_passages_found_by_both_searches():
    assert merge_rankings([1, 2, 3], [3, 4])[0] == 3


def test_citations_must_exist():
    assert cited_numbers("Yes [1][3], also [2, 3].", 6) == {1, 2, 3}
    for answer in ("No citation at all.", "Made up [7]."):
        with pytest.raises(GeminiError):
            cited_numbers(answer, 6)


def test_emails_must_come_from_the_passages_or_the_question():
    passage = "Please send a separation email to leavingTTS@gsa.gov, cc'ing your supervisor."
    check_emails("No address [1].", passage)
    check_emails("Write to LeavingTTS@GSA.gov. [1]", passage)
    check_emails("請寄到leavingTTS@gsa.gov。[1]", passage)
    check_emails("Not me@example.com, but leavingTTS@gsa.gov [1].", "me@example.com?", passage)
    # The second is part of the real address, and the third has another domain.
    for wrong in ("leaving@gsa.gov", "TTS@gsa.gov", "leavingTTS@gsa.gov.example.com"):
        with pytest.raises(GeminiError):
            check_emails(f"Write to {wrong} [1].", passage)


def test_every_evaluation_quote_is_in_the_document_it_names():
    chunks = corpus.load_chunks()
    questions = json.loads(Path("eval/questions.json").read_text(encoding="utf-8"))
    assert all(item["evidence"] or not item["facts"] for item in questions)
    exact = json.loads(Path("eval/exact_term_questions.json").read_text(encoding="utf-8"))
    for item in questions + exact:
        for doc, quotes in item["evidence"].items():
            for quote in quotes:
                assert any(doc in c.source and quote in c.text for c in chunks), quote


def test_rank_counts_until_every_needed_passage_is_found():
    rows = [{"source": "x/a.md", "body": "one"}, {"source": "x/b.md", "body": "two"}]
    assert rank_of_evidence({"x/a": ["one"]}, rows) == 1
    assert rank_of_evidence({"x/a": ["one"], "x/b": ["other", "two"]}, rows) == 2
    assert rank_of_evidence({"x/a": ["two"]}, rows) is None


def api_error(code, message="failed"):
    return errors.APIError(code, {"error": {"message": message}})


def run_answer(monkeypatch, *outcomes):
    """Play the outcomes in order. Returns the draft or the error, what was used, the pauses."""
    outcomes, pauses, usage = list(outcomes), [], Usage()
    real_sleep = asyncio.sleep

    async def generate_content(**_):
        outcome = outcomes.pop(0)
        if isinstance(outcome, tuple):
            delay, outcome = outcome
            await real_sleep(delay)
        if isinstance(outcome, Exception):
            raise outcome
        metadata = SimpleNamespace(
            prompt_token_count=900, candidates_token_count=40, thoughts_token_count=None
        )
        return SimpleNamespace(text=outcome, usage_metadata=metadata)

    async def sleep(seconds):
        pauses.append(seconds)

    gemini = Gemini("not-a-real-key")
    models = SimpleNamespace(generate_content=generate_content)
    gemini._client = SimpleNamespace(aio=SimpleNamespace(models=models))
    monkeypatch.setattr("app.gemini.asyncio.sleep", sleep)
    try:
        result = asyncio.run(gemini.answer("question", ["passage"], usage))
    except GeminiError as exc:
        result = exc
    assert outcomes == []
    return result, usage, pauses


GOOD = '{"answerable": true, "answer": "Yes [1]."}'


@pytest.mark.parametrize("code", [500, 503])
def test_server_error_retries_the_main_model_once(monkeypatch, code):
    draft, usage, pauses = run_answer(monkeypatch, api_error(code), GOOD)
    assert draft.model == MAIN
    assert usage.models_tried == [MAIN, MAIN] and pauses == [config.RETRY_PAUSE_S]


def test_second_server_error_moves_to_the_fallback(monkeypatch):
    draft, usage, pauses = run_answer(monkeypatch, api_error(503), api_error(503), GOOD)
    assert draft.model == FALLBACK
    assert usage.models_tried == [MAIN, MAIN, FALLBACK] and pauses == [config.RETRY_PAUSE_S]


@pytest.mark.parametrize("error", [TimeoutError(), api_error(429), api_error(404)])
def test_other_failures_go_straight_to_the_fallback(monkeypatch, error):
    draft, usage, pauses = run_answer(monkeypatch, error, GOOD)
    assert draft.model == FALLBACK
    assert usage.models_tried == [MAIN, FALLBACK] and pauses == []


@pytest.mark.parametrize("error", [api_error(401), api_error(403), api_error(400, "API key bad")])
def test_key_errors_are_not_retried(monkeypatch, error):
    result, usage, _ = run_answer(monkeypatch, error)
    assert result.reason == "auth" and usage.models_tried == [MAIN]


def test_tokens_of_an_unusable_reply_still_count(monkeypatch):
    _, usage, _ = run_answer(monkeypatch, "not json", GOOD)
    assert (usage.input_tokens, usage.output_tokens) == (1800, 80)


def test_slow_server_errors_cannot_exceed_the_total_limit(monkeypatch):
    monkeypatch.setattr(config, "GENERATE_TOTAL_S", 0.3)
    slow_error = (0.1, api_error(503))
    result, usage, _ = run_answer(monkeypatch, slow_error, slow_error, (5, GOOD))
    assert isinstance(result, GeminiError) and result.reason == "timeout"
    assert usage.models_tried == [MAIN, MAIN, FALLBACK]  # the fallback was cut off
