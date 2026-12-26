"""Causal baselines and a constant-velocity Kalman filter in image coordinates."""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from time import perf_counter

import numpy as np

from .model import HORIZONS, Detection, Estimate, Forecast, Observation

ALGORITHMS = {"raw": "1.0", "ema": "1.0", "kalman": "1.0"}


@dataclass(frozen=True)
class FilterConfig:
    ema_tau_ms: float = 90.0
    measurement_sd_px: float = 1.8
    acceleration_sd_px_s2: float = 400.0
    initial_speed_sd_px_s: float = 300.0

    def __post_init__(self):
        for key, value in vars(self).items():
            if (
                type(value) not in (int, float)
                or not math.isfinite(value)
                or not 1e-9 < value < 1e9
            ):
                raise ValueError(f"{key} must be finite and positive within numerical bounds")


def forecasts(estimate: Estimate) -> tuple[Forecast, ...]:
    """Each forecast uses only a state at the time of issue, including its velocity."""
    x, y, vx, vy = estimate.x, estimate.y, estimate.vx, estimate.vy
    if x is None or y is None:
        return ()
    points = []
    for h in HORIZONS:
        if vx is not None and vy is not None:
            points.append(Forecast(h, "cv", x + vx * h / 1000, y + vy * h / 1000))
        points.append(Forecast(h, "hold", x, y))
    return tuple(points)


class ConstantVelocity:
    """The state is [x, y, vx, vy]. Position is measured in pixels, time in seconds."""

    def __init__(self, cfg: FilterConfig):
        self.cfg = cfg
        self.r = np.eye(2) * cfg.measurement_sd_px**2
        self.h = np.eye(2, 4)
        self.identity = np.eye(4)
        self.x: np.ndarray | None = None
        self.p: np.ndarray | None = None

    def reset(self):
        self.x = None
        self.p = None

    def initialize(self, d: Detection) -> None:
        self.x = np.array([d.x, d.y, 0.0, 0.0])
        self.p = np.diag(
            [self.cfg.measurement_sd_px**2] * 2 + [self.cfg.initial_speed_sd_px_s**2] * 2
        )

    def predict(self, dt: float) -> None:
        """A fresh independent acceleration perturbation acts over this interval."""
        if dt <= 0 or not math.isfinite(dt):
            raise ValueError("Prediction requires positive elapsed seconds")
        if self.x is None or self.p is None:
            raise ValueError("Initialize the filter before predicting")
        transition = np.eye(4)
        transition[0, 2] = transition[1, 3] = dt
        g = np.array([[dt**2 / 2, 0], [0, dt**2 / 2], [dt, 0], [0, dt]])
        q = (g @ g.T) * self.cfg.acceleration_sd_px_s2**2
        self.x = transition @ self.x
        self.p = transition @ self.p @ transition.T + q

    def correct(self, d: Detection) -> None:
        if self.x is None or self.p is None:
            raise ValueError("Initialize the filter before correcting")
        innovation = np.array([d.x, d.y]) - self.h @ self.x
        residual_cov = self.h @ self.p @ self.h.T + self.r
        gain = np.linalg.solve(residual_cov, self.h @ self.p).T
        self.x = self.x + gain @ innovation
        # Joseph form and explicit symmetry limit roundoff in long streams.
        residual = self.identity - gain @ self.h
        self.p = residual @ self.p @ residual.T + gain @ self.r @ gain.T
        self.p = (self.p + self.p.T) * 0.5


class Estimators:
    """Update all algorithms once per observation. There is no future-frame argument."""

    def __init__(self, coast_ms: float, cfg: FilterConfig):
        self.cfg = cfg
        self.coast_ms = coast_ms
        self.kalman = ConstantVelocity(cfg)
        self.reset()

    def reset(self):
        self.last_update: float | None = None
        self.ema_xy: tuple[float, float] | None = None
        self.kalman.reset()

    def _raw(self, o: Observation, age: float) -> Estimate:
        d = o.detection
        return Estimate("raw", o.status, d.x, d.y, d.vx, d.vy) if d else Estimate("raw", o.status)

    def _ema(self, o: Observation, age: float) -> Estimate:
        d = o.detection
        if not d:
            if self.ema_xy is None:
                return Estimate("ema", "lost")
            return Estimate("ema", "predicted", *self.ema_xy, 0.0, 0.0)
        if self.ema_xy is None:
            self.ema_xy = (d.x, d.y)
            return Estimate("ema", o.status, d.x, d.y, 0.0, 0.0)
        px, py = self.ema_xy
        # Continuous-time smoothing at irregular measurement intervals.
        alpha = -math.expm1(-age / self.cfg.ema_tau_ms)
        x, y = px + alpha * (d.x - px), py + alpha * (d.y - py)
        self.ema_xy = (x, y)
        return Estimate("ema", o.status, x, y, (x - px) * 1000 / age, (y - py) * 1000 / age)

    def _kalman(self, o: Observation, age: float) -> Estimate:
        kf = self.kalman
        d = o.detection
        if kf.x is None:
            if not d:
                return Estimate("kalman", "lost")
            kf.initialize(d)
        else:
            kf.predict(o.stamp.dt_ms / 1000)
            if d:
                kf.correct(d)
        return Estimate("kalman", o.status if d else "predicted", *map(float, kf.x))

    def update(self, o: Observation) -> dict[str, Estimate]:
        now = o.stamp.t_ms
        age = now - self.last_update if self.last_update is not None else math.inf
        if age > self.coast_ms or age <= 0:
            self.reset()
        result = {}
        for step in (self._raw, self._ema, self._kalman):
            start = perf_counter()
            e = step(o, age)
            future = forecasts(e)
            result[e.algorithm] = replace(
                e, forecasts=future, elapsed_ms=(perf_counter() - start) * 1000
            )
        if o.detection is not None:
            self.last_update = now
        return result
