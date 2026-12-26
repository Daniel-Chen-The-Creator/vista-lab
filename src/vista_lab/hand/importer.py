"""Read a v1 CSV pair into a private, idempotent SQLite transaction."""

from __future__ import annotations

import csv
import io
import math
import re
import sqlite3
from collections import defaultdict
from datetime import UTC, datetime

from ..db import Store
from . import FINGERS, MODES
from .files import Pair
from .fixture import projection

SUMMARY = [
    "source",
    "mode",
    "cycle",
    "finger",
    "contact_confirm_ms",
    "held_permille",
    "peak_adc",
    "mean_hold_adc",
]
TRACES = [
    "source",
    "mode",
    "cycle",
    "t_ms",
    "finger",
    "state",
    "command_permille",
    "fsr_adc",
    "fault",
]


def _rows(data: bytes, columns: list[str]):
    name = "summary" if columns == SUMMARY else "traces"
    with io.TextIOWrapper(io.BytesIO(data), encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, strict=True)
        names = reader.fieldnames or []
        missing = set(columns) - set(names)
        if missing or len(names) != len(set(names)) or "" in names:
            raise ValueError(f"Missing or duplicate {name} columns. Required: {', '.join(columns)}")
        count = 0
        for row in reader:
            if None in row or None in row.values():
                raise ValueError(f"Wrong number of columns at {name} line {reader.line_num}")
            count += 1
            yield row
        if not count:
            raise ValueError(f"Empty {name} dataset")


def _integer(token: str, bound: int = 2**53 - 1, minimum: int = 0) -> int:
    if not re.fullmatch("[0-9]{1,16}", token) or not minimum <= int(token) <= bound:
        raise ValueError(f"Expected an integer in [{minimum}, {bound}]")
    return int(token)


def _label(value: str) -> str:
    if not re.fullmatch("[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}", value):
        raise ValueError("Invalid simulation source, state or fault label")
    return value


def _key(row: dict, source: str) -> tuple[str, int, str]:
    if row["source"] != source:
        raise ValueError("Mixed source labels in one HandSim batch")
    if row["mode"] not in MODES or row["finger"] not in FINGERS:
        raise ValueError("Expected M0 or M1 and a named v1 finger")
    return row["mode"], _integer(row["cycle"], minimum=1), row["finger"]


def _summaries(pair: Pair):
    entries = {}
    fingers = defaultdict(set)
    source = None
    for row in _rows(pair.summary, SUMMARY):
        if source is None:
            source = _label(row["source"])
        key = _key(row, source)
        if key in entries:
            raise ValueError("Duplicate per-finger summary")
        fingers[key[:2]].add(key[2])
        contact = _integer(row["contact_confirm_ms"]) if row["contact_confirm_ms"] else None
        if key[0] == "M0" and contact is not None:
            raise ValueError("An M0 contact confirmation must be empty")
        mean = float(row["mean_hold_adc"]) if row["mean_hold_adc"] else None
        if mean is not None and (not math.isfinite(mean) or mean < 0):
            raise ValueError("Invalid mean hold ADC")
        entries[key] = (
            contact,
            _integer(row["held_permille"], 1000),
            _integer(row["peak_adc"]),
            mean,
        )
    if any(v != set(FINGERS) for v in fingers.values()):
        raise ValueError("Each mode and cycle must include all five fingers")
    return source, entries


def _samples(pair: Pair, identity: str, source: str, entries: dict, windows: dict):
    last = {}
    for row in _rows(pair.traces, TRACES):
        key = _key(row, source)
        if key not in entries:
            raise ValueError("Sample has no matching per-finger summary")
        t = _integer(row["t_ms"])
        if t <= last.get(key, -1):
            raise ValueError("Duplicate or reversed sample time within a finger series")
        last[key] = t
        mode, cycle, finger = key
        span = windows.setdefault((mode, cycle), [t, t, 0])
        span[0] = min(span[0], t)
        span[1] = max(span[1], t)
        span[2] += 1
        yield (
            identity,
            mode,
            cycle,
            t,
            finger,
            _label(row["state"]),
            _integer(row["command_permille"], 1000),
            _integer(row["fsr_adc"]),
            _label(row["fault"]),
        )
    if last.keys() != entries.keys():
        raise ValueError("One or more fingers have no samples")
    previous = {}
    for (mode, _), (lo, hi, _) in sorted(windows.items()):
        if lo <= previous.get(mode, -1):
            raise ValueError("Cycle clocks must continue within each mode")
        previous[mode] = hi
    for key, (contact, *_) in entries.items():
        lo, hi, _ = windows[key[:2]]
        if contact is not None and contact > hi - lo:
            raise ValueError("Contact time is outside its local cycle")


