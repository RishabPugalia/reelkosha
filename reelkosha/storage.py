"""The two storage backends share ranking, window construction and query semantics."""

import os
from contextlib import closing
from pathlib import Path

import numpy as np

from .chunks import make_windows
from .models import VERSION, enabled
from .search import Cue, Index, role, words


def constraints(video, source):
    extra, params = "", []
    for col, value in (("m.video_id", video), ("m.source", source)):
        if value:
            extra += f" AND {col}=?"
            params.append(value)
    return extra, params


class LocalIndex(Index):
    def __init__(self, path, semantic):
        super().__init__(path)
        self.semantic = semantic
        self.execute(
            """CREATE TABLE IF NOT EXISTS chunks (
          moment_id INTEGER PRIMARY KEY REFERENCES moments(id) ON DELETE CASCADE,
          lo REAL NOT NULL, hi REAL NOT NULL, context TEXT NOT NULL, embedding BLOB, encoder TEXT)""",
            (),
        )

    def prepare_windows(self, cues):
        return make_windows(cues, self.semantic)

    def insert_window(self, db, moment_id, w):
        blob = w.vector.astype("<f4").tobytes() if w.vector is not None else None
        db.execute(
            "INSERT INTO chunks VALUES (?,?,?,?,?,?)",
            (moment_id, w.start, w.end, w.text, blob, VERSION if blob else None),
        )

    def nearest(self, embedding, video, source, k):
        extra, params = constraints(video, source)
        rows = self.rows(
            """SELECT m.*,v.title,c.context,c.embedding FROM moments m
          JOIN videos v ON v.id=m.video_id JOIN chunks c ON c.moment_id=m.id
          WHERE v.status='ready' AND c.encoder=?"""
            + extra,
            [VERSION, *params],
        )
        if not rows:
            return []
        vec = np.stack([np.frombuffer(r.pop("embedding"), dtype="<f4") for r in rows])
        scores = vec @ embedding
        return [
            dict(rows[i], similarity=float(scores[i]))
            for i in np.argsort(-scores, kind="stable")[:k]
        ]

    def backfill(self):
        # Preserve original cue IDs so saved timestamp links survive the upgrade.
        for item in self.videos():
            if item["status"] != "ready":
                continue
            key = item["id"]
            cond = "AND c.encoder=?" if self.semantic else ""
            args = (key, VERSION) if self.semantic else (key,)
            n = self.rows(
                """SELECT count(*) AS n FROM moments m JOIN chunks c ON c.moment_id=m.id
                WHERE m.video_id=? """
                + cond,
                args,
            )[0]["n"]
            if n == item["count"]:
                continue
            rows = self.moments(key)
            windows = self.prepare_windows(
                [Cue(r["start"], r["end"], r["text"], r["source"]) for r in rows]
            )
            with closing(self.connect()) as db, db:
                for row, w in zip(rows, windows, strict=True):
                    db.execute(
                        self.placeholder("DELETE FROM chunks WHERE moment_id=?"), (row["id"],)
                    )
                    self.insert_window(db, row["id"], w)

    @staticmethod
    def placeholder(sql):
        return sql


class PostgresIndex(LocalIndex):
    backend = "postgresql"

    def __init__(self, dsn, semantic):
        import psycopg

        self.dsn = dsn
        self.semantic = semantic
        schema = Path(__file__).with_name("schema.sql").read_text()
        with psycopg.connect(dsn) as db:
            db.execute(schema)

    def connect(self):
        import psycopg
        from pgvector.psycopg import register_vector
        from psycopg.rows import dict_row

        db = psycopg.connect(self.dsn, row_factory=dict_row)
        register_vector(db)
        return db

    @staticmethod
    def placeholder(sql):
        return sql.replace("?", "%s")

    def rows(self, query, args=()):
        with self.connect() as db:
            return db.execute(self.placeholder(query), args).fetchall()

    def execute(self, query, args):
        with self.connect() as db:
            db.execute(self.placeholder(query), args)

    def create(self, key, title, duration, ext=".mp4", sample=False):
        super().create(key, title, duration, ext, int(sample))

    def videos(self):
        return self.rows("""SELECT v.*,count(m.id) AS count,string_agg(DISTINCT m.source,',') AS sources
              FROM videos v LEFT JOIN moments m ON v.id=m.video_id GROUP BY v.id
              ORDER BY v.sample,CASE WHEN v.sample=0 THEN -v.created END, min(m.id),v.id""")

    def insert_window(self, db, moment_id, w):
        db.execute(
            "INSERT INTO chunks VALUES (%s,%s,%s,%s,%s,%s)",
            (
                moment_id,
                w.start,
                w.end,
                w.text,
                w.vector,
                VERSION if w.vector is not None else None,
            ),
        )

    def write_cue(self, db, key, cue, w, old_id=None):
        stage = role(cue.text)
        body = " ".join(words(cue.text)) + " rkstage" + stage
        row = db.execute(
            """INSERT INTO moments(id,video_id,start,"end",text,source,stage,document)
               VALUES(COALESCE(%s,nextval('moments_id_seq')),%s,%s,%s,%s,%s,%s,to_tsvector('simple',%s)) RETURNING id""",
            (old_id, key, cue.start, cue.end, cue.text, cue.source, stage, body),
        ).fetchone()
        self.insert_window(db, row["id"], w)

    def complete(self, key, cues, note=""):
        if not cues:
            raise ValueError("No text was found. Try a caption file or another indexing method.")
        cues = sorted(cues, key=lambda c: c.start)
        windows = self.prepare_windows(cues)
        with self.connect() as db:
            db.execute("DELETE FROM moments WHERE video_id=%s", (key,))
            for cue, w in zip(cues, windows, strict=True):
                self.write_cue(db, key, cue, w)
            db.execute("UPDATE videos SET status='ready',note=%s WHERE id=%s", (note, key))

    def candidates(self, targets, video, source):
        extra, args = constraints(video, source)
        query = " | ".join(sorted(targets))
        return self.rows(
            """WITH q AS (SELECT to_tsquery('simple',?) AS ts)
            SELECT m.id,m.video_id,m.start,m."end",m.text,m.source,m.stage,v.title,
                   -ts_rank(m.document,q.ts) AS relevance FROM moments m JOIN videos v ON v.id=m.video_id
            CROSS JOIN q WHERE v.status='ready' AND m.document @@ q.ts"""
            + extra
            + " ORDER BY relevance,m.id LIMIT 1500",
            [query, *args],
        )

    def nearest(self, embedding, video, source, k):
        extra, args = constraints(video, source)
        return self.rows(
            """SELECT m.id,m.video_id,m.start,m."end",m.text,m.source,m.stage,v.title,c.context,
             1-(c.embedding <=> ?) AS similarity FROM moments m JOIN videos v ON v.id=m.video_id
             JOIN chunks c ON c.moment_id=m.id WHERE v.status='ready' AND c.encoder=?"""
            + extra
            + " ORDER BY c.embedding <=> ?,m.id LIMIT ?",
            [embedding, VERSION, *args, embedding, k],
        )

    def moments(self, key):
        return self.rows(
            """SELECT id,video_id,start,"end",text,source,stage FROM moments
                 WHERE video_id=? ORDER BY start,id""",
            (key,),
        )


def open_index(home):
    dsn = os.getenv("REELKOSHA_DATABASE_URL")
    semantic = enabled()
    store = PostgresIndex(dsn, semantic) if dsn else LocalIndex(home / "search.sqlite", semantic)
    store.backfill()
    return store
