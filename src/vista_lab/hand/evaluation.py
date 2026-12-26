"""Descriptive statistics for simulator data and replayable mock gate checks."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import replace
from statistics import mean, stdev

from ..db import Store
from . import FINGERS, MODES
from .importer import details
from .protocol import TARGET_ID, MockHandAdapter, Reading, ZoneConfig

COMPARE = """
SELECT s.mode, s.cycle, s.finger, s.held_permille, s.peak_adc,
       s.mean_hold_adc, s.contact_confirm_ms,
       max(t.fsr_adc) AS sampled_peak,
       avg(CASE WHEN state='HOLD' THEN t.fsr_adc END) AS sampled_mean,
       max(t.command_permille) AS peak_command,
       sum(t.fault!='NONE') AS fault_samples,
       min(CASE WHEN state='CONTACT' THEN local_ms END) AS contact_time,
       min(CASE WHEN state='HOLD' THEN local_ms END) AS hold_time
FROM hand_summary s JOIN hand_relative t USING(batch_id,mode,cycle,finger)
WHERE s.batch_id=?
GROUP BY s.mode,s.cycle,s.finger ORDER BY s.mode,s.cycle,s.finger
"""


def _describe(values) -> dict:
    valid = [v for v in values if v is not None]
    return {
        "n": len(valid),
        "mean": mean(valid) if valid else None,
        "sd": stdev(valid) if len(valid) > 1 else None,
    }


def evaluate_batch(store: Store, identity: str) -> dict:
    info = details(store, identity)
    records = store.db.execute(COMPARE, (identity,)).fetchall()
    modes = {}
    attributes = ("held_permille", "peak_adc", "mean_hold_adc", "contact_confirm_ms")
    for mode in MODES:
        rows = [r for r in records if r["mode"] == mode]
        if not rows:
            continue
        by_cycle = defaultdict(list)
        for r in rows:
            by_cycle[r["cycle"]].append(r)
        measures = {}
        for field in attributes:
            # Give each complete cycle one vote. A missing confirmation is never a zero.
            measures[field] = _describe(
                mean(r[field] for r in group)
                for group in by_cycle.values()
                if all(r[field] is not None for r in group)
            )
        fingers = {
            f: {key: _describe(r[key] for r in rows if r["finger"] == f) for key in attributes}
            for f in FINGERS
        }
        modes[mode] = {"cycles": len(by_cycle), "fingers": fingers, "cycle_means": measures}
    hold_deltas = [
        abs(r["sampled_mean"] - r["mean_hold_adc"])
        for r in records
        if r["sampled_mean"] is not None and r["mean_hold_adc"] is not None
    ]
    confirmed = [r for r in records if r["contact_confirm_ms"] is not None]

    # Fixture records the first HOLD. The public example has an explicit CONTACT step.
    def contact(r):
        return r["contact_time"] if r["contact_time"] is not None else r["hold_time"]

    return {
        "source": info["source"],
        "summary_sha256": info["summary_sha256"],
        "traces_sha256": info["traces_sha256"],
        "summary_rows": info["summary_rows"],
        "trace_rows": info["trace_rows"],
        "modes": modes,
        "audit": {
            "peak_matches": sum(r["sampled_peak"] == r["peak_adc"] for r in records),
            "command_matches": sum(r["peak_command"] == r["held_permille"] for r in records),
            "mean_pairs": len(hold_deltas),
            "max_hold_difference": max(hold_deltas, default=None),
            "confirmation_pairs": len(confirmed),
            "confirmation_matches": sum(r["contact_confirm_ms"] == contact(r) for r in confirmed),
            "m0_null": sum(r["mode"] == "M0" and r["contact_confirm_ms"] is None for r in records),
            "flagged_samples": sum(r["fault_samples"] for r in records),
        },
    }


def challenge_gate() -> list[dict]:
    """Challenge the final reading or request plane units without a calibration."""
    z = ZoneConfig()
    template = Reading(
        0,
        0,
        "synthetic",
        None,
        "image",
        "px",
        TARGET_ID,
        "observed",
        "observed",
        (400, 200),
        (400, 200),
        (0, 0),
        250,
        (400, 200),
    )
    rows = []
    cases = (
        ("Valid entry", {}, 0),
        (
            "Prediction only",
            dict(observation_status="missing", estimate_status="predicted", raw_position=None),
            0,
        ),
        (
            "Lost target",
            dict(
                observation_status="lost",
                estimate_status="lost",
                raw_position=None,
                position=None,
                velocity=None,
                forecast=None,
            ),
            0,
        ),
        ("Expired sample", {}, z.ttl_ms + 1),
        ("Reversed time", dict(timestamp_ms=40), 0),
        ("Repaired time", dict(clock_source="fps_fallback", clock_issue="duplicate_timestamp"), 0),
        ("Wrong coordinates", dict(coordinate_frame="plane"), 0),
        ("Millimetres without calibration", {}, 0, "mm"),
        ("Excess motion", dict(velocity=(z.max_speed + 1, 0)), 0),
    )
    for name, changes, delay, *units in cases:
        policy = replace(z, units=units[0]) if units else z
        gate = MockHandAdapter("challenge", policy)
        intents = 0
        for i in range(z.stable_frames):
            r = replace(template, frame_index=i, timestamp_ms=i * 20)
            if i == z.stable_frames - 1:
                r = replace(r, **changes)
            event = gate.process(r, now_ms=i * 20 + (delay if i == z.stable_frames - 1 else 0))
            intents += int(event["kind"] == "mock_intent")
        rows.append({"case": name, "result": event["reason"], "intents": intents})
    return rows
