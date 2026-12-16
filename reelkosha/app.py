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
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .chat import Ask, Conversations
from .generate import provider
from .media import features, index_upload, probe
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
        for item in json.loads((SAMPLES / "index.json").read_text()):
            key = item["id"]
            existing = store.video(key)
            if not existing:
                store.create(key, item["title"], item["duration"], sample=True)
            if not existing or existing["status"] != "ready":
                store.complete(
                    key,
                    captions((SAMPLES / f"{key}.vtt").read_bytes(), item["duration"]),
                )
        with ThreadPoolExecutor(max_workers=1, thread_name_prefix="reelkosha") as pool:
            app.state.pool = pool
            yield

    app = FastAPI(title="ReelKosha", version="0.2.0", lifespan=lifespan)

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
        return {
            "videos": app.state.index.videos(),
            "features": {
                **features(),
                "retrieval": "hybrid" if app.state.index.semantic else "keyword",
                "database": app.state.index.backend,
                "llm": provider(),
            },
        }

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
        return {"results": hits[:100], "has_more": len(hits) > 100}

    @app.post("/api/ask")
    def ask(body: Ask):
        if body.video:
            lookup(body.video)
        return app.state.chat.ask(body)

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
        method: Literal["speech", "captions", "screen"] = Form("speech"),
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
                raise ValueError("There is no audio track. Use captions or screen text.")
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
