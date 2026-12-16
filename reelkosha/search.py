"""Small local index. Every hit is backed by one timestamped source passage."""

from __future__ import annotations

import html
import re
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Cue:
    start: float
    end: float
    text: str
    source: str = "captions"


TIME = r"(?:(?:\d{1,3}):)?\d{2}:\d{2}[.,]\d{3}"
TIMING = re.compile(rf"^({TIME})\s+-->\s+({TIME})(?:\s+.*)?$")


def seconds(value: str) -> float:
    parts = value.replace(",", ".").split(":")
    if float(parts[-1]) >= 60 or int(parts[-2]) >= 60:
        raise ValueError("Invalid minute or second in captions.")
    return sum(float(v) * 60**i for i, v in enumerate(reversed(parts)))


def captions(data: bytes, duration: float) -> list[Cue]:
    try:
        data_text = data.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    except UnicodeDecodeError as exc:
        raise ValueError("Save the captions in UTF-8 and try again.") from exc
    cues = []
    for block in re.split(r"\n[ \t]*\n", data_text):
        lines = block.strip().splitlines()
        if not lines or lines[0].startswith(("NOTE ", "STYLE", "REGION")):
            continue
        for pos, line in enumerate(lines[:2]):
            if match := TIMING.fullmatch(line.strip()):
                start, end = map(seconds, match.groups())
                raw = " ".join(lines[pos + 1 :])
                clean = html.unescape(
                    re.sub(r"</?(?:b|i|u|v|c|lang|ruby|rt)(?:[ .][^>]*)?>", "", raw)
                )
                if clean.strip() and 0 <= start < min(end, duration):
                    cues.append(Cue(start, min(end, duration), clean.strip()[:4000]))
                break
    if not cues:
        raise ValueError("No valid SRT or WebVTT cues overlap this video.")
    return sorted(cues, key=lambda x: x.start)


STOP = {
    "a",
    "an",
    "and",
    "are",
    "at",
    "as",
    "be",
    "by",
    "can",
    "caused",
    "causes",
    "did",
    "do",
    "does",
    "for",
    "from",
    "give",
    "has",
    "have",
    "how",
    "i",
    "in",
    "instructor",
    "into",
    "is",
    "it",
    "its",
    "lecture",
    "lesson",
    "let",
    "me",
    "of",
    "on",
    "or",
    "our",
    "please",
    "show",
    "that",
    "the",
    "their",
    "this",
    "to",
    "us",
    "video",
    "was",
    "we",
    "what",
    "when",
    "where",
    "which",
    "why",
    "with",
    "you",
    "your",
    "moment",
    "about",
    "tell",
    "there",
    "timestamp",
    "find",
    "look",
    "search",
    "explain",
    "see",
    "happens",
    "using",
}
ROLE_WORDS = {
    "fix": {
        "fix",
        "fixes",
        "fixing",
        "fixed",
        "solve",
        "solves",
        "solved",
        "solution",
        "resolve",
        "resolves",
        "resolved",
        "prevent",
        "avoid",
        "correcting",
        "corrected",
        "repair",
    },
    "rerun": {
        "rerun",
        "reruns",
        "rerunning",
        "successfully",
        "successful",
        "succeed",
        "succeeds",
        "succeeded",
        "verify",
        "verified",
        "confirms",
        "worked",
    },
    "error": {
        "appear",
        "appears",
        "appeared",
        "raise",
        "raises",
        "raised",
        "occurs",
        "occurred",
        "first",
        "shown",
        "throws",
        "threw",
        "fails",
    },
}
NOISE = STOP | set.union(*ROLE_WORDS.values())


def words(s: str) -> list[str]:
    s = re.sub(
        r"\b(key|index|type|name|attribute|value|syntax|runtime|import|zero ?division)\s+error\b",
        lambda m: m.group().replace(" ", ""),
        s.casefold(),
    )
    s = re.sub(r"\bre[- ]run\b", "rerun", s)
    return re.findall(r"[^\W_]+", s)


