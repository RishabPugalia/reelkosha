"""Record visual search results, optionally with a configured vision model."""

from pathlib import Path
import json
import sys
import tempfile

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from reelkosha import scenes, vision
from reelkosha.storage import LocalIndex

if __name__ == "__main__":
    if not scenes.clip.available():
        raise SystemExit("Run python -m reelkosha.clip first.")
    results = []
    with tempfile.TemporaryDirectory() as temp:
        store = LocalIndex(Path(temp) / "demo.sqlite", False)
        scenes.setup(store)
        for item in json.loads((root / "samples/index.json").read_text()):
            key = item["id"]
            store.create(key, item["title"], item["duration"], sample=True)
            store.state(key, "ready")
            scenes.commit(store, key, scenes.sample_frames(key))
        questions = [
            "Where is the confusion matrix displayed?",
            "Show me the scatter plot.",
            "Where is the network diagram?",
        ]
        for q in questions:
            data = vision.answer(store, q, "", "")
            print(
                q,
                data["mode"],
                data["claims"],
                data["notice"],
                data["sources"][0]["start"],
                flush=True,
            )
            if data["mode"] in {"frames", "vision"}:
                data.pop("session", None)
                results.append(dict(question=q, **data))
        if results:
            (root / "samples/visual-answers.json").write_text(
                json.dumps(results, indent=2), encoding="utf8"
            )
