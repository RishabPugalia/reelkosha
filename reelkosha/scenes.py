"""Visual chapters, pixel changes and offline image/text retrieval.

Store one JPEG per visual chapter. Frames have a separate ID space (negative
within a video), so adding the index never renumbers existing transcript cues.
"""

from __future__ import annotations

import base64
import json
import logging
import re
from bisect import bisect_left
from contextlib import closing
from difflib import unified_diff
from io import BytesIO
from pathlib import Path

import numpy as np

from . import clip
from .media import reader
from .search import STOP, role, words

LOG = logging.getLogger(__name__)
SAMPLES = Path(__file__).resolve().parents[1] / "samples"
MAX_FRAMES = 480


def keyframes(path, duration, progress):
    """Compare each sampled image to the last retained frame, including local text edits."""
    anchor = None
    last, mark, report, count = -1e4, 0, -1, 0
    gap = max(1.0, duration / MAX_FRAMES)
    with reader(path) as f:
        stream = f.streams.video[0]
        offset = float((stream.start_time or 0) * stream.time_base)
        for frame in f.decode(stream):
            if frame.time is None:
                continue
            t = max(0.0, frame.time - offset)
            if t + 0.001 < mark or t >= duration:
                continue
            mark = t + 0.5
            pct = int(100 * t / duration)
            if pct >= report + 3:
                progress(f"Detecting scenes · {pct}%")
                report = pct
            if t - last + 0.001 < gap or count >= MAX_FRAMES:
                continue
            view = frame.to_ndarray(format="rgb24", width=192, height=108).astype(np.int16)
            change = None
            if anchor is not None:
                delta = np.abs(view - anchor).max(axis=-1)
                changed = delta > 24
                fraction = changed.mean()
                strongest = changed.reshape(9, 12, 12, 16).mean(axis=(1, 3)).max()
                # Reject compression noise and cursors. Local changes count even
                # when most of the screen stays still (e.g. a new console line).
                if fraction < 0.012 and not (strongest >= 0.16 and fraction >= 0.002):
                    continue
                change = round(100 * float(fraction), 1)
            rgb = frame.to_image().convert("RGB")
            rgb.thumbnail((1280, 960))
            anchor, last, count = view, t, count + 1
            yield round(t, 4), rgb, change
    if not count:
        raise ValueError("No video frames with usable timestamps.")


def jpeg(rgb):
    buffer = BytesIO()
    rgb.save(buffer, "JPEG", quality=88, subsampling=0)
    return buffer.getvalue()


def diff_lines(before, after):
    if not before or not after:
        return ""
    return "\n".join(
        line
        for line in list(unified_diff(before.splitlines(), after.splitlines(), n=0, lineterm=""))[
            2:
        ]
        if line.startswith(("+", "-"))
    )[:900]


def detect(path, duration, cues, progress, read_screen=None):
    """Materialize a bounded number of compressed images, never a decoded video."""
    frames = []
    model = None
    if clip.available():
        try:
            model = clip.encoder()
        except Exception:
            LOG.exception("CLIP failed to load. Continuing with visual chapters.")
    previous = ""
    for t, rgb, change in keyframes(path, duration, progress):
        vec = None
        label = "Scene"
        if model:
            try:
                feat = model.image(rgb)
                label = model.classify(feat)
                vec = feat.astype("<f4").tobytes()
            except Exception:
                LOG.exception("Image embedding failed")
                model = None
        screen = ""
        if read_screen:
            try:
                screen = read_screen(rgb)
            except Exception:
                LOG.exception("OCR failed. Continuing with images.")
                read_screen = None
        item = {
            "start": t,
            "end": duration,
            "label": label,
            "change": change,
            "ocr": screen,
            "diff": diff_lines(previous, screen),
        }
        previous = screen
        if frames:
            frames[-1][0]["end"] = t
        frames.append((item, jpeg(rgb), vec))
    ordered = sorted(cues, key=lambda c: c.start)
    times = [c.start for c in ordered]
    for ordinal, (item, _, _) in enumerate(frames):
        i = bisect_left(times, item["start"])
        overlapping = [
            c
            for c in ordered[max(0, i - 4) : bisect_left(times, item["end"])]
            if c.end > item["start"]
        ]
        speech = next((c.text for c in overlapping if c.source != "screen"), "")
        if not item["ocr"]:
            item["ocr"] = next((c.text for c in overlapping if c.source == "screen"), "")
        if not item["diff"] and ordinal:
            item["diff"] = diff_lines(frames[ordinal - 1][0]["ocr"], item["ocr"])
        item["context"] = speech[:420]
        item["stage"] = role(speech or item["ocr"])
        snippet = (speech or item["ocr"]).split("\n")[0]
        heading = re.split(r"(?<=[.?!])\s+", snippet)[0].strip().rstrip(".")
        item["heading"] = (heading[:77] + "…" if len(heading) > 80 else heading) or (
            item["label"] if item["label"] != "Scene" else f"Scene {ordinal + 1}"
        )
    return frames


