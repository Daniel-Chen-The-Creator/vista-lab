"""Secondary, explicitly post-hoc association experiment with a disjoint seed list."""

from __future__ import annotations

import math
from dataclasses import replace

import pandas as pd

from .benchmark import sequence_settings, validate
from .clock import Timeline
from .detect import Detector
from .model import DetectionConfig
from .scoring import root_mean_square
from .synthetic import Sequence, Synthetic


def challenge(base: dict, extension: dict, split: str = "test") -> pd.DataFrame:
    validate(base)
    if split not in ("development", "test"):
        raise ValueError("Unknown split")
    if extension["scene"] != "distractor":
        raise ValueError("This comparison is defined for the crossing scene")
    validate(
        {
            **base,
            "development_seeds": extension["development_seeds"],
            "test_seeds": extension["test_seeds"],
        }
    )
    seeds = [*extension["development_seeds"], *extension["test_seeds"]]
    if len(seeds) != len(set(seeds)) or set(seeds) & set(
        base["development_seeds"] + base["test_seeds"]
    ):
        raise ValueError("Follow-up seeds must be new and disjoint")
    cfg = DetectionConfig.from_snapshot(base["detector"])
    trailing = extension["trailing_frames"]
    if (
        type(trailing) is not int
        or not 1 <= trailing <= base["frames"]
        or not math.isfinite(extension["threshold_diameters"])
        or extension["threshold_diameters"] <= 0
    ):
        raise ValueError("Invalid terminal-error criterion")
    rows = []
    for seed in extension[split + "_seeds"]:
        spec = Sequence(scene="distractor", seed=seed, **sequence_settings(base))
        stream = Synthetic(spec)
        timeline = Timeline("synthetic", spec.fps)
        methods = {a: Detector(replace(cfg, association=a)) for a in ("instant", "trend")}
        errors = {a: [] for a in methods}
        for i, (im, t) in enumerate(stream.frames()):
            stamp = timeline.advance(t)
            observations = {a: method.update(im, stamp) for a, method in methods.items()}
            ref = stream.reference(i)
            for a, o in observations.items():
                d = o.detection
                errors[a].append(None if d is None else math.hypot(d.x - ref.x, d.y - ref.y))
        common = [i for i in range(spec.frames) if all(e[i] is not None for e in errors.values())]
        row = {"seed": seed, "common_n": len(common)}
        for a, e in errors.items():
            row[a + "_rmse_px"] = root_mean_square([e[i] for i in common]).value
            row[a + "_coverage"] = sum(v is not None for v in e) / len(e)
            # Missing terminal output counts as a failure, avoiding survivorship bias.
            row[a + "_terminal_failure"] = int(
                any(
                    v is None or v > 2 * spec.radius * extension["threshold_diameters"]
                    for v in e[-trailing:]
                )
            )
        row["delta_px"] = row["trend_rmse_px"] - row["instant_rmse_px"] if common else None
        rows.append(row)
    return pd.DataFrame(rows)
