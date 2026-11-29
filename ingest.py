"""Chunk the data/ corpus and embed it into a local ChromaDB collection.

Usage: python ingest.py [--reset]
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

import chromadb
from chromadb.config import Settings
from sentence_transformers import SentenceTransformer

from config import CHROMA_DIR, COLLECTION, DATA_DIR, EMBED_MODEL, SAMPLE_DIR

CHUNK_CHARS = 1200
OVERLAP_CHARS = 200


def parse_front_matter(text: str) -> tuple[dict, str]:
    meta: dict[str, str] = {}
    if text.startswith("---\n"):
        end = text.find("\n---", 4)
        for line in text[4:end].splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip()
        text = text[end + 4 :]
    return meta, text


def split_sections(body: str) -> list[tuple[str, str]]:
    """Split markdown into (heading, text) sections on #, ## and ### headings."""
    sections, heading, buf = [], "", []
    for line in body.splitlines():
        m = re.match(r"^(#{1,3})\s+(.*)", line)
        if m:
            if "".join(buf).strip():
                sections.append((heading, "\n".join(buf).strip()))
            heading, buf = m.group(2).strip(), []
        else:
            buf.append(line)
    if "".join(buf).strip():
        sections.append((heading, "\n".join(buf).strip()))
    return sections


def window(text: str, size: int = CHUNK_CHARS, overlap: int = OVERLAP_CHARS) -> list[str]:
    """Greedy line-aware windows of ~size chars with ~overlap chars carried over."""
    if len(text) <= size:
        return [text]
    lines, chunks, cur = text.splitlines(), [], ""
    for line in lines:
        while len(line) > size:  # very long single line
            head, line = line[:size], line[size - overlap :]
            if cur:
                chunks.append(cur)
                cur = ""
            chunks.append(head)
        if len(cur) + len(line) + 1 > size and cur:
            chunks.append(cur)
            cur = cur[-overlap:].split("\n", 1)[-1] if overlap else ""
        cur = f"{cur}\n{line}" if cur else line
    if cur.strip():
        chunks.append(cur)
    return [c.strip() for c in chunks if c.strip()]


def chunk_file(path: Path) -> list[dict]:
    meta, body = parse_front_matter(path.read_text(encoding="utf-8"))
    title = meta.get("title", path.stem)
    rel = path.relative_to(DATA_DIR).as_posix()
    out = []
    for heading, text in split_sections(body):
        for piece in window(text):
            out.append(
                {
                    "id": f"{rel}::{len(out)}",
                    "text": f"{title}\n{heading}\n\n{piece}" if heading else f"{title}\n\n{piece}",
                    "meta": {
                        "file": rel,
                        "title": title,
                        "section": heading or title,
                        "url": meta.get("url", ""),
                        "doc_type": meta.get("doc_type", ""),
                        "edition": meta.get("edition", ""),
                        "regime": meta.get("regime") or ("dspcr" if path.name.startswith("dspcr_") else "both"),
                    },
                }
            )
    return out


def corpus_files() -> list[Path]:
    return sorted(p for p in DATA_DIR.rglob("*.md") if SAMPLE_DIR not in p.parents)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--reset", action="store_true", help="drop and rebuild the collection (default: rebuild)")
    ap.parse_args()

    chunks = [c for f in corpus_files() for c in chunk_file(f)]
    print(f"{len(corpus_files())} files -> {len(chunks)} chunks; embedding with {EMBED_MODEL} ...")
    model = SentenceTransformer(EMBED_MODEL)
    vectors = model.encode(
        [c["text"] for c in chunks], batch_size=32, show_progress_bar=True, normalize_embeddings=True
    )

    client = chromadb.PersistentClient(path=str(CHROMA_DIR), settings=Settings(anonymized_telemetry=False))
    if COLLECTION in [c.name for c in client.list_collections()]:
        client.delete_collection(COLLECTION)
    col = client.create_collection(COLLECTION, metadata={"hnsw:space": "cosine", "embed_model": EMBED_MODEL})
    for i in range(0, len(chunks), 500):
        batch = chunks[i : i + 500]
        col.add(
            ids=[c["id"] for c in batch],
            documents=[c["text"] for c in batch],
            metadatas=[c["meta"] for c in batch],
            embeddings=vectors[i : i + 500].tolist(),
        )
    print(f"Stored {col.count()} chunks in {CHROMA_DIR} (collection '{COLLECTION}').")


if __name__ == "__main__":
    main()
