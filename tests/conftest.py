"""Make `src` importable when running pytest from the project root."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Unit tests use fake LLMs: keep them out of the real usage ledger.
os.environ["CRYPTORAG_LEDGER"] = "0"
