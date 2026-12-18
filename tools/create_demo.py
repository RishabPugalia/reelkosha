"""Create a single offline HTML file from the compiled interface and demo clips."""

import base64
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from reelkosha.search import NOISE, ROLE_WORDS, Index, captions
from reelkosha.scenes import sample_frames, project, ALIASES

samples = ROOT / "samples"
dist = ROOT / "frontend" / "dist"
assets = dist / "assets"


def embed(path, mime):
    return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode()


def create(output):
    media = {"logo": embed(dist / "mark.svg", "image/svg+xml")}
    hits = []
    scenes = []
    with tempfile.TemporaryDirectory() as tmp:
        index = Index(Path(tmp) / "demo.db")
        for record in json.loads((samples / "index.json").read_text()):
            vid, title, duration = record["id"], record["title"], record["duration"]
            index.create(vid, title, duration, sample=True)
            if not record.get("silent"):
                index.complete(vid, captions((samples / (vid + ".vtt")).read_bytes(), duration))
            else:
                index.state(vid, "ready")
            for i, (info, _, _) in enumerate(sample_frames(vid)):
                scenes.append(project(vid, title, i, info))
                media[f"{vid}-frame-{i}"] = embed(
                    samples / "scenes" / vid / f"{i}.jpg", "image/jpeg"
                )
            media[vid + "-play"] = embed(samples / (vid + ".mp4"), "video/mp4")
            media[vid + "-poster"] = embed(samples / (vid + ".jpg"), "image/jpeg")
            for cue in index.moments(vid):
                hits.append(dict(cue, title=title))
                key = vid + "-" + str(int(cue["start"]))
                if (samples / (key + ".jpg")).is_file():
                    media[key] = embed(samples / (key + ".jpg"), "image/jpeg")
        scenes.sort(key=lambda x: (x["video_id"] != "charts", x["title"], x["frame"]))
        answers = json.loads((samples / "answers.json").read_text(encoding="utf8"))
        for hit in hits + [s for a in answers for s in a["sources"]]:
            scene = next(
                (
                    s
                    for s in scenes
                    if s["video_id"] == hit["video_id"] and s["start"] <= hit["start"] < s["end"]
                ),
                None,
            )
            if scene:
                hit.update(frame=scene["frame"], frame_time=scene["start"])
        if (samples / "visual-answers.json").is_file():
            answers += json.loads((samples / "visual-answers.json").read_text(encoding="utf8"))
        payload = {
            "media": media,
            "videos": [{k: v for k, v in row.items() if k != "created"} for row in index.videos()],
            "hits": hits,
            "answers": answers,
            "scenes": scenes,
            "aliases": ALIASES,
            "noise": sorted(NOISE),
            "stages": {k: sorted(v) for k, v in ROLE_WORDS.items()},
        }
    css = next(assets.glob("*.css")).read_text(encoding="utf8")
    js = next(assets.glob("*.js")).read_text(encoding="utf8")
    font = next(assets.glob("*.woff2"))
    css = css.replace("/assets/" + font.name, embed(font, "font/woff2"))
    notices = (ROOT / "THIRD_PARTY_NOTICES.txt").read_text(encoding="utf8").replace("--", "––")
    body = json.dumps(payload).replace("<", r"\u003c")
    output.write_text(
        f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; media-src data:; style-src 'unsafe-inline'; font-src data:; script-src 'unsafe-inline'">
    <title>ReelKosha V3 · Visual search</title><style>{css}</style>
    </head><body style="margin:0"><div id="root"></div><script>window.rkSample={body}</script>
    <script>{js}</script><!--{notices}--></body></html>""",
        encoding="utf8",
    )


if __name__ == "__main__":
    create(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "ReelKosha-V3-Demo.html")
