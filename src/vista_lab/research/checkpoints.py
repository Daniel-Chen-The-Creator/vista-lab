"""Hold-out timing evidence, separate from nearest-sample residuals."""

import csv
import io
from collections import defaultdict
from statistics import fmean

import numpy as np

from ..hand import FINGERS
from .core import number
from .paper import fmt

COLUMNS = ("frame_index", "mode", "cycle", "finger", "cycle_ms")


def residuals(values, tolerance):
    if not values or not np.isfinite(values).all():
        raise ValueError("Supply finite independent event times.")
    v = np.abs(values)
    return dict(
        count=len(values),
        bias_ms=fmean(values),
        median_abs_ms=float(np.median(v)),
        p95_abs_ms=float(np.percentile(v, 95)),
        max_abs_ms=float(v.max()),
        within=int((v <= tolerance + 1e-7).sum()),
    )


def check_events(text, config, vision, samples):
    if not isinstance(text, str) or len(text) > 500_000:
        raise ValueError("Choose a UTF-8 checkpoint CSV under 500 kB.")
    fields = csv.DictReader(io.StringIO(text.lstrip("\ufeff")))
    if sorted(fields.fieldnames or []) != sorted(COLUMNS):
        raise ValueError("Use " + ",".join(COLUMNS) + " in the checkpoint CSV.")
    hand = config["hand"]
    anchors = {x for x in (config["anchor_frame"], config["second_frame"]) if x is not None}
    if any(vision[i]["clock_issue"] for i in anchors):
        raise ValueError("An anchor has an unreliable source timestamp.")
    output = []
    seen = set()
    for r in fields:
        if None in r or None in r.values():
            raise ValueError(f"Malformed checkpoint at line {fields.line_num}.")
        finger = r["finger"]
        if finger not in FINGERS or not samples.get(finger):
            raise ValueError("Select a finger with recorded samples.")
        if r["mode"] != hand["mode"] or int(r["cycle"]) != hand["cycle"]:
            raise ValueError("Timing check belongs to another mode or cycle.")
        i = number(int(r["frame_index"]), 0, len(vision) - 1, "Frame", integer=True)
        if i in anchors:
            raise ValueError("A fitting frame cannot be a held-out event.")
        if (i, finger) in seen:
            raise ValueError("Duplicate frame and finger in timing checks.")
        seen.add((i, finger))
        if vision[i]["clock_issue"]:
            raise ValueError(f"Frame {i} has a substituted timestamp.")
        actual = number(float(r["cycle_ms"]), samples[finger][0], samples[finger][-1], "Cycle time")
        mapped = vision[i]["target_ms"]
        error = mapped - actual
        output.append(
            dict(
                frame_index=i,
                mode=r["mode"],
                cycle=hand["cycle"],
                finger=finger,
                vision_ms=vision[i]["vision_ms"],
                cycle_ms=actual,
                mapped_ms=mapped,
                error_ms=error,
                within=int(abs(error) <= config["tolerance_ms"] + 1e-7),
            )
        )
    if not output:
        raise ValueError("Provide at least one event outside the fitted anchors.")
    output.sort(key=lambda r: (r["frame_index"], r["finger"]))
    groups = defaultdict(list)
    last = {}
    for row in output:
        f = row["finger"]
        if row["cycle_ms"] <= last.get(f, -1):
            raise ValueError("Each finger needs strictly increasing event times.")
        last[f] = row["cycle_ms"]
        groups[f].append(row["error_ms"])
    summary = residuals([r["error_ms"] for r in output], config["tolerance_ms"])
    per_finger = [
        dict(finger=f, **residuals(groups[f], config["tolerance_ms"]))
        for f in FINGERS
        if f in groups
    ]
    return summary, per_finger, output


def timing_page(p, study):
    m = study.summary["checkpoints"]
    p.page(
        "03   Independent events",
        "Clock prediction error",
        "Each event pairs a visual frame with a separately supplied cycle time. The fitted anchors are excluded. Positive error places the prediction later in the cycle.",
    )
    p.measures(
        [
            ("Events", str(m["count"])),
            ("Median absolute (ms)", fmt(m["median_abs_ms"])),
            ("Within tolerance", f"{m['within']} / {m['count']}"),
        ]
    )
    p.table(
        304,
        ["Finger", "Pairs", "Bias (ms)", "Median (ms)", "P95 (ms)", "Max (ms)"],
        [
            (
                r["finger"].title(),
                r["count"],
                *(fmt(r[k], 3) for k in ("bias_ms", "median_abs_ms", "p95_abs_ms", "max_abs_ms")),
            )
            for r in study.tables["checkpoint_stats"]
        ],
        [82, 55, 91, 102, 94, 96],
    )
    p.notes(
        [
            (
                "Interpretation",
                "Bias is signed. Median, P95 and maximum summarise absolute errors. Each event counts once. The independent observations do not change the fitted offset, rate or matched samples.",
            ),
            (
                "Provenance",
                "The archive includes all submitted event times and measured residuals. An analyst must establish that the events refer to the same occurrence and were observed independently of the fitted map. Simulated contacts cannot establish device latency.",
            ),
        ],
        top=517,
        step=102,
        size=11.2,
    )