def save_samples(key, frames):
    folder = SAMPLES / "scenes" / key
    folder.mkdir(exist_ok=True, parents=True)
    manifest = []
    for i, (info, img, vec) in enumerate(frames):
        (folder / f"{i}.jpg").write_bytes(img)
        manifest.append(
            {"meta": info, "embedding": base64.b64encode(vec).decode() if vec else None}
        )
    (folder / "index.json").write_text(
        json.dumps({"encoder": clip.VERSION, "frames": manifest}, indent=2), encoding="utf8"
    )


def sample_frames(key):
    folder = SAMPLES / "scenes" / key
    data = json.loads((folder / "index.json").read_text(encoding="utf8"))
    return [
        (
            row["meta"],
            (folder / f"{i}.jpg").read_bytes(),
            base64.b64decode(row["embedding"])
            if row["embedding"] and data["encoder"] == clip.VERSION
            else None,
        )
        for i, row in enumerate(data["frames"])
    ]


def setup(store):
    store.execute(
        """CREATE TABLE IF NOT EXISTS scenes(
         video_id TEXT NOT NULL REFERENCES videos(id) ON DELETE CASCADE, ordinal INTEGER NOT NULL,
         at_sec DOUBLE PRECISION NOT NULL, meta TEXT NOT NULL, jpeg BYTEA NOT NULL,
         embedding BYTEA, encoder TEXT, PRIMARY KEY(video_id,ordinal))""",
        (),
    )


def commit(store, key, frames):
    with closing(store.connect()) as db, db:
        db.execute(store.placeholder("DELETE FROM scenes WHERE video_id=?"), (key,))
        sql = store.placeholder(
            "INSERT INTO scenes(video_id,ordinal,at_sec,meta,jpeg,embedding,encoder) VALUES(?,?,?,?,?,?,?)"
        )
        for i, (item, jpg, vec) in enumerate(frames):
            db.execute(
                sql,
                (key, i, item["start"], json.dumps(item), jpg, vec, clip.VERSION if vec else None),
            )


def picture(store, key, n):
    rows = store.rows("SELECT jpeg FROM scenes WHERE video_id=? AND ordinal=?", (key, n))
    return bytes(rows[0]["jpeg"]) if rows else None


def attach(store, hits):
    """Look up the chapter covering each transcript cue, in one round trip."""
    if not hits:
        return
    keys = sorted({h["video_id"] for h in hits})
    markers = ",".join("?" for _ in keys)
    rows = store.rows(
        "SELECT video_id,ordinal,at_sec FROM scenes WHERE video_id IN ("
        + markers
        + ") ORDER BY video_id,at_sec",
        keys,
    )
    by_video = {}
    for r in rows:
        by_video.setdefault(r["video_id"], []).append(r)
    for h in hits:
        available = by_video.get(h["video_id"], [])
        i = bisect_left(available, h["start"] + 0.001, key=lambda r: r["at_sec"]) - 1
        if i >= 0:
            h.update(frame=available[i]["ordinal"], frame_time=available[i]["at_sec"])


def project(key, title, ordinal, meta):
    return dict(
        meta,
        id=-(ordinal + 1),
        frame=ordinal,
        frame_time=meta["start"],
        video_id=key,
        title=title,
        source="visual",
        text=meta["heading"],
    )


