"""End-to-end through HTTP and a real Postgres, with only Gemini replaced."""

import psycopg
import pytest
from fastapi.testclient import TestClient

from app import config, corpus, db
from app.gemini import Draft, GeminiError
from app.main import app

try:
    psycopg.connect(config.DATABASE_URL, connect_timeout=2).close()
except psycopg.OperationalError:
    pytest.skip("needs Postgres with pgvector at DATABASE_URL", allow_module_level=True)

QUESTION = "How many hours of annual leave can I carry over?"


class StubGemini:
    def __init__(
        self,
        reply="240 hours [1].",
        answerable=True,
        error=None,
        vector=None,
        embed_error="timeout",
    ):
        self.reply, self.answerable, self.error = reply, answerable, error
        self.vector, self.embed_error = vector, embed_error
        self.prompts = []

    async def embed_question(self, question):
        if self.vector is None:
            raise GeminiError(self.embed_error)  # most tests run on keyword search
        return self.vector

    async def answer(self, question, passages, usage):
        self.prompts.append(passages)
        usage.input_tokens, usage.output_tokens = 900, 40
        if self.error:
            raise GeminiError(self.error)
        return Draft(self.answerable, self.reply, "stub")


@pytest.fixture
def ask():
    with TestClient(app) as client:

        def _ask(question=QUESTION, **stub):
            app.state.gemini = StubGemini(**stub)
            return client.post("/api/ask", json={"question": question})

        yield _ask


def test_answer_shows_only_cited_sources(ask):
    body = ask().json()
    assert body["status"] == "answered"
    assert body["search_mode"] == "keyword"
    assert [s["number"] for s in body["sources"]] == [1]
    assert "240" in " ".join(app.state.gemini.prompts[0])


def test_model_can_say_the_answer_is_missing(ask):
    body = ask(answerable=False, reply="").json()
    assert (body["status"], body["sources"]) == ("no_answer", [])


def carry_over_chunk():
    """The passage that answers QUESTION, with its committed vector."""
    chunks = corpus.load_chunks()
    corpus.attach_embeddings(chunks, corpus.read_embeddings())
    return next(c for c in chunks if "carry over a maximum of 240" in c.text)


def test_normal_search_uses_vectors_only(ask):
    # The question's words match nothing, so only the vector can find this passage.
    chunk = carry_over_chunk()
    body = ask("zxqv blorptastic", vector=chunk.embedding).json()
    assert (body["status"], body["search_mode"]) == ("answered", "vector")
    assert body["sources"][0]["text"] == chunk.text and body["top_similarity"] == 1
    assert len(app.state.gemini.prompts[0]) == config.TOP_K


def test_low_similarity_is_no_answer_and_never_reaches_the_model(ask):
    body = ask(vector=[-x for x in carry_over_chunk().embedding]).json()
    assert (body["status"], body["search_mode"]) == ("no_answer", "vector")
    assert app.state.gemini.prompts == []


@pytest.mark.parametrize("question", ["zxqv blorptastic", "捐贈器官最多可以請幾天的行政假？"])
@pytest.mark.parametrize("reason, hint", [("timeout", "try again"), ("auth", "GEMINI_API_KEY")])
def test_empty_keyword_search_does_not_claim_there_is_no_answer(ask, question, reason, hint):
    body = ask(question, embed_error=reason).json()
    assert (body["status"], body["search_mode"]) == ("search_limited", "keyword")
    assert hint in body["notice"] and body["answer"] == "" and body["sources"] == []
    assert app.state.gemini.prompts == []


def test_keyword_search_takes_over_when_no_chunk_has_a_vector(monkeypatch):
    vector = carry_over_chunk().embedding
    monkeypatch.setattr(corpus, "read_embeddings", lambda: {})
    with TestClient(app) as client:
        app.state.gemini = StubGemini(vector=vector)
        body = client.post("/api/ask", json={"question": QUESTION}).json()
    assert (body["status"], body["search_mode"]) == ("answered", "keyword")


@pytest.mark.parametrize(
    "stub",
    [
        {"error": "timeout"},
        {"reply": "Invented [42]."},
        {"reply": "Write to leaving@gsa.gov [1]."},
    ],
)
def test_failed_or_unverifiable_answers_fall_back_to_passages(ask, stub):
    body = ask(**stub).json()
    assert body["status"] == "passages_only"
    assert body["tokens"] == {"input": 900, "output": 40}  # paid for, even without an answer
    assert body["answer"] == "" and body["notice"] and len(body["sources"]) == 3


@pytest.mark.parametrize("question", ["", "  a ", "x" * 501, None, 5])
def test_bad_input_is_rejected(ask, question):
    response = ask(question)
    assert response.status_code == 422 and "error" in response.json()


@pytest.mark.parametrize("question", ["'; DROP TABLE chunks; --", "a & | ! <-> b", "leave\x00"])
def test_odd_input_is_harmless(ask, question):
    assert ask(question).status_code == 200


def test_database_outage_returns_503(ask, monkeypatch):
    async def fail(*_):
        raise psycopg.OperationalError("down")

    monkeypatch.setattr(db, "search", fail)
    response = ask()
    assert response.status_code == 503 and "error" in response.json()
