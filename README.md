# Handbook Q&A

Ask a question about an employee handbook and get a short answer written by Gemini, with the
passages it came from. If the documents do not hold the answer, the app says so. If Gemini is
slow, down or rate limited, it shows the closest passages it can find, or says that search is limited.

The documents are 33 pages of the [GSA TTS Handbook](https://github.com/18F/handbook), a U.S.
government handbook released into the public domain (CC0). They cover leave, travel, equipment,
security and performance reviews. I chose them because internal policy questions are a common
first use of a system like this, and because it is easy to check whether an answer is right.

The design and the reasons behind it are in [ARCHITECTURE.md](ARCHITECTURE.md).

## Setup

You need Docker with Compose, and a Gemini API key from
[Google AI Studio](https://aistudio.google.com/apikey).

```bash
cp .env.example .env      # then set GEMINI_API_KEY in .env
docker compose up --build
```

Open <http://localhost:8000>. If port 8000 is taken, set `APP_PORT` in `.env`.

You can also skip the file: `GEMINI_API_KEY=your-key docker compose up --build`.

## Questions to try

| Question | What you should see |
|---|---|
| How many hours of annual leave can I carry over to next year? | 240 hours, citing "Leave types" |
| I clicked a link in a phishing email. What should I do? | Steps, citing "Security incidents" |
| Can I bring my dog to the office? | "The documents do not contain an answer to this question." |

## Checks

With the app running:

```bash
docker compose exec app python -m scripts.evaluate    # 27 questions, 8 with no answer in the documents
docker compose exec app python -m scripts.benchmark   # time in each step, success rate, tokens
docker compose exec app python -m scripts.compare_retrieval   # keyword, vector and hybrid search
```

The first two pause between questions to stay under free-tier limits. The questions include reworded and
Chinese ones, some that need two passages, and prompt injection. The third repeats the comparison behind
the choice of vector search, on 22 questions, and only calls the embedding model. Saved outputs are in
`eval/results/`.

To see how the app behaves when Gemini fails, run it against a fake Gemini that needs no key:

```bash
docker compose -f docker-compose.yml -f tests/compose.drill.yml up --build
```

Leave it running, and choose a failure from a second terminal:

```bash
curl -X POST localhost:9000/mode/rate_limited    # or slow, down, down_once, bad_key, bad_citation, ok
```

When you are done, stop it with the same `-f` options, so that the fake Gemini is removed too:

```bash
docker compose -f docker-compose.yml -f tests/compose.drill.yml down
```

## Changing the documents

Put markdown files in `data/docs`. Each starts with a `title:` line, a `source:` line and a
blank line. Then rebuild the vectors, or normal search will miss the new text. They are committed so that
starting the app uses no quota:

```bash
docker compose build
docker compose run --rm --no-deps -u root -v "$PWD/data:/app/data" app python -m scripts.embed_corpus
```

## Layout

| Path | Contents |
|---|---|
| `app/main.py` | HTTP routes and startup |
| `app/rag.py` | One question from start to finish |
| `app/gemini.py` | All calls to Gemini: deadlines, retry, fallback model, prompt |
| `app/db.py` | Table definition, vector search and the keyword fallback |
| `app/corpus.py` | Splitting documents into chunks, reading the committed vectors |
| `app/static/index.html` | The web page |
| `data/` | Documents and their vectors |
| `scripts/` | Evaluation, benchmark, search comparison, document preparation |
| `eval/` | Questions with their evidence, and saved results |
| `tests/` | Tests and the fake Gemini |
