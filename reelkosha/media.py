"""Local video decoding, speech recognition and sampled screen text."""

from __future__ import annotations

import os
import shutil
import subprocess
from difflib import SequenceMatcher
from functools import lru_cache
from importlib.util import find_spec
from io import BytesIO
from pathlib import Path

import av

from .search import Cue, captions


def features():
    return {
        "speech": find_spec("faster_whisper") is not None,
        "ocr": bool(shutil.which("tesseract")),
        "model": Path(os.getenv("REELKOSHA_MODEL", "tiny.en")).name,
    }


def reader(path):
    # Explicit demuxer avoids treating text uploads as playlists.
    return av.open(
        str(path),
        format="mov" if path.suffix == ".mp4" else "matroska",
        options={"protocol_whitelist": "file", "enable_drefs": "0"},
    )


def probe(path: Path, poster: Path):
    try:
        with reader(path) as container:
            video = container.streams.video[0]
            codec = video.codec_context
            if codec.width * codec.height > 4096 * 2160:
                raise ValueError("Use a video with resolution up to 4K.")
            allowed = {"h264", "av1", "vp9"} if path.suffix == ".mp4" else {"vp8", "vp9", "av1"}
            if codec.name not in allowed:
                raise ValueError("For browser playback, export an H.264 MP4 or a VP9 WebM.")
            duration = (
                float(video.duration * video.time_base)
                if video.duration
                else (container.duration or 0) / av.time_base
            )
            if not 0 < duration <= 7200:
                raise ValueError(
                    "This build accepts videos with a known duration of up to two hours."
                )
            frame = next(container.decode(video))
            thumb = frame.to_image()
            thumb.thumbnail((640, 360))
            thumb.save(poster, quality=85)
            return duration, bool(container.streams.audio)
    except (av.FFmpegError, StopIteration, IndexError, EOFError, OSError) as exc:
        raise ValueError(
            "Could not decode the video. Try a playable H.264 MP4 or VP9 WebM."
        ) from exc


@lru_cache(maxsize=1)
def speech_model():
    from faster_whisper import WhisperModel

    return WhisperModel(
        os.getenv("REELKOSHA_MODEL", "tiny.en"),
        device="cpu",
        compute_type="int8",
        cpu_threads=min(4, os.cpu_count() or 1),
    )


def transcribe(path: Path, duration: float, progress):
    speech, _ = speech_model().transcribe(
        str(path), word_timestamps=True, condition_on_previous_text=False
    )
    cues = []
    for segment in speech:
        start, end = float(segment.start), min(duration, float(segment.end))
        if segment.text.strip() and start < end:
            cues.append(Cue(max(0.0, start), end, segment.text.strip(), "speech"))
            progress(f"Transcribing audio · {round(100 * end / duration)}%")
    return cues


def scan_screen(path: Path, duration: float, progress, interval=3):
    """One decoded frame per interval. Collapse consecutive near-duplicates."""
    cues = []
    with reader(path) as container:
        stream = container.streams.video[0]
        offset = float((stream.start_time or 0) * stream.time_base)
        mark = 0
        for frame in container.decode(stream):
            if frame.time is None:
                continue
            start = max(0, frame.time - offset)
            if start + 0.001 < mark or start >= duration:
                continue
            progress(f"Reading screen text · {round(100 * start / duration)}%")
            mark += interval
            image = frame.to_image()
            image.thumbnail((1600, 1000))
            buf = BytesIO()
            image.save(buf, format="PNG")
            result = subprocess.run(
                ["tesseract", "stdin", "stdout", "-l", "eng", "--psm", "6"],
                input=buf.getvalue(),
                capture_output=True,
                check=True,
                timeout=30,
            )
            text = " ".join(result.stdout.decode("utf-8", "replace").split())[:1800]
            if len(text) < 3:
                continue
            end = min(duration, start + interval)
            if (
                cues
                and start - cues[-1].end < 0.5
                and SequenceMatcher(None, cues[-1].text, text).ratio() > 0.96
            ):
                cues[-1].end = end
            else:
                cues.append(Cue(start, end, text, "screen"))
    return cues


def index_upload(store, key, path, duration, sidecar, use_screen):
    def progress(note):
        store.state(key, "indexing", note)

    try:
        cues, notes = [], []
        if sidecar is not None:
            cues = captions(sidecar, duration)
        else:
            if use_screen != "only":
                progress("Loading the speech model")
                try:
                    cues = transcribe(path, duration, progress)
                except Exception:
                    if not use_screen:
                        raise
                    notes.append("Speech recognition failed. Only screen text was indexed.")
        if use_screen:
            try:
                cues += scan_screen(path, duration, progress)
            except Exception:
                if not cues:
                    raise
                notes.append("Screen text could not be indexed.")
        store.complete(key, cues, " ".join(notes))
    except ValueError as exc:
        store.state(key, "failed", str(exc)[:250])
    except Exception:
        import logging

        logging.getLogger(__name__).exception("Indexing failed for %s", key)
        store.state(
            key,
            "failed",
            "Indexing failed. Check the model download or Tesseract setup, or use a caption file.",
        )