def details(store: Store, identity: str) -> dict:
    db = store.db
    batch = db.execute("SELECT * FROM hand_batches WHERE batch_id=?", (identity,)).fetchone()
    if not batch:
        raise ValueError("Unknown hand batch")
    result = dict(batch)
    cycles = db.execute(
        "SELECT mode,cycle,samples FROM hand_cycles WHERE batch_id=? ORDER BY mode,cycle",
        (identity,),
    ).fetchall()
    result["cycles"] = {mode: [r["cycle"] for r in cycles if r["mode"] == mode] for mode in MODES}
    result["summary_rows"] = db.execute(
        "SELECT count(*) FROM hand_summary WHERE batch_id=?", (identity,)
    ).fetchone()[0]
    result["trace_rows"] = sum(row["samples"] for row in cycles)
    return result


def import_pair(store: Store, pair: Pair, *, reference: bool = False) -> dict:
    """A malformed or interrupted import leaves no batch. Replays are read-only."""
    identity = pair.identity
    db = store.db
    try:
        with db:
            db.execute("BEGIN IMMEDIATE")
            exists = db.execute(
                "SELECT 1 FROM hand_batches WHERE batch_id=?", (identity,)
            ).fetchone()
            if not exists:
                source, entries = _summaries(pair)
                db.execute(
                    "INSERT INTO hand_batches VALUES(?,?,?,?,?)",
                    (identity, datetime.now(UTC).isoformat(), source, *pair.hashes),
                )
                db.executemany(
                    "INSERT INTO hand_summary VALUES(?,?,?,?,?,?,?,?)",
                    ((identity, *k, *v) for k, v in entries.items()),
                )
                spans = {}
                db.executemany(
                    "INSERT INTO hand_traces VALUES(?,?,?,?,?,?,?,?,?)",
                    _samples(pair, identity, source, entries, spans),
                )
                db.executemany(
                    "INSERT INTO hand_cycles VALUES(?,?,?,?,?,?)",
                    ((identity, *k, *v) for k, v in spans.items()),
                )
            info = details(store, identity)
            if reference and (
                info["summary_rows"] != 200
                or info["trace_rows"] != 130000
                or any(len(ids) != 20 for ids in info["cycles"].values())
            ):
                raise ValueError(
                    "Expected the full reference counts of 200 summaries, 130000 samples and 20 cycles per mode"
                )
            return {**info, "imported": not bool(exists)}
    except (csv.Error, sqlite3.IntegrityError) as exc:
        raise ValueError("Invalid HandSim rows or duplicate sample keys") from exc


def label(info: dict) -> str:
    return f"{info['source']} · {info['batch_id'][:8]}"


def batches(store: Store) -> list[dict]:
    return [
        {"id": r["batch_id"], "label": label(r)}
        for r in store.db.execute("SELECT * FROM hand_batches ORDER BY created_utc DESC")
    ]


def get_cycle(store: Store, identity: str, cycle: int | None = None) -> dict:
    info = details(store, identity)
    ids = sorted(set(info["cycles"]["M0"] + info["cycles"]["M1"]))
    selected = ids[0] if cycle is None else cycle
    if selected not in ids:
        raise ValueError("Unknown hand cycle")
    params = identity, selected
    entries = store.db.execute(
        "SELECT * FROM hand_summary WHERE batch_id=? AND cycle=?", params
    ).fetchall()
    samples = store.db.execute(
        "SELECT * FROM hand_traces WHERE batch_id=? AND cycle=?", params
    ).fetchall()
    data = projection(entries, samples, label(info))
    return {**data, "cycle_ids": ids}
