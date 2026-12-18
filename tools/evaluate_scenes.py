"""Re-decode the included silent clip, with no caption, speech or OCR input."""

import json
from pathlib import Path
import sys
import tempfile
import numpy as np

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from reelkosha import clip, scenes
from reelkosha.storage import LocalIndex

# Synthetic development cases. Each slide lasts six seconds.
QUERIES = [
    ("line chart", 0),
    ("confusion matrix", 6),
    ("bar chart", 12),
    ("scatter plot", 18),
    ("network diagram", 24),
    ("two diverging curves", 0),
    ("blue purple grid of numbers", 6),
    ("columns of different heights", 12),
    ("many small colored dots", 18),
    ("connected circles", 24),
]


def run():
    if not clip.available():
        raise SystemExit("Run python -m reelkosha.clip first.")
    with tempfile.TemporaryDirectory() as temp:
        index = LocalIndex(Path(temp) / "test.db", False)
        scenes.setup(index)
        index.create("evaluation", "Silent example", 30)
        frames = scenes.detect(root / "samples/charts.mp4", 30, [], lambda _: None)
        assert all(v is not None and not m["context"] and not m["ocr"] for m, _, v in frames)
        scenes.commit(index, "evaluation", frames)
        index.state("evaluation", "ready")
        vecs = np.stack([np.frombuffer(v, dtype="<f4") for m, j, v in frames])
        trials = []
        for phrase, expected in QUERIES:
            text = clip.encoder().text([phrase])[0]
            raw = frames[int((vecs @ text).argmax())][0]["start"]
            found = scenes.ranked(index, phrase)["results"]
            top = found[0]["start"] if found else None
            trials.append(dict(query=phrase, expected=expected, image_only=raw, combined=top))
        return {
            "dataset": "Silent synthetic five-slide development clip, 30 seconds. Not a real-world accuracy estimate.",
            "model": clip.VERSION,
            "starts_s": [m["start"] for m, j, v in frames],
            "queries": len(trials),
            "first_hit": {
                mode: sum(t[mode] == t["expected"] for t in trials)
                for mode in ("image_only", "combined")
            },
            "results": trials,
        }


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
