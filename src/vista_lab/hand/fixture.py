"""Chart projection for bundled synthetic examples. Time origins are mode-specific."""

import csv
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

from . import FINGERS

DATA = Path(__file__).with_name("data")
FIXTURE = {"id": "fixture", "label": "Synthetic fixture · M0 / M1"}


def projection(summary, traces, label: str) -> dict:
    cycles = {}
    origins = {}
    times = defaultdict(set)
    for row in traces:
        pair = (row["mode"], str(row["cycle"]))
        origins[pair] = min(int(row["t_ms"]), origins.get(pair, int(row["t_ms"])))
    for row in traces:
        mode, cycle, finger = row["mode"], str(row["cycle"]), row["finger"]
        local = int(row["t_ms"]) - origins[(mode, cycle)]
        times[cycle].add(local)
        bucket = cycles.setdefault(cycle, {"traces": {}, "contacts": {}, "origins": {}})
        bucket["origins"][mode] = origins[(mode, cycle)]
        series = bucket["traces"].setdefault(mode, {}).setdefault(finger, [])
        series.append([local, int(row["command_permille"]), int(row["fsr_adc"]), row["state"]])
    for row in summary:
        mode, cycle, finger = row["mode"], str(row["cycle"]), row["finger"]
        contact = row["contact_confirm_ms"]
        cycles[cycle]["contacts"].setdefault(mode, {})[finger] = (
            int(contact) if contact not in ("", None) else None
        )
    for cycle, bucket in cycles.items():
        bucket["times"] = sorted(times[cycle])
        for fingers in bucket["traces"].values():
            for series in fingers.values():
                series.sort()
    return {"cycles": cycles, "fingers": list(FINGERS), "label": label}


@lru_cache(maxsize=1)
def fixture():
    with (
        (DATA / "summary.csv").open(encoding="utf-8") as summary,
        (DATA / "traces.csv").open(encoding="utf-8") as traces,
    ):
        return projection(
            list(csv.DictReader(summary)), list(csv.DictReader(traces)), FIXTURE["label"]
        )
