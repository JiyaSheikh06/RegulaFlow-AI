"""Builds the regulatory knowledge base from the verified source register.

Run:  python -m rag.ingest
Rebuilds the whole index each time, so it always matches sources.json exactly.
"""
from __future__ import annotations

import hashlib
import re
from urllib.parse import urlparse

from langchain_text_splitters import RecursiveCharacterTextSplitter

from rag.config import CHUNK_OVERLAP, CHUNK_SIZE, COLLECTION_NAME, MIN_CHUNK_CHARS
from rag.embeddings import embed
from rag.pdf_text import clean_pages, extract_pages
from rag.sources import ManifestError, SourceDoc, load_sources, unlisted_pdfs
from rag.store import get_client

BATCH = 256


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40] or "doc"


def build_chunks(doc: SourceDoc) -> tuple[list[dict], dict]:
    raw_pages = extract_pages(doc.file)
    pages = clean_pages(raw_pages)
    sha = hashlib.sha256(doc.file.read_bytes()).hexdigest()
    doc_id = f"{_slug(doc.file.stem)}-{sha[:8]}"

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP, separators=["\n\n", "\n", ". ", " ", ""]
    )
    chunks: list[dict] = []
    for page_number, text in pages:
        for piece in splitter.split_text(text):
            piece = piece.strip()
            if len(piece) < MIN_CHUNK_CHARS:
                continue
            index = len(chunks)
            chunks.append(
                {
                    "id": f"{doc_id}-{index:05d}",
                    "text": piece,
                    "metadata": {
                        "doc_id": doc_id,
                        "title": doc.title,
                        "department": doc.department,
                        "source_url": doc.source_url,
                        "jurisdiction": doc.jurisdiction,
                        "publication_date": doc.publication_date,
                        "effective_date": doc.effective_date,
                        "verification_date": doc.verification_date,
                        "version": doc.version,
                        "file_name": doc.file.name,
                        "file_sha256": sha,
                        "page": page_number,
                        "chunk_index": index,
                    },
                }
            )
    stats = {"pages": len(raw_pages), "text_pages": len(pages), "chunks": len(chunks)}
    return chunks, stats


def main() -> None:
    try:
        docs = load_sources()
    except ManifestError as exc:
        print("Cannot build the knowledge base. Please fix sources.json:")
        for problem in exc.problems:
            print(f"  - {problem}")
        raise SystemExit(1)

    all_chunks: list[dict] = []
    print(f"Processing {len(docs)} document(s)...\n")
    for doc in docs:
        chunks, stats = build_chunks(doc)
        domain = urlparse(doc.source_url).netloc
        print(f"- {doc.title}")
        print(f"    jurisdiction: {doc.jurisdiction} | source website: {domain}")
        print(f"    pages: {stats['pages']} | pages with text: {stats['text_pages']} | chunks: {stats['chunks']}")
        if stats["text_pages"] < stats["pages"]:
            print(f"    WARNING: {stats['pages'] - stats['text_pages']} page(s) have no extractable text "
                  "(scanned images?). They were skipped. OCR is not part of this phase.")
        if not chunks:
            print("    WARNING: no text could be extracted, so this document was NOT added.")
        all_chunks.extend(chunks)

    for name in unlisted_pdfs(docs):
        print(f"\nNote: {name} is in the folder but not in sources.json, so it was ignored.")

    if not all_chunks:
        raise SystemExit("\nNo text was extracted from any document. The existing index was left unchanged.")

    print("\nCreating embeddings (the first run downloads the model)...")
    client = get_client()
    try:
        client.delete_collection(COLLECTION_NAME)
    except Exception:
        pass  # nothing to delete on the first run
    collection = client.create_collection(COLLECTION_NAME, metadata={"hnsw:space": "cosine"})

    for start in range(0, len(all_chunks), BATCH):
        batch = all_chunks[start:start + BATCH]
        texts = [c["text"] for c in batch]
        collection.add(
            ids=[c["id"] for c in batch],
            documents=texts,
            embeddings=embed(texts),
            metadatas=[c["metadata"] for c in batch],
        )

    print(f"\nDone: {len(all_chunks)} chunks from {len(docs)} document(s) stored.")
    print("Please check the 'source website' lines above. Each must be the official site you verified.")


if __name__ == "__main__":
    main()