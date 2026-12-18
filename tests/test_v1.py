import json
import os
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from reelkosha.app import SAMPLES, build
from reelkosha.search import captions

HEADERS = {"X-ReelKosha": "local"}
QUESTIONS = json.loads((Path(__file__).parent / "questions.json").read_text())


@pytest.fixture()
def client(tmp_path):
    with TestClient(build(tmp_path), headers=HEADERS) as client:
        yield client


def results(client, q, **filters):
    r = client.get("/api/search", params={"q": q, **filters})
    assert r.status_code == 200
    return r.json()["results"]


@pytest.mark.parametrize("question,video,stamp,stage", QUESTIONS)
def test_first_citation(client, question, video, stamp, stage):
    hits = results(client, question)
    if video is None:
        assert hits == []
        return
    top = hits[0]
    assert (top["video_id"], top["start"], top["stage"]) == (video, stamp, stage)
    assert top["text"] in (SAMPLES / f"{video}.vtt").read_text()


def test_playback_and_transcripts(client):
    videos = client.get("/api/library").json()["videos"]
    assert len(videos) == 4
    for v in videos:
        key = v["id"]
        cues = client.get(f"/api/videos/{key}/moments").json()
        if key == "charts":
            assert not cues and v["frames"] == 5
        else:
            assert len(cues) == 5 and cues[-1]["end"] == v["duration"]
        assert client.get(f"/api/videos/{key}/poster?at=7").headers["content-type"] == "image/jpeg"
        r = client.get(f"/api/videos/{key}/play", headers={"Range": "bytes=75-1023"})
        assert r.status_code == 206
        assert r.content == (SAMPLES / f"{key}.mp4").read_bytes()[75:1024]
        assert client.delete(f"/api/videos/{key}").status_code == 409


def test_filters_and_code_terms(client):
    assert {h["video_id"] for h in results(client, "KeyError")} == {
        "pandas",
        "dictionary",
    }
    assert [h["start"] for h in results(client, "KeyError", video="pandas")] == [
        7,
        21,
        28,
    ]
    assert results(client, "KeyError", source="screen") == []
    assert results(client, "! ** -- ()") == []
    assert results(client, "str.strip()")[0]["start"] == 21
    assert results(client, "KeyError", video="lists") == []
    assert (
        results(
            client,
            "Where is the error fixed and the cell rerun successfully?",
            video="pandas",
        )[1]["start"]
        == 28
    )


def test_subtitle_parsing():
    data = b"\xef\xbb\xbf1\r\n00:00:00,500 --> 00:00:01,300\r\n<b>Test</b> &amp;\r\nexample\r\n\r\n2\r\n00:00:01,300 --> 00:00:30,000\r\nOK"
    items = captions(data, 10)
    assert [c.text for c in items] == ["Test & example", "OK"]
    assert (items[0].start, items[-1].end) == (0.5, 10)
    assert captions(b"WEBVTT\n\n00:01.000 --> 00:02.000 align:start\nhello", 4)[0].text == "hello"
    with pytest.raises(ValueError):
        captions(b"00:10.000 --> 00:11.000\nx", 5)


def upload(client, method="captions", vtt=None, screen=False):
    files = {"video": ("original.mp4", (SAMPLES / "pandas.mp4").read_bytes(), "video/mp4")}
    if method == "captions":
        files["subtitle"] = (
            "lesson.vtt",
            vtt if vtt is not None else (SAMPLES / "pandas.vtt").read_bytes(),
            "text/vtt",
        )
    return client.post(
        "/api/videos",
        files=files,
        data={"title": "Upload", "method": method, "screen": str(screen)},
    )


def wait(client, key):
    deadline = time.monotonic() + 180
    while time.monotonic() < deadline:
        video = next(v for v in client.get("/api/library").json()["videos"] if v["id"] == key)
        if video["status"] in ("ready", "failed"):
            assert video["status"] == "ready", video
            return video
        time.sleep(0.1)
    pytest.fail("Indexing timed out.")


def test_real_mp4_upload_persistence_and_remove(tmp_path):
    with TestClient(build(tmp_path), headers=HEADERS) as c:
        uploaded = upload(c)
        assert uploaded.status_code == 202, uploaded.text
        key = uploaded.json()["id"]
        assert wait(c, key)["count"] == 5
        assert results(c, "fix KeyError", video=key)[0]["start"] == 21
    with TestClient(build(tmp_path), headers=HEADERS) as c:
        assert results(c, "KeyError", video=key)
        assert c.delete(f"/api/videos/{key}").status_code == 200
        assert results(c, "KeyError", video=key) == []
        assert c.get(f"/api/videos/{key}/play").status_code == 404
        assert not list((tmp_path / "uploads").iterdir())


def test_invalid_uploads_are_cleaned_up(client, tmp_path):
    for filename in ["bad.txt", "not-media.mp4"]:
        response = client.post(
            "/api/videos",
            files={"video": (filename, b"not a video"), "subtitle": ("x.vtt", b"x")},
            data={"method": "captions"},
        )
        assert response.status_code == 422
    assert upload(client, vtt=b"bad timings").status_code == 422
    assert not list((tmp_path / "uploads").iterdir())
    assert client.get("/api/videos/unknown/moments").status_code == 404


def test_write_guard(tmp_path):
    with TestClient(build(tmp_path)) as client:
        assert client.post("/api/videos").status_code == 403


@pytest.mark.skipif(not os.getenv("RK_TEST_OCR"), reason="Optional Tesseract integration")
def test_screen_text(client):
    key = upload(client, method="screen").json()["id"]
    assert wait(client, key)["sources"] == "screen"
    hit = results(client, "KeyError", video=key, source="screen")[0]
    assert 7 <= hit["start"] <= 10


@pytest.mark.skipif(not os.getenv("RK_TEST_SPEECH"), reason="Optional Whisper model download")
def test_real_speech_recognition(client):
    key = upload(client, method="speech").json()["id"]
    assert wait(client, key)["sources"] == "speech"
    hit = results(
        client,
        "Fix the KeyError caused by a trailing space",
        video=key,
        source="speech",
    )[0]
    assert hit["stage"] == "fix" and 19 <= hit["start"] <= 24