def role(text: str) -> str:
    items = set(words(text))
    if re.search(
        r"\b(?:not|isn't|didn't|cannot|never)\s+(?:yet\s+)?(?:fix(?:ed)?|solved?|resolved?|succeed(?:ed)?)\b",
        text.casefold(),
    ):
        return "context"
    if items & ROLE_WORDS["rerun"] or "run" in items and "again" in items:
        return "rerun"
    if items & ROLE_WORDS["fix"] or ("instead" in items and "use" in items):
        return "fix"
    # The word "error" in a metric name need not indicate a runtime exception.
    if re.search(r"\b(?:absolute|squared|percentage|standard) error\b", text, re.IGNORECASE):
        items.discard("error")
    if any(w.endswith("error") or w in {"traceback", "exception"} for w in items):
        return "error"
    return "context"


def query_parts(query: str):
    items = set(words(query))
    stages = [k for k, v in ROLE_WORDS.items() if items & v]
    if "run" in items and "again" in items and "rerun" not in stages:
        stages.append("rerun")
    terms = items - NOISE
    if stages:
        terms -= {"error", "cell", "run", "again", "problem", "issue", "exception"}
    if not stages and not terms:
        terms = items - STOP
    return terms, stages


class Index:
    backend = "sqlite"
    semantic = False

    def __init__(self, path: Path):
        self.path = path
        with closing(self.connect()) as db:
            db.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS videos (
              id TEXT PRIMARY KEY, title TEXT NOT NULL, duration REAL NOT NULL,
              ext TEXT NOT NULL, sample INTEGER NOT NULL, status TEXT NOT NULL,
              note TEXT NOT NULL DEFAULT '', created INTEGER NOT NULL DEFAULT (unixepoch())
            );
            CREATE TABLE IF NOT EXISTS moments (
              id INTEGER PRIMARY KEY, video_id TEXT NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
              start REAL NOT NULL, end REAL NOT NULL, text TEXT NOT NULL,
              source TEXT NOT NULL, stage TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS moments_time ON moments(video_id,start);
            CREATE VIRTUAL TABLE IF NOT EXISTS lookup USING fts5(body);
            CREATE TRIGGER IF NOT EXISTS drop_cue AFTER DELETE ON moments BEGIN
              DELETE FROM lookup WHERE rowid=old.id;
            END;
            UPDATE videos SET status='failed', note='Indexing was interrupted. Remove this upload and try again.'
            WHERE status IN ('queued','indexing');
            """)

    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db

    def rows(self, query, args=()):
        with closing(self.connect()) as db:
            return [dict(row) for row in db.execute(query, args)]

    def execute(self, query, args):
        with closing(self.connect()) as db, db:
            db.execute(query, args)

    def create(self, key, title, duration, ext=".mp4", sample=False):
        self.execute(
            """INSERT INTO videos(id,title,duration,ext,sample,status)
                        VALUES(?,?,?,?,?,'queued')""",
            (key, title, duration, ext, sample),
        )

    def state(self, key, status, note=""):
        self.execute("UPDATE videos SET status=?,note=? WHERE id=?", (status, note, key))

    def complete(self, key: str, cues: list[Cue], note=""):
        if not cues:
            raise ValueError("No text was found. Try a caption file or another indexing method.")
        cues = sorted(cues, key=lambda c: c.start)
        windows = self.prepare_windows(cues)
        with closing(self.connect()) as db, db:
            db.execute("DELETE FROM moments WHERE video_id=?", (key,))
            for offset, cue in enumerate(cues):
                stage = role(cue.text)
                row = db.execute(
                    """INSERT INTO moments(video_id,start,end,text,source,stage)
                    VALUES(?,?,?,?,?,?)""",
                    (key, cue.start, cue.end, cue.text, cue.source, stage),
                )
                db.execute(
                    "INSERT INTO lookup(rowid,body) VALUES(?,?)",
                    (row.lastrowid, " ".join(words(cue.text)) + " rkstage" + stage),
                )
                if windows:
                    self.insert_window(db, row.lastrowid, windows[offset])
            db.execute("UPDATE videos SET status='ready',note=? WHERE id=?", (note, key))

    def prepare_windows(self, cues):
        return []

    def videos(self):
        return self.rows("""SELECT v.*,count(m.id) AS count,group_concat(DISTINCT m.source) AS sources
            FROM videos v LEFT JOIN moments m ON v.id=m.video_id GROUP BY v.id
            ORDER BY v.sample, CASE WHEN v.sample=0 THEN -v.created END, v.rowid""")

    def video(self, key):
        items = self.rows("SELECT * FROM videos WHERE id=?", (key,))
        return items[0] if items else None

    def moments(self, key):
        return self.rows("SELECT * FROM moments WHERE video_id=? ORDER BY start,id", (key,))

    def candidates(self, targets, video, source):
        match = " OR ".join('"' + t + '"' for t in sorted(targets))
        params = [match]
        sql = """SELECT m.*,v.title,lookup.rank AS relevance FROM lookup
            JOIN moments m ON m.id=lookup.rowid JOIN videos v ON v.id=m.video_id
            WHERE lookup MATCH ? AND v.status='ready'"""
        for column, value in (("m.video_id", video), ("m.source", source)):
            if value:
                sql += " AND " + column + "=?"
                params.append(value)
        return self.rows(sql + " ORDER BY lookup.rank,m.id LIMIT 1500", params)

    def search(self, query: str, video="", source="", limit=100):
        terms, stages = query_parts(query)
        # Only normalized alphanumeric tokens enter the FTS expression.
        targets = terms or {"rkstage" + s for s in stages}
        if not targets:
            return []
        # Use lexical evidence first. Only extend a hit to a nearby follow-up
        # when the question explicitly asks about the fix or rerun.
        rows = self.candidates(targets, video, source)
        errors = {w for w in terms if w.endswith("error") and w != "error"}
        hits = {}
        anchors = []
        for row in rows:
            tokens = set(words(row["text"]))
            if errors and not errors.intersection(tokens):
                continue
            overlap = len(terms & tokens)
            exact = query.strip().casefold() in row["text"].casefold()
            score = 4 * overlap + 2 * exact + 10 * (row["stage"] in stages)
            relevance = abs(row.pop("relevance"))
            if len(terms) > 1:
                # Keep the rarer terms useful even when several BM25 values exceed 1.
                score += relevance / (1 + relevance)
            if not stages and errors and row["stage"] == "error":
                score += 3
            hits[row["id"]] = (score, row)
            if stages and terms and len(anchors) < 40:
                anchors.append((row, overlap))
        if anchors and ("fix" in stages or "rerun" in stages):
            for anchor, overlap in anchors:
                nearby = self.rows(
                    """SELECT m.id,m.start,m."end",m.text,m.stage,m.source,m.video_id,v.title FROM moments m JOIN videos v ON v.id=m.video_id
                    WHERE video_id=? AND source=? AND start>? AND start<=? ORDER BY start LIMIT 3""",
                    (
                        anchor["video_id"],
                        anchor["source"],
                        anchor["start"],
                        anchor["end"] + 25,
                    ),
                )
                for following in nearby:
                    if following["stage"] == "error":
                        break
                    if following["stage"] not in stages or following["id"] in hits:
                        continue
                    if errors and any(
                        t.endswith("error") and t not in errors | {"error"}
                        for t in words(following["text"])
                    ):
                        continue
                    following["related_to"] = anchor["start"]
                    hits[following["id"]] = (3 * overlap + 7, following)
        ordered = sorted(hits.values(), key=lambda h: (-h[0], h[1]["id"]))
        return [item for _, item in ordered[:limit]]
