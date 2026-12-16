"""Retrieve by FTS and cosine distance, then rerank shortlists against the question."""

from __future__ import annotations

import re

from .models import networks
from .search import query_parts, words

GENERIC = {
    "issue",
    "error",
    "after",
    "before",
    "help",
    "use",
    "using",
    "would",
    "could",
    "should",
    "code",
    "project",
    "method",
    "value",
    "user",
    "want",
    "any",
    "work",
    "way",
    "best",
    "need",
    "only",
    "missing",
    "problem",
    "example",
    "python",
    "time",
    "encounter",
    "instructor",
    "used",
    "happens",
    "handle",
    "handled",
    "reference",
    "doing",
    "make",
    "currently",
    "does",
    "line",
    "change",
    "changes",
    "made",
    "solution",
    "return",
    "during",
    "show",
    "shown",
    "get",
    "something",
    "happened",
    "right",
    "left",
    "tutorial",
    "demonstrate",
    "demonstrated",
    "explain",
    "data",
}


def clean(hit):
    return {
        k: v
        for k, v in hit.items()
        if k in ("id", "video_id", "title", "start", "end", "text", "stage", "source", "related_to")
    }


def intent(question):
    terms, stages = query_parts(question)
    q = question.lower()
    if "fix" not in stages and re.search(
        r"\b(safely|avoid|prevent|protect|handle|handles|handled|remov\w+|clean\w*|correct|resolve\w*)\b",
        q,
    ):
        stages.append("fix")
    return terms, stages


def retrieve(store, question, video="", source="", limit=12):
    lexical = store.search(question, video, source, 40)
    terms, stages = intent(question)
    errors = {w for w in terms if w.endswith("error") and w != "error"}
    if not terms and not stages:
        return []
    if not store.semantic:
        return [clean(r) for r in lexical[:limit]]
    encoder, reranker = networks()
    dense = store.nearest(encoder.run([question])[0], video, source, 32)
    lexr = {r["id"]: rank for rank, r in enumerate(lexical)}
    denr = {r["id"]: rank for rank, r in enumerate(dense)}
    rows = {r["id"]: r for r in lexical}
    for item in dense:
        if errors and not errors.intersection(words(item["text"])) and item["id"] not in rows:
            continue
        if item["similarity"] >= 0.20 or item["id"] in rows:
            rows.setdefault(item["id"], item).update(
                similarity=item["similarity"], context=item["context"]
            )
    if not rows:
        return []

    def rrf(i):
        return sum(1 / (18 + order[i]) for order in (lexr, denr) if i in order)

    candidates = sorted(rows.values(), key=lambda h: -rrf(h["id"]))[:24]
    logits = reranker.run([(question, r["text"]) for r in candidates])[:, 0]
    # A short paraphrase may have no exact term. Require a clear lead over
    # the runner-up before trusting a moderate cosine score on its own.
    dominant = (
        len(dense) > 1
        and dense[0]["similarity"] >= 0.26
        and dense[0]["similarity"] - dense[1]["similarity"] >= 0.13
    )
    ranked = []
    for r, logit in zip(candidates, logits, strict=True):
        i = r["id"]
        sim = r.get("similarity", 0)
        common = set(words(r["text"])) & terms
        exact = question.casefold().strip() in r["text"].casefold()
        relevant = (
            (dominant and denr.get(i) == 0 and logit > -10)
            or bool(common - GENERIC)
            or exact
            or (not terms and r["stage"] in stages)
            or sim >= 0.30
            or (sim >= 0.24 and (logit >= -9 or r["stage"] in stages))
            or "related_to" in r
        )
        if not relevant:
            continue
        if errors and len(terms) == 1 and not stages:
            # Preserve V1's chronological ordering inside an exact error search.
            score = 1000 - lexr.get(i, 500)
        else:
            score = 3.2 * sim + 12 * rrf(i) + 0.10 * max(-10, min(8, float(logit)))
            score += 0.76 * min(4, len(common)) + 1.15 * exact + 1.95 * (r["stage"] in stages)
            if i in lexr:
                score += 0.58 / (1 + lexr[i])
            if len(stages) > 1 and r["stage"] == stages[0]:
                score += 2.5
            if (
                "fix" in stages
                and "rerun" in stages
                and r["stage"] == "fix"
                and any(
                    # Prefer fixes with a recorded rerun when both actions were requested.
                    x["video_id"] == r["video_id"]
                    and x["stage"] == "rerun"
                    and 0 < x["start"] - r["start"] <= 30
                    for x in candidates
                )
            ):
                score += 1.5
        ranked.append((score, clean(r)))
    return [r for _, r in sorted(ranked, key=lambda x: (-x[0], x[1]["id"]))[:limit]]


def neighborhood(store, hit):
    rows = store.rows(
        """SELECT id,video_id,start,"end",text,source,stage FROM moments
            WHERE video_id=? AND source=? AND start BETWEEN ? AND ? ORDER BY start,id""",
        (hit["video_id"], hit["source"], hit["start"] - 30, hit["start"] + 30),
    )
    for row in rows:
        row["title"] = hit["title"]
    return rows


def evidence(store, question, hits, compare=False):
    if not hits:
        return []
    q = question.casefold()
    terms, stages = intent(question)
    wants_reason = bool(re.search(r"\b(why|cause|caused|reason|explain)\b", q))
    selected = []

    def push(h):
        if not any(r["id"] == h["id"] for r in selected):
            selected.append(h)

    primary = hits[0]
    if compare:
        for h in hits:
            if any(x["video_id"] == h["video_id"] for x in selected):
                continue
            if len(selected) == 3:
                break
            push(h)
    else:
        push(primary)
    for focus in tuple(selected):
        nearby = neighborhood(store, focus)
        pos = next((j for j, x in enumerate(nearby) if x["id"] == focus["id"]), None)
        if pos is None:
            continue
        local = nearby[max(0, pos - 2) : pos + 3]
        if wants_reason or compare:
            for row in local:
                if row["stage"] in {"error", "fix"}:
                    push(row)
            for j, row in enumerate(local):
                if row["stage"] == "context" and j > 0 and local[j - 1]["stage"] == "error":
                    push(row)
        if "fix" in stages and (wants_reason or "rerun" in stages):
            for row in local:
                if row["stage"] == "rerun" and row["start"] > focus["start"]:
                    push(row)
        # A precise reference is more useful than a list of unrelated nearby mentions.
        if len(selected) == 1 and not stages and any(t.endswith("error") for t in terms):
            for row in local:
                if row["stage"] == "fix":
                    push(row)
    return selected[:7]