def get(store, key, n):
    rows = store.rows(
        """SELECT s.meta, v.title FROM scenes s JOIN videos v ON v.id=s.video_id
    WHERE s.video_id=? AND s.ordinal=? AND v.status='ready'""",
        (key, n),
    )
    if rows:
        return project(key, rows[0]["title"], n, json.loads(rows[0]["meta"]))


ALIASES = {
    "dots": "scatter",
    "lines": "line",
    "matrix": "matrix",
    "graph": "chart",
    "graphs": "chart",
    "curves": "line",
    "curve": "line",
    "heatmap": "matrix",
    "bars": "bar",
    "nodes": "network",
    "scatterplot": "scatter",
    "console": "terminal",
    "programming": "code",
    "plots": "plot",
    "charts": "chart",
}


def tokens(text):
    return {
        ALIASES.get(w, w)
        for w in words(text)
        if w not in STOP
        and w not in {"shows", "shown", "screen", "frame", "visual", "image", "scene", "appears"}
    }


def ranked(store, query="", video="", offset=0, limit=80):
    """Late fusion of CLIP cosine with inferred class, screen text and aligned captions."""
    args = []
    extra = ""
    if video:
        extra = " AND v.id=?"
        args.append(video)
    q = query.strip()
    vector = None
    if q and clip.available():
        try:
            vector = clip.encoder().text([q])[0]
        except Exception:
            LOG.exception("CLIP query failed")
    base = " FROM scenes s JOIN videos v ON v.id=s.video_id WHERE v.status='ready'" + extra
    total = store.rows("SELECT count(*) AS n" + base, args)[0]["n"]
    suffix = " ORDER BY v.sample,CASE WHEN v.sample=0 THEN -v.created END,CASE WHEN v.id='charts' THEN 0 ELSE 1 END,v.title,v.id,s.ordinal"
    if not q:
        suffix += " LIMIT ? OFFSET ?"
        args.extend([limit, offset])
    cols = "s.video_id,v.title,s.ordinal,s.meta" + (
        ",s.embedding,s.encoder" if vector is not None else ""
    )
    rows = store.rows("SELECT " + cols + base + suffix, args)
    terms = tokens(q)
    if "scatter" in terms:
        terms.discard("chart")
    if "line" in terms or "bar" in terms:
        terms.discard("chart")
    matches = []
    for row in rows:
        h = project(row["video_id"], row["title"], row["ordinal"], json.loads(row["meta"]))
        if not q:
            matches.append((0, h))
            continue
        label, ocr, spoken = [
            len(terms & tokens(h[field])) for field in ("label", "ocr", "context")
        ]
        sim = None
        if vector is not None and row["embedding"] and row["encoder"] == clip.VERSION:
            sim = float(vector @ np.frombuffer(row["embedding"], dtype="<f4"))
        common = label + ocr + spoken
        title_terms = terms & tokens(h["title"])
        if not common and (sim is None or sim < 0.235):
            continue
        score = (sim or 0.15) + 0.072 * min(3, label) + 0.05 * min(3, ocr) + 0.044 * min(3, spoken)
        if common:
            score += 0.055 * len(title_terms)
        if "error" in terms and h["stage"] == "error":
            score += 0.08
        h["match"] = (
            "Screen text"
            if ocr
            else "Visual label"
            if label
            else "Transcript"
            if spoken
            else "Image similarity"
        )
        matches.append((score, h))
    if q:
        matches.sort(key=lambda a: -a[0])
        if matches:
            explicit = [pair for pair in matches if pair[1]["match"] != "Image similarity"]
            if explicit:
                matches = [
                    pair
                    for pair in matches
                    if pair[1]["match"] != "Image similarity" or pair[0] > explicit[0][0]
                ]
            else:
                # Weak image-only matches are suggestions, never verified facts.
                floor = matches[0][0] - 0.014
                matches = [pair for pair in matches if pair[0] >= floor][:5]
        total = len(matches)
        matches = matches[offset : offset + limit]
    return {
        "results": [h for _, h in matches],
        "total": total,
        "has_more": offset + len(matches) < total,
    }
