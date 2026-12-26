"""Post-hoc metrics. This is the first component allowed to use future labels."""

from __future__ import annotations

import math
from bisect import bisect_left
from collections import defaultdict

import numpy as np

from .model import HORIZONS, VALID, Estimate, Metric, Reference, Sample, Scores


def error_px(e: Estimate, ref: Reference | None) -> float | None:
    if ref is None or ref.x is None or ref.y is None or e.x is None or e.y is None:
        return None
    return math.hypot(e.x - ref.x, e.y - ref.y)


def root_mean_square(errors: list[float]) -> Metric:
    value = math.sqrt(math.fsum(v * v for v in errors) / len(errors)) if errors else None
    return Metric(value, "px", len(errors))


def recovery_windows(samples: list[Sample]) -> list[dict]:
    """Only contiguous labels establish a visibility transition. None is unrecovered."""
    was_hidden = False
    current = None
    windows = []
    for s in samples:
        o = s.observation
        if s.reference is None:
            was_hidden = False
            current = None
            continue
        if not s.reference.visible:
            was_hidden = True
            current = None
            continue
        if was_hidden:
            current = {
                "start": o.stamp.index,
                "start_ms": o.stamp.t_ms,
                "end": None,
                "delay_ms": None,
            }
            windows.append(current)
            was_hidden = False
        if current is not None and o.detection is not None and o.status in VALID:
            current.update(end=o.stamp.index, delay_ms=o.stamp.t_ms - current["start_ms"])
            current = None
    return windows


def match_future(times: list[float], i: int, horizon_ms: int, tolerance_ms: float) -> int | None:
    """Nearest strictly future sample. Break exact ties towards the earlier time."""
    target = times[i] + horizon_ms
    if target > times[-1] + 1e-7 or horizon_ms <= 0:
        return None
    j = bisect_left(times, target, lo=i + 1)
    available = [k for k in (j - 1, j) if i < k < len(times)]
    if not available:
        return None
    best = min(available, key=lambda k: (round(abs(times[k] - target), 7), k))
    return best if abs(times[best] - target) <= tolerance_ms + 1e-7 else None


def forecast_metrics(samples: list[Sample], scores: Scores, tolerance: float) -> None:
    times = [s.observation.stamp.t_ms for s in samples]
    # Require a common origin and a shared future target for all reported methods.
    for horizon in HORIZONS:
        errors = defaultdict(list)
        for i, s in enumerate(samples):
            if s.observation.detection is None:
                continue
            j = match_future(times, i, horizon, tolerance)
            if j is None:
                continue
            r = samples[j].reference
            if r is None or r.x is None or r.y is None:
                continue
            points = {
                (a, f.method): f
                for a, e in s.estimates.items()
                for f in e.forecasts
                if f.horizon_ms == horizon
            }
            if any((a, method) not in points for a in scores for method in ("hold", "cv")):
                continue
            for key, f in points.items():
                errors[key].append(math.hypot(f.x - r.x, f.y - r.y))
        for algorithm, values in scores.items():
            for method in ("hold", "cv"):
                values[f"{method}_{horizon}_rmse_px"] = root_mean_square(
                    errors[(algorithm, method)]
                )


def score(samples: list[Sample], scene: str = "", tolerance_ms: float = 17) -> Scores:
    if not samples:
        return {}
    if tolerance_ms < 0 or not math.isfinite(tolerance_ms):
        raise ValueError("Forecast tolerance must be finite and nonnegative")
    algorithms = list(samples[0].estimates)
    if any(s.estimates.keys() != samples[0].estimates.keys() for s in samples):
        raise ValueError("Estimator coverage must use explicit missing samples")
    n = len(samples)
    visible = [s for s in samples if s.reference and s.reference.visible]
    misses = sum(s.observation.detection is None for s in visible)
    common = [
        s
        for s in samples
        if s.reference
        and s.reference.x is not None
        and all(e.x is not None for e in s.estimates.values())
    ]
    windows = recovery_windows(samples)
    latencies = [w["delay_ms"] for w in windows if w["delay_ms"] is not None]
    scores: Scores = {}
    for a in algorithms:
        valid = [s for s in samples if s.estimates[a].x is not None]
        errors = [v for s in valid if (v := error_px(s.estimates[a], s.reference)) is not None]
        shared = [v for s in common if (v := error_px(s.estimates[a], s.reference)) is not None]
        hidden = [
            v
            for s in valid
            if s.reference
            and not s.reference.visible
            and (v := error_px(s.estimates[a], s.reference)) is not None
        ]
        timings = [s.observation.elapsed_ms + s.estimates[a].elapsed_ms for s in samples]
        values = {
            "coverage": Metric(len(valid) / n, "fraction", n),
            "valid_outputs": Metric(len(valid), "frames", n),
            "visible_miss_rate": Metric(
                misses / len(visible) if visible else None, "fraction", len(visible)
            ),
            "rmse_px": root_mean_square(errors),
            "common_rmse_px": root_mean_square(shared),
            "occluded_rmse_px": root_mean_square(hidden),
            "recovery_ms": Metric(
                float(np.mean(latencies)) if latencies else None, "ms", len(latencies)
            ),
            "unrecovered": Metric(
                len(windows) - len(latencies) if windows else None, "episodes", len(windows)
            ),
            "median_ms": Metric(float(np.median(timings)), "ms", n),
            "p95_ms": Metric(float(np.percentile(timings, 95)), "ms", n),
            "max_error_px": Metric(max(errors, default=None), "px", len(errors)),
        }
        if scene == "stationary":
            xy = np.array([[s.estimates[a].x, s.estimates[a].y] for s in common], dtype=float)
            jitter = float(np.sqrt(np.var(xy, axis=0).sum())) if len(xy) > 1 else None
            values["jitter_px"] = Metric(jitter, "px", len(xy))
        if scene == "turn" and common:
            apex = max(
                (s for s in samples if s.reference and s.reference.x is not None),
                key=lambda s: s.reference.x,
            )
            t0 = apex.observation.stamp.t_ms
            near = [s for s in common if abs(s.observation.stamp.t_ms - t0) <= 350]
            if not near:
                values["turn_delay_ms"] = Metric(None, "ms", 0)
                values["turn_peak_error_px"] = Metric(None, "px", 0)
                scores[a] = values
                continue
            peak = max(near, key=lambda s: s.estimates[a].x)
            values["turn_delay_ms"] = Metric(peak.observation.stamp.t_ms - t0, "ms", len(near))
            values["turn_peak_error_px"] = Metric(
                max(error_px(s.estimates[a], s.reference) for s in near), "px", len(near)
            )
        scores[a] = values
    if "kalman" in algorithms or any(e.forecasts for s in samples for e in s.estimates.values()):
        forecast_metrics(samples, scores, tolerance_ms)
    return scores


def worst_frames(
    samples: list[Sample], algorithm: str, count: int = 3, separation_ms: float = 350
) -> list[tuple[int, float]]:
    """Select the largest labelled errors, suppressing nearby frames of the same episode."""
    ranked = []
    for i, s in enumerate(samples):
        e = error_px(s.estimates[algorithm], s.reference)
        if e is not None:
            ranked.append((i, e))
    selected = []
    for i, error in sorted(ranked, key=lambda pair: -pair[1]):
        t = samples[i].observation.stamp.t_ms
        if all(abs(t - samples[j].observation.stamp.t_ms) >= separation_ms for j, _ in selected):
            selected.append((i, error))
            if len(selected) >= count:
                break
    return selected
