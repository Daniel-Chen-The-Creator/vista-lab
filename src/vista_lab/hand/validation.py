"""A strict, stateful validator for full, simulation-only event logs."""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Iterable
from dataclasses import fields
from pathlib import Path

from ..calibration import Calibration
from ..db import encode
from .protocol import VERSION, MockHandAdapter, Reading, ZoneConfig

INPUTS = {f.name for f in fields(Reading)}
EXPECTED = INPUTS | {
    "schema_version",
    "kind",
    "run_id",
    "received_ms",
    "zone",
    "zone_state",
    "stable_count",
    "reason",
}
LIMIT = 16 * 1024


def _unique(pairs):
    values = {}
    for key, value in pairs:
        if key in values:
            raise ValueError("Duplicate key")
        values[key] = value
    return values


def _invalid(_):
    raise ValueError("Non-finite event number")


def validate_events(
    lines: Iterable[str], *, clock="synthetic", calibration: Calibration | None = None
) -> dict:
    """Check every field and replay the policy so a fabricated intent fails validation."""
    adapter = None
    reasons = Counter()
    triggers = []
    for index, line in enumerate(lines):
        try:
            if not line.strip() or len(line) > LIMIT:
                raise ValueError("Empty or oversized event")
            event = json.loads(line, object_pairs_hook=_unique, parse_constant=_invalid)
            if not isinstance(event, dict) or set(event) != EXPECTED:
                raise ValueError("Missing or extra event fields")
            if event["schema_version"] != VERSION:
                raise ValueError("Unsupported hand schema")
            if event["frame_index"] != index:
                raise ValueError(
                    "A complete stream must start at frame 0 and include every frame once"
                )
            if adapter is None:
                adapter = MockHandAdapter(
                    event["run_id"],
                    ZoneConfig(**event["zone"]),
                    clock=clock,
                    calibration=calibration,
                )
            reading = Reading(**{k: event[k] for k in INPUTS})
            correct = adapter.process(reading, now_ms=event["received_ms"])
            if encode(correct) != encode(event):
                raise ValueError(
                    "Event disagrees with stream identity, configuration or recomputed transition"
                )
            reasons[correct["reason"]] += 1
            if correct["kind"] == "mock_intent":
                triggers.append(index)
        except (ValueError, TypeError, OverflowError, RecursionError) as exc:
            raise ValueError(f"Invalid hand log at line {index + 1}: {exc}") from exc
    if adapter is None:
        raise ValueError("Empty hand log")
    return {
        "schema_version": VERSION,
        "run_id": adapter.run_id,
        "events": sum(reasons.values()),
        "intents": len(triggers),
        "intent_frames": triggers,
        "reasons": dict(reasons),
    }


def validate_file(path: Path, *, clock="synthetic", calibration: Calibration | None = None) -> dict:
    with path.open(encoding="utf-8") as file:
        return validate_events(
            iter(lambda: file.readline(LIMIT + 1), ""), clock=clock, calibration=calibration
        )
