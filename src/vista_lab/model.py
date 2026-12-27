"""Shared types. Time on disk is in milliseconds. Internal velocities use seconds."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Literal

import numpy as np
from numpy.typing import NDArray

Image = NDArray[np.uint8]
Point = tuple[float, float]
Status = Literal["observed", "reacquired", "predicted", "lost", "missing"]
VALID = ("observed", "reacquired")
HORIZONS = (100, 250, 500)


@dataclass(frozen=True)
class DetectionConfig:
    hue_low: int = 4
    hue_high: int = 26
    saturation_min: int = 125
    value_min: int = 75
    min_area_px2: float = 165.0
    min_circularity: float = 0.70
    max_speed_px_s: float = 800.0
    gate_margin_px: float = 18.0
    coast_ms: float = 350.0
    shape: Literal["disc", "blur", "elongated"] = "disc"
    association: Literal["instant", "trend"] = "trend"

    @classmethod
    def from_snapshot(cls, values: dict) -> DetectionConfig:
        # Protocols recorded before the association follow-up used the last displacement.
        return cls(**{"association": "instant", **values})

    def __post_init__(self) -> None:
        if self.shape not in ("disc", "blur", "elongated"):
            raise ValueError("Unknown shape profile")
        if self.association not in ("instant", "trend"):
            raise ValueError("Unknown association rule")
        for name in ("hue_low", "hue_high", "saturation_min", "value_min"):
            value = getattr(self, name)
            if type(value) is not int or not 0 <= value <= (179 if "hue" in name else 255):
                raise ValueError(f"Invalid OpenCV HSV component: {name}")
        for name in ("min_area_px2", "max_speed_px_s", "gate_margin_px", "coast_ms"):
            value = getattr(self, name)
            if type(value) not in (int, float) or not 0 < value < 1e12 or not math.isfinite(value):
                raise ValueError(f"{name} must be positive and finite")
        if type(self.min_circularity) not in (int, float) or not 0 < self.min_circularity <= 1:
            raise ValueError("min_circularity must be in (0, 1]")


@dataclass(frozen=True)
class Stamp:
    index: int
    t_ms: float
    dt_ms: float
    source_ms: float | None
    clock: str
    issue: str | None = None


@dataclass(frozen=True)
class Reference:
    """Ground truth is attached by the recorder, never passed to a detector."""

    index: int
    x: float | None
    y: float | None
    visible: bool


@dataclass(frozen=True)
class Detection:
    x: float
    y: float
    radius: float
    quality: float
    vx: float | None = None
    vy: float | None = None


@dataclass(frozen=True)
class Observation:
    stamp: Stamp
    status: Status
    detection: Detection | None
    elapsed_ms: float


@dataclass(frozen=True)
class Forecast:
    horizon_ms: int
    method: str
    x: float
    y: float


@dataclass(frozen=True)
class Estimate:
    algorithm: str
    status: Status
    x: float | None = None
    y: float | None = None
    vx: float | None = None
    vy: float | None = None
    forecasts: tuple[Forecast, ...] = ()
    elapsed_ms: float = 0.0


@dataclass
class Sample:
    observation: Observation
    estimates: dict[str, Estimate]
    reference: Reference | None = None
    events: list[dict] = field(default_factory=list)


@dataclass(frozen=True)
class Metric:
    value: float | None
    unit: str
    n: int


Scores = dict[str, dict[str, Metric]]


@dataclass
class Experiment:
    meta: dict
    samples: list[Sample]
    metrics: Scores
