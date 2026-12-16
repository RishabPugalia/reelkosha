import json
import os
import shutil
import time

import pytest
from fastapi.testclient import TestClient

from reelkosha import generate
from reelkosha.app import SAMPLES, build
from reelkosha.chunks import make_windows
from reelkosha.models import cached
from reelkosha.search import Cue, Index, captions, role
from tools.import_v1 import migrate

HEADERS = {"X-ReelKosha": "local"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.delenv("REELKOSHA_DATABASE_URL", raising=False)
    monkeypatch.setenv("REELKOSHA_LLM", "extractive")
    with TestClient(build(tmp_path), headers=HEADERS) as cl:
        yield cl


def ask(client, q, session="", video=""):
    response = client.post("/api/ask", json={"question": q, "video": video, "session": session})
    assert response.status_code == 200, response.text
    data = response.json()
    for claim in data["claims"]:
        assert all(1 <= n <= len(data["sources"]) for n in claim["sources"])
    return data


def test_memory_follows_the_selected_lesson(client):
    first = ask(client, "Where does the KeyError appear?", video="pandas")
    assert first["sources"][0]["start"] == 7
    why = ask(client, "Why did it happen?", first["session"], "pandas")
    assert why["followup"] and any(r["start"] == 14 for r in why["sources"])
    fix = ask(client, "How did they fix it?", first["session"], "pandas")
    assert fix["followup"] and fix["sources"][0]["start"] == 21
    rerun = ask(client, "Did it work?", first["session"], "pandas")
    assert rerun["sources"][0]["start"] == 28
    for r in rerun["sources"]:
        assert r["video_id"] == "pandas"
    other = ask(client, "KeyError", first["session"], "dictionary")
    assert other["session"] != first["session"] and not other["followup"]
    assert all(r["video_id"] == "dictionary" for r in other["sources"])


def test_context_does_not_leak(client):
    one = ask(client, "KeyError")
    two = ask(client, "How did they fix the Kubernetes deployment?", one["session"])
    assert not two["followup"]
    assert not two["sources"]
    other = ask(client, "IndexError", "not-a-session")
    assert one["session"] != other["session"] and not other["followup"]


def test_comparison_and_checkable_anchors(client):
    answer = ask(client, "Compare the KeyError fixes in both videos.")
    fixes = {(r["video_id"], r["start"]) for r in answer["sources"] if r["stage"] == "fix"}
    assert fixes == {("pandas", 21), ("dictionary", 22)}
    for r in answer["sources"]:
        cues = client.get(f"/api/videos/{r['video_id']}/moments").json()
        assert any(
            row["id"] == r["id"] and row["text"] == r["text"] and row["start"] == r["start"]
            for row in cues
        )


def test_abstain_and_validation(client):
    data = ask(client, "What is the capital of France?")
    assert data["mode"] == "abstain" and not data["sources"] and not data["claims"]
    assert client.post("/api/ask", json={"question": "  "}).status_code == 422
    assert (
        client.post("/api/ask", json={"question": "query", "video": "missing"}).status_code == 404
    )


def test_window_overlap_includes_screen_without_leaking_late_text():
    signals = [
        Cue(0, 4, "setup"),
        Cue(4, 8, "prompt"),
        Cue(5, 7, "screen only", "screen"),
        Cue(8, 11, "solve"),
        Cue(120, 140, "far away"),
    ]
    w = make_windows(signals)
    assert w[1].text == "setup prompt solve screen only"
    assert (w[1].start, w[1].end) == (0, 11)
    assert "far away" not in w[3].text and w[4].text == "far away"


def test_unsupported_source_falls_back_to_evidence(client, monkeypatch):
    monkeypatch.setenv("REELKOSHA_LLM", "ollama")
    for raw in [
        "not json",
        '{"claims":[{"text":"See timestamp.","sources":[0]}]}',
        '{"claims":[{"text":"Use a missing field.","sources":[500]}]}',
        '{"claims":[{"text":"Fix the KeyError using shell.run().","sources":[1]}]}',
    ]:
        monkeypatch.setattr(generate, "request_generation", lambda *args, raw=raw: raw)
        data = ask(client, "fix the KeyError caused by a trailing space")
        assert data["mode"] == "extractive" and data["notice"]
        assert all(
            c["text"] == data["sources"][c["sources"][0] - 1]["text"] for c in data["claims"]
        )


def test_ollama_contract(client, monkeypatch):
    monkeypatch.setenv("REELKOSHA_LLM", "ollama")

    def local(url, **kwargs):
        assert url.endswith("/api/chat")
        assert kwargs["json"]["format"]["type"] == "object"
        assert "str.strip()" in kwargs["json"]["messages"][1]["content"]
        return generate.httpx.Response(
            200,
            request=generate.httpx.Request("POST", url),
            json={
                "message": {
                    "content": json.dumps(
                        {
                            "claims": [
                                {"text": "Use str.strip() on the column names.", "sources": [1]}
                            ]
                        }
                    )
                }
            },
        )

    monkeypatch.setattr(generate.httpx, "post", local)
    data = ask(client, "Fix the KeyError caused by a trailing space.")
    assert data["mode"] == "ollama" and data["claims"][0]["sources"] == [1]


@pytest.mark.skipif(not cached(), reason="Run the model setup first")
def test_semantic_retrieval_from_arbitrary_captions(client):
    query = "Where is the extra whitespace removed?"
    assert not client.get("/api/search", params={"q": query}).json()["results"]
    hit = client.get("/api/search", params={"q": query, "mode": "hybrid"}).json()["results"][0]
    assert hit["video_id"] == "pandas" and hit["start"] == 21
    captions_data = b"WEBVTT\n\n00:00:08.000 --> 00:00:12.000\nAn automobile needs regular maintenance at a garage.\n"
    files = {
        "video": ("car.mp4", (SAMPLES / "lists.mp4").read_bytes()),
        "subtitle": ("car.vtt", captions_data),
    }
    key = client.post("/api/videos", files=files, data={"method": "captions"}).json()["id"]
    for _ in range(200):
        if client.app.state.index.video(key)["status"] == "ready":
            break
        time.sleep(0.05)
    result = ask(client, "Where should I service my car?", video=key)
    assert result["sources"][0]["start"] == 8
    assert result["sources"][0]["video_id"] == key
    assert client.delete("/api/videos/" + key).status_code == 200
    assert not client.app.state.index.rows(
        "SELECT * FROM chunks WHERE moment_id=?", (result["sources"][0]["id"],)
    )


def original(base):
    source = base / "v1"
    (source / "uploads").mkdir(parents=True)
    store = Index(source / "search.sqlite")
    store.create("r123", "Test", 35)
    store.complete("r123", captions((SAMPLES / "pandas.vtt").read_bytes(), 35))
    for ext in (".mp4", ".jpg"):
        shutil.copy(SAMPLES / ("pandas" + ext), source / "uploads" / ("r123" + ext))
    return source


def test_safe_upgrade(tmp_path, monkeypatch):
    monkeypatch.delenv("REELKOSHA_DATABASE_URL", raising=False)
    src = original(tmp_path)
    target = tmp_path / "v2"
    before = (src / "search.sqlite").read_bytes()
    assert migrate(src, target) == 1
    assert (src / "search.sqlite").read_bytes() == before
    with pytest.raises(ValueError):
        migrate(src, target)
    with TestClient(build(target), headers=HEADERS) as cl:
        assert cl.get("/api/videos/r123/moments").json()[3]["id"] == 4
        assert cl.get("/api/videos/r123/play", headers={"range": "bytes=20-100"}).status_code == 206
        assert ask(cl, "fix KeyError", video="r123")["sources"][0]["start"] == 21


@pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL") or not cached(),
    reason="Requires a new empty PostgreSQL database with pgvector and cached models",
)
def test_pgvector_import_and_upload(tmp_path, monkeypatch):
    dsn = os.environ["TEST_DATABASE_URL"]
    monkeypatch.setenv("REELKOSHA_DATABASE_URL", dsn)
    target = tmp_path / "pgdata"
    assert migrate(original(tmp_path), target, dsn) == 1
    with TestClient(build(target), headers=HEADERS) as cl:
        store = cl.app.state.index
        assert store.backend == "postgresql"
        assert store.rows("SELECT count(*) n FROM chunks WHERE embedding IS NOT NULL")[0]["n"] == 20
        assert store.moments("r123")[3]["id"] == 4
        assert store.search("KeyError", "r123")[0]["start"] == 7
        data = ask(cl, "Where is the extra whitespace removed?", video="r123")
        assert data["sources"][0]["start"] == 21 and data["retrieval"] == "hybrid"
        assert cl.delete("/api/videos/r123").status_code == 200
        assert store.rows("SELECT count(*) n FROM chunks")[0]["n"] == 15
        store.create("test2", "More", 45)
        store.complete("test2", [Cue(12, 19, "The best way to store berries is refrigeration.")])
        assert store.moments("test2")[0]["id"] > 20
        assert ask(cl, "How should I keep fruit cold?", video="test2")["sources"][0]["start"] == 12


@pytest.mark.skipif(not os.getenv("RK_TEST_LLM"), reason="Optional local Qwen integration")
def test_gguf_model(client, monkeypatch):
    monkeypatch.setenv("REELKOSHA_LLM", "gguf")
    answer = ask(client, "What caused the KeyError in pandas, and how was it fixed?")
    assert answer["mode"] == "gguf"
    text = " ".join(c["text"] for c in answer["claims"])
    assert "trailing space" in text.lower() and "str.strip" in text


def test_forecast_metric_is_not_an_exception():
    assert role("Compare the sales predictions using mean absolute error.") == "context"
    assert role("The forecast code raised a KeyError.") == "error"
