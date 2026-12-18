"""Regenerate bundled frame evidence. Requires CLIP and Tesseract."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from reelkosha.scenes import detect, save_samples, SAMPLES
from reelkosha.media import ocr_frame
from reelkosha.search import captions
from reelkosha.clip import available

if __name__ == "__main__":
    if not available():
        raise SystemExit("Run python -m reelkosha.clip first.")
    for v in json.loads((SAMPLES / "index.json").read_text()):
        key = v["id"]
        silent = v.get("silent")
        cues = [] if silent else captions((SAMPLES / (key + ".vtt")).read_bytes(), v["duration"])
        frames = detect(
            SAMPLES / (key + ".mp4"),
            v["duration"],
            cues,
            lambda _: None,
            None if silent else ocr_frame,
        )
        assert all(f[2] is not None and (silent or f[0]["ocr"]) for f in frames)
        save_samples(key, frames)
        print(key, [(m["start"], m["label"]) for m, _, _ in frames])
