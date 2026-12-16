"""Record real responses from the bundled library for a clearly labelled offline preview."""

import json
import os
import sys
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
os.environ.pop("REELKOSHA_DATABASE_URL", None)
os.environ["REELKOSHA_SEARCH"] = "hybrid"
os.environ["REELKOSHA_LLM"] = "gguf"
from fastapi.testclient import TestClient

from reelkosha.app import build

EXAMPLES = [
    "What caused the KeyError in pandas, and how was it fixed?",
    "Did the fix work when they ran it again?",
    "Compare the KeyError fixes in both videos.",
    "How do I safely read an absent field from a mapping?",
    "What was done to clean up whitespace in the spreadsheet headers?",
    "How can I keep track of both positions and values while iterating?",
    "How do I train a neural network?",
]
if __name__ == "__main__":
    records = []
    session = ""
    with tempfile.TemporaryDirectory() as d, TestClient(build(Path(d))) as c:
        for i, q in enumerate(EXAMPLES):
            payload = {"question": q}
            if i == 1:
                payload["session"] = session
            r = c.post("/api/ask", headers={"X-ReelKosha": "local"}, json=payload)
            r.raise_for_status()
            data = r.json()
            if i == 0:
                session = data["session"]
            data.pop("session")
            print(q, data["mode"], [r["id"] for r in data["sources"]], data["claims"], flush=True)
            records.append(dict(question=q, **data))
    (root / "samples" / "answers.json").write_text(
        json.dumps(records, indent=2, ensure_ascii=False), encoding="utf8"
    )
