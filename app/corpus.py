"""Turn the markdown files in data/docs into chunks, and attach the committed vectors."""

import base64
import hashlib
import json
import logging
import re
import struct
from dataclasses import dataclass
from pathlib import Path

from app import config

log = logging.getLogger("handbook")

MAX_CHARS = 1500
MIN_CHARS = 250
HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*$")


@dataclass
class Chunk:
    doc: str
    title: str
    source: str
    section: str
    text: str
    embedding: list[float] | None = None

    @property
    def embed_input(self) -> str:
        # gemini-embedding-2 takes the document/query distinction as a text prefix.
        return f"title: {self.title} | text: {self.section}\n{self.text}"

    @property
    def key(self) -> str:
        """Content hash. An edited chunk gets a new key, so it can never use a stale vector."""
        return hashlib.sha256(self.embed_input.encode()).hexdigest()[:16]


def _sections(body: str) -> list[tuple[str, str]]:
    """Split on headings and keep the heading path, e.g. 'Types of leave > Annual leave'."""
    path: list[tuple[int, str]] = []
    sections: list[tuple[str, list[str]]] = [("", [])]
    in_code = False
    for line in body.splitlines():
        if line.lstrip().startswith("```"):
            in_code = not in_code
        match = None if in_code else HEADING.match(line)
        if match:
            level = len(match.group(1))
            path = [p for p in path if p[0] < level] + [(level, match.group(2))]
            sections.append((" > ".join(name for _, name in path), []))
        else:
            sections[-1][1].append(line)
    return [(name, "\n".join(lines).strip()) for name, lines in sections if "".join(lines).strip()]


def _split_long(text: str) -> list[str]:
    """Pack whole paragraphs, or whole lines of an oversized paragraph, up to MAX_CHARS."""
    pieces: list[tuple[str, str]] = []  # (separator before the piece, piece)
    for paragraph in re.split(r"\n\s*\n", text):
        lines = [paragraph] if len(paragraph) <= MAX_CHARS else paragraph.split("\n")
        pieces += [("\n" if i else "\n\n", line) for i, line in enumerate(lines)]
    parts, current = [], ""
    for separator, piece in pieces:
        if current and len(current) + len(piece) > MAX_CHARS:
            parts.append(current)
            current = ""
        current = f"{current}{separator}{piece}" if current else piece
    return [*parts, current]


def chunk_document(doc: str, raw: str) -> list[Chunk]:
    header, body = raw.split("\n\n", 1)
    meta = dict(line.split(": ", 1) for line in header.splitlines())

    # A one-line section is a poor search target alone, so it joins the section before it.
    merged: list[tuple[str, str]] = []
    for section, text in _sections(body):
        if merged and len(text) < MIN_CHARS and len(merged[-1][1]) + len(text) < MAX_CHARS:
            name, previous = merged[-1]
            label = section.rsplit(" > ", 1)[-1]
            merged[-1] = (name, f"{previous}\n\n{label}: {text}")
        else:
            merged.append((section, text))

    return [
        Chunk(doc, meta["title"], meta["source"], section or meta["title"], part)
        for section, text in merged
        for part in _split_long(text)
    ]


def load_chunks(docs_dir: Path = config.DOCS_DIR) -> list[Chunk]:
    return [
        chunk
        for path in sorted(docs_dir.glob("*.md"))
        for chunk in chunk_document(path.stem, path.read_text(encoding="utf-8"))
    ]


def save_embeddings(vectors: dict[str, list[float]], path: Path = config.EMBEDDINGS_FILE) -> None:
    packed = {
        key: base64.b64encode(struct.pack(f"<{len(v)}f", *v)).decode()
        for key, v in sorted(vectors.items())
    }
    data = {"model": config.EMBEDDING_MODEL, "dim": config.EMBEDDING_DIM, "vectors": packed}
    path.write_text(json.dumps(data, indent=0), encoding="utf-8")


def read_embeddings(path: Path = config.EMBEDDINGS_FILE) -> dict[str, list[float]]:
    """Return committed vectors by chunk key, or nothing if they are missing or don't match."""
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    if (data["model"], data["dim"]) != (config.EMBEDDING_MODEL, config.EMBEDDING_DIM):
        log.warning("embeddings.json was built for another model or size; ignoring it")
        return {}
    return {
        key: list(struct.unpack(f"<{data['dim']}f", base64.b64decode(value)))
        for key, value in data["vectors"].items()
    }


def attach_embeddings(chunks: list[Chunk], vectors: dict[str, list[float]]) -> int:
    for chunk in chunks:
        chunk.embedding = vectors.get(chunk.key)
    return sum(chunk.embedding is not None for chunk in chunks)
