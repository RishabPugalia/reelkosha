"""Short-lived conversation context. Every follow-up retrieves the evidence again."""

from __future__ import annotations

import re
import secrets
from collections import OrderedDict
from threading import Lock
from time import monotonic

from pydantic import BaseModel, ConfigDict, Field

from .generate import respond
from .retrieve import evidence, neighborhood, retrieve
from .search import query_parts, words


class Ask(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    visual: bool | None = None
    question: str = Field(min_length=1, max_length=300)
    video: str = Field(default="", max_length=64)
    session: str = Field(default="", max_length=64)


class Conversations:
    def __init__(self, store):
        self.store = store
        self.memory = OrderedDict()
        self.lock = Lock()

    def forget(self, key):
        with self.lock:
            for sid in tuple(self.memory):
                if self.memory[sid]["anchor"]["video_id"] == key:
                    del self.memory[sid]

    def ask(self, request: Ask):
        q = request.question
        now = monotonic()
        with self.lock:
            for sid in tuple(self.memory):
                if now - self.memory[sid]["time"] > 1800:
                    del self.memory[sid]
            old = self.memory.get(request.session)
        if old and (now - old["time"] > 1800 or old["filter"] != request.video):
            old = None
        session = request.session if old else secrets.token_urlsafe(20)
        compare = bool(
            re.search(
                r"\b(compare|both (?:videos|lessons|clips|examples)|across|different lessons|each video|other (?:solution|example|video|way)|another (?:solution|example|way))\b",
                q,
                re.IGNORECASE,
            )
        )
        follow = bool(
            old
            and re.search(
                r"\b(it|this|that|they|then|again|rerun|another|other|worked|changes|next|their|same|those)\b|^why\??$",
                q,
                re.IGNORECASE,
            )
        )
        topic = ""
        if follow and old:
            topic = old["topic"]
            explicit = {s for s in words(q) if s.endswith("error") and s != "error"}
            if explicit and not explicit.intersection(words(topic + " " + old["anchor"]["text"])):
                follow = False
                topic = ""
        if follow and not compare:
            terms, _ = query_parts(q)
            new_terms = terms - {
                "did",
                "how",
                "they",
                "he",
                "she",
                "it",
                "that",
                "this",
                "them",
                "their",
                "its",
                "there",
                "then",
                "ran",
                "running",
                "run",
                "again",
                "after",
                "why",
                "verify",
                "successfully",
                "verification",
                "check",
                "work",
                "worked",
                "rerun",
                "fix",
                "error",
                "problem",
                "issue",
                "results",
                "result",
                "changes",
                "next",
                "output",
                "confirmed",
                "succeed",
                "successful",
                "happen",
                "happened",
                "applied",
                "way",
                "approach",
                "code",
                "instructor",
            }
            if new_terms and not new_terms.intersection(words(topic + " " + old["anchor"]["text"])):
                follow = False
                topic = ""
        if follow:
            anchor = old["anchor"]
            if compare:
                tags = [
                    s
                    for s in words(topic + " " + anchor["text"])
                    if s.endswith("error") and s != "error"
                ]
                hits = retrieve(self.store, ("fix " + tags[0]) if tags else topic, request.video)
                hits.sort(key=lambda row: row["video_id"] == anchor["video_id"])
            else:
                hits = self.followup(q, anchor)
        else:
            hits = retrieve(self.store, q, request.video)
        passages = evidence(self.store, q, hits, compare)
        answer = respond(q, passages, topic)
        if passages and answer["mode"] != "abstain":
            with self.lock:
                self.memory[session] = {
                    "time": now,
                    "filter": request.video,
                    "topic": topic or q,
                    "anchor": passages[0],
                }
                self.memory.move_to_end(session)
                while len(self.memory) > 128:
                    self.memory.popitem(last=False)
        return {
            **answer,
            "session": session,
            "followup": follow,
            "sources": passages,
            "retrieval": "hybrid" if self.store.semantic else "keyword",
        }

    def followup(self, q, anchor):
        if not self.store.video(anchor["video_id"]):
            return []
        local = neighborhood(self.store, anchor)
        if not any(r["id"] == anchor["id"] for r in local):
            return []
        stages = [
            (
                "rerun",
                r"\b(rerun|worked|work|success\w*|again|result|output|confirm\w*|validated?)\b",
            ),
            ("fix", r"\b(fix\w*|solv\w*|resolv\w*|correct\w*|avoid\w*|solution)\b"),
            ("error", r"\b(error|fail\w*|rais\w*|when|occur\w*)\b"),
        ]
        if re.search(r"\b(why|cause\w*|reason)\b", q, re.IGNORECASE):
            return [anchor]
        for stage, pattern in stages:
            if re.search(pattern, q, re.IGNORECASE):
                candidates = [x for x in local if x["stage"] == stage]
                if stage == "rerun":
                    candidates = [x for x in candidates if x["start"] >= anchor["start"]]
                return sorted(candidates, key=lambda x: abs(x["start"] - anchor["start"]))
        if re.search(r"\b(next|then|after)\b", q, re.IGNORECASE):
            return [x for x in local if x["start"] > anchor["start"]]
        return retrieve(self.store, q, anchor["video_id"])
