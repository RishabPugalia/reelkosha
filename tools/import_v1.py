"""Copy a stopped V1 or V2 data directory to a new V3 store. Never update the source."""

import argparse
import os
import shutil
import sqlite3
import sys
import tempfile
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from reelkosha.models import enabled
from reelkosha.search import Cue
from reelkosha.storage import LocalIndex, PostgresIndex


def migrate(source: Path, target: Path, dsn=None):
    source = source.resolve()
    target = target.resolve()
    db = source / "search.sqlite"
    if not db.is_file():
        raise ValueError("Select a V1 or V2 data directory containing search.sqlite.")
    if target == source or source in target.parents or target in source.parents or target.exists():
        raise ValueError("Choose a new, separate destination that does not exist.")
    target.parent.mkdir(exist_ok=True, parents=True)
    if dsn:
        import psycopg

        with psycopg.connect(dsn) as conn:
            if conn.execute("SELECT to_regclass('videos')").fetchone()[0] is not None:
                raise ValueError("Choose a fresh PostgreSQL database before launching the app.")
    with tempfile.TemporaryDirectory(dir=target.parent) as base:
        staged = Path(base) / "data"
        (staged / "uploads").mkdir(parents=True)
        with (
            closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as original,
            closing(sqlite3.connect(staged / "search.sqlite")) as backup,
        ):
            original.backup(backup)
        index = LocalIndex(staged / "search.sqlite", semantic=False)
        items = index.videos()
        for v in items:
            if v["sample"]:
                continue
            key = v["id"]
            if not key.isalnum() or v["ext"] not in {".mp4", ".webm"}:
                raise ValueError("Invalid media identifier or file extension.")
            for ext in (v["ext"], ".jpg"):
                src = source / "uploads" / (key + ext)
                if src.is_symlink() or not src.is_file():
                    raise ValueError(f"Missing or invalid media asset {key + ext}")
                shutil.copy2(src, staged / "uploads" / src.name)
        if dsn:
            pg = PostgresIndex(dsn, enabled())
            with pg.connect() as conn:
                for v in items:
                    conn.execute(
                        """INSERT INTO videos(id,title,duration,ext,sample,status,note,created)
                        VALUES (%(id)s,%(title)s,%(duration)s,%(ext)s,%(sample)s,%(status)s,%(note)s,%(created)s)""",
                        v,
                    )
                    moments = index.moments(v["id"])
                    cues = [Cue(m["start"], m["end"], m["text"], m["source"]) for m in moments]
                    for old, cue, w in zip(moments, cues, pg.prepare_windows(cues), strict=True):
                        pg.write_cue(conn, v["id"], cue, w, old["id"])
                conn.execute(
                    "SELECT setval('moments_id_seq',COALESCE(MAX(id),1),MAX(id) IS NOT NULL) FROM moments"
                )
            for file in staged.glob("search.sqlite*"):
                file.unlink()
        else:
            index.semantic = enabled()
            index.backfill()
        staged.rename(target)
    return len(items)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("v1_data", type=Path)
    parser.add_argument(
        "--destination", type=Path, default=Path(os.getenv("REELKOSHA_DATA", ROOT / "data"))
    )
    args = parser.parse_args()
    n = migrate(args.v1_data, args.destination, os.getenv("REELKOSHA_DATABASE_URL"))
    print(f"Imported {n} videos. Copied media to {args.destination.resolve()}.")
