"""API, media, search and model boundaries. The Ollama tests never require a server."""

import base64
from io import BytesIO
from time import monotonic, sleep

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from reelkosha import clip, scenes, vision
from reelkosha.app import SAMPLES, build

HEADERS = {"X-ReelKosha": "local"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.delenv("REELKOSHA_DATABASE_URL", raising=False)
    monkeypatch.delenv("REELKOSHA_VISION_MODEL", raising=False)
    monkeypatch.setenv("REELKOSHA_LLM", "extractive")
    with TestClient(build(tmp_path), headers=HEADERS) as c:
        yield c


def browse(c, **args):
    r = c.get("/api/scenes", params=args)
    assert r.status_code == 200, r.text
    return r.json()


@pytest.mark.parametrize(
    "word,t",
    [
        ("line graph", 0),
        ("confusion matrix", 6),
        ("bar chart", 12),
        ("scatter plot", 18),
        ("network diagram", 24),
    ],
)
def test_no_subtitle_required(client, word, t):
    result = browse(client, q=word)["results"][0]
    assert result["video_id"] == "charts" and result["start"] == t
    assert not result["context"] and not result["ocr"]
    assert result["end"] == t + 6 and result["source"] == "visual"
    assert not client.get("/api/videos/charts/moments").json()
    frame = client.get("/api/videos/charts/frames/" + str(result["frame"]))
    assert frame.headers["content-type"] == "image/jpeg"
    assert Image.open(BytesIO(frame.content)).size == (1280, 720)


def test_scope_paging_and_change(client):
    first = browse(client, limit=3)
    tail = browse(client, offset=3)
    assert first["total"] == 20 and first["has_more"] and len(tail["results"]) == 17
    assert not tail["has_more"]
    assert first["results"][-1]["frame"] == 2 and tail["results"][0]["frame"] == 3
    rows = browse(client, video="pandas")["results"]
    assert all(r["video_id"] == "pandas" for r in rows)
    assert [r["start"] for r in rows] == [0, 7, 14, 21, 28]
    assert not rows[0]["diff"] and rows[3]["diff"] and rows[3]["change"] > 0
    assert client.get("/api/videos/pandas/frames/5").status_code == 404
    assert client.get("/api/scenes?limit=-1").status_code == 422
    assert client.get("/api/scenes?video=unavailable").status_code == 404


def test_silent_upload_restart_delete(tmp_path, monkeypatch):
    monkeypatch.delenv("REELKOSHA_DATABASE_URL", raising=False)
    with TestClient(build(tmp_path), headers=HEADERS) as c:
        clip_file = {"video": ("silent.mp4", (SAMPLES / "charts.mp4").read_bytes(), "video/mp4")}
        key = c.post("/api/videos", data={"method": "visual"}, files=clip_file).json()["id"]
        deadline = monotonic() + 60
        while monotonic() < deadline:
            status = c.app.state.index.video(key)
            if status["status"] in ("ready", "failed"):
                break
            sleep(0.08)
        assert status["status"] == "ready", status
        rows = browse(c, video=key)["results"]
        assert [s["start"] for s in rows] == [0, 6, 12, 18, 24]
        if clip.available():
            assert browse(c, q="confusion matrix", video=key)["results"][0]["start"] == 6
            assert rows[2]["label"] == "Bar chart"
        assert c.get(f"/api/videos/{key}/frames/4").status_code == 200
    with TestClient(build(tmp_path), headers=HEADERS) as c:
        assert browse(c, video=key)["total"] == 5
        assert c.delete("/api/videos/" + key).status_code == 200
        assert not c.app.state.index.rows("SELECT ordinal FROM scenes WHERE video_id=?", (key,))
        assert c.get(f"/api/videos/{key}/frames/4").status_code == 404


def test_search_without_network(client, monkeypatch):
    monkeypatch.setenv("REELKOSHA_CLIP", "off")
    assert not browse(client, q="sunset")["results"]
    assert browse(client, q="str.strip()", video="pandas")["results"][0]["start"] == 21
    assert not browse(client, q="bar chart", video="pandas")["results"]
    res = client.post(
        "/api/ask", json={"question": "Where is the confusion matrix displayed?"}
    ).json()
    assert (
        res["retrieval"] == "visual" and res["mode"] == "frames" and res["sources"][0]["frame"] == 1
    )
    assert not res["claims"]
    text = client.post("/api/ask", json={"question": "fix KeyError", "video": "pandas"}).json()
    assert text["sources"][0]["frame"] == 3 and text["sources"][0]["frame_time"] == 21


@pytest.mark.skipif(not clip.available(), reason="Requires cached CLIP")
def test_direct_image_similarity(client):
    # No overlap between this phrase and any chapter labels, captions or OCR.
    match = browse(client, q="blue purple grid of numbers", video="charts")["results"][0]
    assert match["start"] == 6 and match["match"] == "Image similarity"
    assert match["ocr"] == match["context"] == ""


def test_compare_contract(client, monkeypatch):
    monkeypatch.setenv("REELKOSHA_VISION_MODEL", "local-test")
    monkeypatch.setenv("REELKOSHA_OLLAMA_URL", "http://127.0.0.1:11434")

    def fake_post(url, **options):
        assert url == "http://127.0.0.1:11434/api/chat"
        user = options["json"]["messages"][-1]
        assert options["json"]["model"] == "local-test" and not options["json"]["stream"]
        assert "str.strip()" in user["content"]
        assert [base64.b64decode(x) for x in user["images"]] == [
            scenes.picture(client.app.state.index, "pandas", i) for i in [2, 3]
        ]
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={"message": {"content": "The second frame uses str.strip()."}},
        )

    monkeypatch.setattr(vision.httpx, "post", fake_post)
    req = {"question": "What changed?", "video": "pandas", "frame": 3, "compare": True}
    res = client.post("/api/inspect", json=req).json()
    assert res["mode"] == "vision" and res["claims"][0]["sources"] == [1, 2]
    assert [r["start"] for r in res["sources"]] == [14, 21]
    assert client.post("/api/inspect", json={**req, "frame": 0}).status_code == 422
    assert client.post("/api/inspect", json={**req, "video": "invalid"}).status_code == 404


def test_unreachable_model_keeps_original_frame(client, monkeypatch):
    def offline(*args, **kwargs):
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(vision.httpx, "post", offline)
    monkeypatch.setenv("REELKOSHA_VISION_MODEL", "local-test")
    data = client.post(
        "/api/inspect", json={"video": "charts", "frame": 2, "question": "What do you see?"}
    ).json()
    assert data["mode"] == "frames" and data["sources"][0]["start"] == 12 and not data["claims"]
    assert "Ollama" in data["notice"]


def test_rejects_external_frame_data(client):
    req = {
        "question": "Describe this",
        "video": "charts",
        "frame": 0,
        "images": ["not-a-real-image"],
    }
    assert client.post("/api/inspect", json=req).status_code == 422
    assert (
        client.post("/api/inspect", json=req, headers={"X-ReelKosha": "invalid"}).status_code == 403
    )


def test_adjacent_static_images_are_skipped():
    frames = list(scenes.keyframes(SAMPLES / "pandas.mp4", 35, lambda note: None))
    assert len(frames) == 5
    assert [f[0] for f in frames] == [0, 7, 14, 21, 28]
