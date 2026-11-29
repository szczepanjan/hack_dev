import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
SAMPLE_DIR = DATA_DIR / "sample"  # example inputs, not part of the regulation corpus
CHROMA_DIR = Path(os.getenv("CHROMA_DIR", ROOT / "chroma_db"))
COLLECTION = os.getenv("CHROMA_COLLECTION", "procurement_corpus")

EMBED_MODEL = os.getenv("EMBED_MODEL", "BAAI/bge-small-en-v1.5")
# bge models expect this instruction on queries (not on passages).
QUERY_PREFIX = os.getenv("EMBED_QUERY_PREFIX", "Represent this sentence for searching relevant passages: ")

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
# Custom model with the checker instructions and compliance checklist built in (scripts/build_model.py).
BUILT_IN_MODEL = "bidready-defence"
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", BUILT_IN_MODEL)
QUICK_MODEL = "llama3.2:3b"
