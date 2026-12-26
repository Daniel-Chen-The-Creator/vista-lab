"""Append-only experiment storage. Only completed chunk transactions become visible."""

from __future__ import annotations

import json
import platform
import sqlite3
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import cv2
import numpy as np

from . import __version__
from .model import (
    Detection,
    Estimate,
    Experiment,
    Forecast,
    Metric,
    Observation,
    Reference,
    Sample,
    Scores,
    Stamp,
)


def encode(obj: object) -> str:
    return json.dumps(
        obj, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")
    )


def environment() -> dict:
    return {
        "python": platform.python_version(),
        "platform": platform.system(),
        "release": platform.release(),
        "machine": platform.machine(),
        "numpy": np.__version__,
        "opencv": cv2.__version__,
        "sqlite": sqlite3.sqlite_version,
        "opencv_threads": cv2.getNumThreads(),
    }


class Store:
    """Create one Store per thread. WAL permits replay while another run is written."""

    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(exist_ok=True, parents=True)
        self.db = sqlite3.connect(path, timeout=20)
        self.db.row_factory = sqlite3.Row
        version = self.db.execute("PRAGMA user_version").fetchone()[0]
        if version > 2:
            self.db.close()
            raise ValueError("This database requires a newer VISTA Lab release.")
        self.db.executescript(Path(__file__).with_name("schema.sql").read_text(encoding="utf-8"))

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.db.close()

    def begin(
        self,
        *,
        source: str,
        input_id: str,
        scene: str,
        width: int,
        height: int,
        fps: float,
        config: dict,
        seed: int | None = None,
        calibration_id: str | None = None,
    ) -> str:
        rid = uuid4().hex
        now = datetime.now(UTC).isoformat(timespec="microseconds")
        with self.db:
            self.db.execute(
                """INSERT INTO runs(run_id,created_utc,status,source,input_id,scene,
              seed,width,height,fps,app_version,calibration_id,config_json,environment_json)
              VALUES (?,?,'recording',?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    rid,
                    now,
                    source,
                    input_id,
                    scene,
                    seed,
                    width,
                    height,
                    fps,
                    __version__,
                    calibration_id,
                    encode(config),
                    encode(environment()),
                ),
            )
        return rid

    def append(self, rid: str, batch: list[Sample]) -> None:
        if not batch:
            return
        obs, labels, estimates, predictions, events = [], [], [], [], []
        for s in batch:
            o = s.observation
            t = o.stamp
            prefix = (rid, t.index)
            d = o.detection
            coords = (d.x, d.y, d.radius, d.quality, d.vx, d.vy) if d else (None,) * 6
            obs.append(
                (
                    *prefix,
                    t.t_ms,
                    t.dt_ms,
                    t.source_ms,
                    t.clock,
                    t.issue,
                    o.status,
                    *coords,
                    o.elapsed_ms,
                )
            )
            r = s.reference
            if r:
                if r.index != t.index:
                    raise ValueError("Annotation index does not match frame")
                labels.append((*prefix, r.x, r.y, int(r.visible)))
            for name, e in s.estimates.items():
                estimates.append((*prefix, name, e.status, e.x, e.y, e.vx, e.vy, e.elapsed_ms))
                predictions.extend(
                    (*prefix, name, f.horizon_ms, f.method, f.x, f.y) for f in e.forecasts
                )
            events.extend((*prefix, e["kind"], encode(e)) for e in s.events)
        with self.db:
            update = self.db.execute(
                """UPDATE runs SET frame_count=frame_count+?
             WHERE run_id=? AND status='recording' AND frame_count=?""",
                (len(batch), rid, batch[0].observation.stamp.index),
            )
            if update.rowcount != 1:
                raise ValueError("Run is closed or this chunk does not start at the next frame")
            self.db.executemany(
                "INSERT INTO observations VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", obs
            )
            self.db.executemany("INSERT INTO annotations VALUES (?,?,?,?,?)", labels)
            self.db.executemany("INSERT INTO estimates VALUES (?,?,?,?,?,?,?,?,?)", estimates)
            self.db.executemany("INSERT INTO predictions VALUES (?,?,?,?,?,?,?)", predictions)
            self.db.executemany("INSERT INTO events VALUES (?,?,?,?)", events)

    def finish(self, rid: str, scores: Scores, *, error: str | None = None) -> None:
        with self.db:
            result = self.db.execute(
                """UPDATE runs SET status=?, error=?
              WHERE run_id=? AND status='recording'""",
                ("interrupted" if error else "complete", error, rid),
            )
            if result.rowcount != 1:
                raise ValueError("Run already closed")
            self._save_scores(rid, scores)

    def _save_scores(self, rid: str, scores: Scores) -> None:
        self.db.executemany(
            "INSERT INTO metrics VALUES (?,?,?,?,?,?)",
            (
                (rid, algorithm, key, metric.value, metric.unit, metric.n)
                for algorithm, items in scores.items()
                for key, metric in items.items()
            ),
        )

    def rescore(self, rid: str) -> Scores:
        from .scoring import score

        exp = self.load(rid)
        rid = exp.meta["run_id"]
        result = score(exp.samples, exp.meta["scene"], exp.meta["config"].get("tolerance_ms", 17))
        with self.db:
            self.db.execute("DELETE FROM metrics WHERE run_id=?", (rid,))
            self._save_scores(rid, result)
        return result

    def runs(self) -> list[dict]:
        rows = self.db.execute("""SELECT run_id,created_utc,status,source,scene,seed,width,height,
                            fps,frame_count FROM runs ORDER BY rowid DESC""")
        return [dict(row) for row in rows]

    def info(self, rid: str = "latest") -> dict:
        if rid == "latest":
            row = self.db.execute("SELECT * FROM runs ORDER BY rowid DESC LIMIT 1").fetchone()
        else:
            row = self.db.execute("SELECT * FROM runs WHERE run_id=?", (rid,)).fetchone()
        if row is None:
            raise ValueError("No matching experiment. Start a synthetic demo first.")
        meta = dict(row)
        for key in ("environment", "config"):
            meta[key] = json.loads(meta.pop(key + "_json"))
        return meta

    def load(self, rid: str = "latest") -> Experiment:
        # A consistent snapshot, even while another connection commits more frames.
        self.db.execute("BEGIN")
        with self.db:
            meta = self.info(rid)
            arg = (meta["run_id"],)
            rows = self.db.execute(
                "SELECT * FROM observations WHERE run_id=? ORDER BY frame_index", arg
            )
            by_index = {}
            for r in rows:
                t = Stamp(*r[1:7])
                d = Detection(*r[8:14]) if r["x_px"] is not None else None
                by_index[t.index] = Sample(Observation(t, r["status"], d, r["detection_ms"]), {})
            for r in self.db.execute("SELECT * FROM annotations WHERE run_id=?", arg):
                by_index[r[1]].reference = Reference(*r[1:4], bool(r[4]))
            forecasts = defaultdict(list)
            for r in self.db.execute(
                """SELECT * FROM predictions WHERE run_id=?
                ORDER BY frame_index,algorithm,horizon_ms,method""",
                arg,
            ):
                forecasts[(r[1], r[2])].append(Forecast(*r[3:]))
            for r in self.db.execute("SELECT * FROM estimates WHERE run_id=?", arg):
                by_index[r[1]].estimates[r[2]] = Estimate(
                    *r[2:8], tuple(forecasts[(r[1], r[2])]), r[8]
                )
            for r in self.db.execute(
                "SELECT * FROM events WHERE run_id=? ORDER BY frame_index,kind", arg
            ):
                by_index[r[1]].events.append(json.loads(r[3]))
            metrics: Scores = {}
            for r in self.db.execute("SELECT * FROM metrics WHERE run_id=?", arg):
                metrics.setdefault(r[1], {})[r[2]] = Metric(*r[3:])
        return Experiment(meta, list(by_index.values()), metrics)

    def group_metrics(self) -> list[dict]:
        """Aggregate one precomputed score per complete run, not individual frames."""
        return [
            dict(r)
            for r in self.db.execute("""
          SELECT scene,algorithm,name,unit,count(*) AS runs,count(value) AS valid_runs,
                 avg(value) AS mean_value,sum(n) AS denominator
          FROM metrics JOIN runs USING(run_id) WHERE status='complete'
          GROUP BY scene,algorithm,name,unit ORDER BY scene,algorithm,name""")
        ]

    def audit(self, rid: str = "latest") -> dict:
        meta = self.info(rid)
        arg = (meta["run_id"],)
        row = dict(
            self.db.execute(
                """
          SELECT count(*) AS frames, count(*)-count(DISTINCT t_ms) AS duplicate_times,
            count(*)-count(DISTINCT frame_index) AS duplicate_indices,
            count(*)-count(x_px) AS missing_centres,
            count(issue) AS time_repairs, coalesce(max(frame_index)+1-count(*),0) AS index_gaps,
            coalesce(sum(CASE WHEN dt_ms<=0 AND frame_index>0 THEN 1 ELSE 0 END),0) AS invalid_dt
          FROM observations WHERE run_id=?""",
                arg,
            ).fetchone()
        )
        row["incomplete_estimates"] = self.db.execute(
            """
          SELECT count(*) FROM (SELECT o.frame_index FROM observations o LEFT JOIN estimates e
          USING(run_id,frame_index) WHERE run_id=? GROUP BY o.frame_index HAVING count(algorithm)<>?)
          """,
            (*arg, len(meta["config"]["algorithms"])),
        ).fetchone()[0]
        row["missing_labels"] = (
            row["frames"]
            - self.db.execute("SELECT count(*) FROM annotations WHERE run_id=?", arg).fetchone()[0]
        )
        row["consistent"] = row["frames"] == meta["frame_count"] and not any(
            row[k]
            for k in (
                "duplicate_indices",
                "duplicate_times",
                "index_gaps",
                "invalid_dt",
                "incomplete_estimates",
            )
        )
        return row
