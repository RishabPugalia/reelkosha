"""Run one process per data directory. The upload queue has one worker."""

from __future__ import annotations

import json
import os
import shutil
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from . import clip, scenes, vision

from .chat import Ask, Conversations
from .generate import provider
from .media import features, index_upload, probe, reindex_visual
from .retrieve import retrieve
from .search import captions
from .storage import open_index

ROOT = Path(__file__).resolve().parent.parent
SAMPLES = ROOT / "samples"
STATIC = ROOT / "frontend" / "dist"
MAX_UPLOAD = 1024**3


def build(data_dir: Path | None = None):
    home = data_dir or Path(os.environ.get("REELKOSHA_DATA", ROOT / "data"))
    uploads = home / "uploads"

    @asynccontextmanager
    async def lifespan(app):
        uploads.mkdir(parents=True, exist_ok=True)
        store = app.state.index = open_index(home)
        app.state.chat = Conversations(store)
        scenes.setup(store)
        for item in json.loads((SAMPLES / "index.json").read_text()):
            key = item["id"]
            existing = store.video(key)
            if not existing:
                store.create(key, item["title"], item["duration"], sample=True)
            if not store.rows("SELECT 1 FROM scenes WHERE video_id=? LIMIT 1", (key,)):
                scenes.commit(store, key, scenes.sample_frames(key))
            if item.get("silent"):
                store.state(key, "ready")
            elif not existing or existing["status"] != "ready":
                store.complete(
                    key,
                    captions((SAMPLES / f"{key}.vtt").read_bytes(), item["duration"]),
                )
        with ThreadPoolExecutor(max_workers=1, thread_name_prefix="reelkosha") as pool:
            app.state.pool = pool
            app.state.visual_jobs = {}
            # Upgrade old uploads lazily. Frame rows are committed together.
            for row in store.videos():
                if row["sample"] or row["status"] != "ready":
                    continue
                key = row["id"]
                old = store.rows("SELECT encoder FROM scenes WHERE video_id=? LIMIT 1", (key,))
                if not old or (clip.available() and old[0]["encoder"] != clip.VERSION):
                    app.state.visual_jobs[key] = pool.submit(
                        reindex_visual, store, key, uploads / (key + row["ext"]), row["duration"]
                    )
            yield

    app = FastAPI(title="ReelKosha", version="0.3.0", lifespan=lifespan)

    @app.middleware("http")
    async def local_writes(request: Request, call_next):
        if request.method in {"DELETE", "POST", "PUT", "PATCH"}:
            # Browser clients must make same-origin writes. No CORS enabled.
            if request.headers.get("x-reelkosha") != "local":
                return JSONResponse({"detail": "Send the X-ReelKosha: local header."}, 403)
            if int(request.headers.get("content-length", "0")) > MAX_UPLOAD + 6 * 1024**2:
                return JSONResponse({"detail": "The maximum video size is 1 GiB."}, 413)
        return await call_next(request)

    def lookup(key):
        item = app.state.index.video(key)
        if item is None:
            raise HTTPException(404, "Video not found.")
        return item

    @app.get("/api/library")
    def library():
        videos = app.state.index.videos()
        counts = {
            r["video_id"]: r["n"]
            for r in app.state.index.rows(
                "SELECT video_id,count(*) AS n FROM scenes GROUP BY video_id"
            )
        }
        for v in videos:
            v["frames"] = counts.get(v["id"], 0)
            job = app.state.visual_jobs.get(v["id"])
            if job and not job.done():
                v["indexing_frames"] = True
                v["note"] = "Adding visual scenes. You can still search the transcript."
        return {
            "videos": videos,
            "features": {
                **features(),
                "clip": clip.available(),
                "vision": vision.model(),
                "retrieval": "hybrid" if app.state.index.semantic else "keyword",
                "database": app.state.index.backend,
                "llm": provider(),
            },
        }

    @app.get("/api/scenes")
    def visual_search(
        q: str = Query("", max_length=300),
        video: str = Query("", max_length=64),
        offset: int = Query(0, ge=0),
        limit: int = Query(80, ge=1, le=480),
    ):
        if video:
            lookup(video)
        return scenes.ranked(app.state.index, q, video, offset, limit)

    @app.get("/api/videos/{key}/frames/{n}")
    def screenshot(key: str, n: int):
        item = lookup(key)
        data = scenes.picture(app.state.index, key, n) if item["status"] == "ready" else None
        if not data:
            raise HTTPException(404, "Frame not found.")
        return Response(
            content=data, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=120"}
        )

    @app.post("/api/inspect")
    def inspect(body: vision.Inspect):
        lookup(body.video)
        try:
            return vision.inspect(app.state.index, body)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.get("/api/search")
    def search(
        mode: Literal["hybrid", "keyword"] = "keyword",
        q: str = Query(min_length=1, max_length=300),
        video: str = "",
        source: Literal["", "screen", "speech", "captions"] = "",
    ):
        hits = (
            retrieve(app.state.index, q, video, source, 101)
            if mode == "hybrid"
            else app.state.index.search(q, video, source, 101)
        )
        scenes.attach(app.state.index, hits[:100])
        return {"results": hits[:100], "has_more": len(hits) > 100}

    @app.post("/api/ask")
    def ask(body: Ask):
        if body.video:
            lookup(body.video)
        if body.visual or (body.visual is None and vision.visual_query(body.question)):
            return vision.answer(app.state.index, body.question, body.video, "")
        response = app.state.chat.ask(body)
        scenes.attach(app.state.index, response["sources"])
        return response

    @app.get("/api/videos/{key}/moments")
    def moments(key: str):
        lookup(key)
        return app.state.index.moments(key)

    @app.get("/api/videos/{key}/{asset}")
    def media(
        key: str,
        asset: Literal["play", "poster"],
        at: float | None = Query(None, ge=0, le=7200),
    ):
        item = lookup(key)
        base = SAMPLES if item["sample"] else uploads
        target = base / (key + (item["ext"] if asset == "play" else ".jpg"))
        if asset == "poster" and item["sample"] and at is not None:
            still = SAMPLES / f"{key}-{int(at)}.jpg"
            if still.is_file():
                target = still
        if not target.is_file():
            raise HTTPException(404, "This video file is no longer available.")
        return FileResponse(target, headers={"X-Content-Type-Options": "nosniff"})

    @app.post("/api/videos", status_code=202)
    def upload(
        video: Annotated[UploadFile, File()],
        subtitle: Annotated[UploadFile | None, File()] = None,
        title: str = Form("", max_length=140),
        method: Literal["speech", "captions", "screen", "visual"] = Form("speech"),
        screen: bool = Form(False),
    ):
        cap = features()
        name = Path(video.filename or "video")
        ext = name.suffix.lower()
        if ext not in {".mp4", ".webm"}:
            raise HTTPException(422, "Choose an MP4 or WebM video.")
        if method == "speech" and not cap["speech"]:
            raise HTTPException(422, "Install faster-whisper or choose captions.")
        if (method == "screen" or screen) and not cap["ocr"]:
            raise HTTPException(
                422, "Install Tesseract with English language data for screen indexing."
            )
        if method == "captions" and not subtitle:
            raise HTTPException(422, "Select an SRT or WebVTT file.")
        if (video.size or 0) > MAX_UPLOAD or (subtitle and (subtitle.size or 0) > 5 * 1024**2):
            raise HTTPException(413, "Keep videos under 1 GiB and captions under 5 MiB.")
        key = uuid4().hex
        target, poster = uploads / (key + ext), uploads / (key + ".jpg")
        try:
            with target.open("xb") as out:
                shutil.copyfileobj(video.file, out, length=1024**2)
            duration, audio = probe(target, poster)
            if method == "speech" and not audio:
                raise ValueError("There is no audio track. Use visual scenes or captions.")
            data = subtitle.file.read() if method == "captions" else None
            if data is not None:
                captions(data, duration)
            app.state.index.create(key, title.strip() or name.stem[:140], duration, ext)
        except Exception as exc:
            target.unlink(missing_ok=True)
            poster.unlink(missing_ok=True)
            if isinstance(exc, ValueError):
                raise HTTPException(422, str(exc)) from exc
            raise
        app.state.pool.submit(
            index_upload,
            app.state.index,
            key,
            target,
            duration,
            data,
            "only" if method == "screen" else screen,
            method == "visual",
        )
        return {"id": key}

    @app.delete("/api/videos/{key}")
    def remove(key: str):
        item = lookup(key)
        if item["sample"] or item["status"] not in ("ready", "failed"):
            raise HTTPException(409, "Only finished or failed uploads can be removed.")
        for ext in (item["ext"], ".jpg"):
            (uploads / (key + ext)).unlink(missing_ok=True)
        app.state.index.execute("DELETE FROM videos WHERE id=?", (key,))
        app.state.chat.forget(key)
        return {"removed": key}

    if STATIC.is_dir():
        app.mount("/", StaticFiles(directory=STATIC, html=True), name="ui")
    return app


app = build()
