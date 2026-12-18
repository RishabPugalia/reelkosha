"""Compare keyword and hybrid retrieval on labelled sample questions."""

import json
import statistics
import sys
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from reelkosha.models import cached
from reelkosha.retrieve import retrieve
from reelkosha.search import Cue, captions
from reelkosha.storage import LocalIndex


def score(store, questions, hybrid):
    correct = 0
    reciprocal = []
    errors = []
    empty = 0
    failures = []
    for q, vid, stamp, stage in questions:
        hits = retrieve(store, q) if hybrid else store.search(q)
        if vid is None:
            empty += int(not hits)
            if hits:
                failures.append(q)
            continue
        ranks = [
            i
            for i, h in enumerate(hits, 1)
            if h["video_id"] == vid and abs(h["start"] - stamp) < 0.5 and h["stage"] == stage
        ]
        reciprocal.append(1 / ranks[0] if ranks and ranks[0] <= 5 else 0)
        if ranks and ranks[0] == 1:
            correct += 1
        else:
            failures.append(q)
        if hits and hits[0]["video_id"] == vid:
            errors.append(abs(hits[0]["start"] - stamp))
    return {
        "first_hit": correct,
        "answerable": len(reciprocal),
        "MRR_at_5": round(statistics.mean(reciprocal), 3),
        "abstained_correctly": empty,
        "unanswerable": len(questions) - len(reciprocal),
        "timed_hits_in_correct_video": len(errors),
        "mean_timestamp_error_for_correct_video_s": round(statistics.mean(errors), 3)
        if errors
        else None,
        "misses": failures,
    }


def run():
    if not cached():
        raise SystemExit("Run python -m reelkosha.models before evaluating.")
    with tempfile.TemporaryDirectory() as d:
        store = LocalIndex(Path(d) / "test.db", True)
        for v in json.loads((root / "samples/index.json").read_text()):
            if v.get("silent"):
                continue
            key = v["id"]
            store.create(key, v["title"], v["duration"], sample=True)
            store.complete(key, captions((root / f"samples/{key}.vtt").read_bytes(), v["duration"]))
        questions = [
            row
            for f in ("questions.json", "v2_questions.json")
            for row in json.loads((root / "tests" / f).read_text())
        ]
        result = {
            "development_videos": {
                "keyword": score(store, questions, False),
                "hybrid": score(store, questions, True),
            }
        }
        extra = json.loads(
            (root / "evaluation/additional-captions.json").read_text(encoding="utf8")
        )
        additional = LocalIndex(Path(d) / "additional.db", True)
        for key, lines in extra["lessons"].items():
            additional.create(key, key, len(lines) * 10, sample=True)
            additional.complete(
                key, [Cue(i * 10, i * 10 + 10, line) for i, line in enumerate(lines)]
            )
        result["additional_captions"] = {
            name: score(additional, extra["questions"], name == "hybrid")
            for name in ("keyword", "hybrid")
        }
        return result


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
