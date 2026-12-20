"""Paths and tunable settings for the regulatory knowledge base."""
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

DOCS_DIR = PROJECT_ROOT / "data" / "regulatory_docs"
MANIFEST_PATH = DOCS_DIR / "sources.json"
EVAL_PATH = DOCS_DIR / "eval_questions.json"

# Public regulatory index only. Customer documents must NEVER be stored here.
CHROMA_DIR = PROJECT_ROOT / "data" / "chroma" / "regulatory"
COLLECTION_NAME = "regulatory_kb"

EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"

CHUNK_SIZE = 1000
CHUNK_OVERLAP = 150
MIN_CHUNK_CHARS = 60

TOP_K = 5
# Cosine distance cut-off (0 = identical, 2 = opposite). Passages further away than
# this are treated as "not relevant". 0.65 is only a STARTING value: calibrate it with
# `python -m scripts.ask "<question>" --retrieval-only` on your own documents.
MAX_DISTANCE = 0.65

NOT_PROVIDED = "Not provided"