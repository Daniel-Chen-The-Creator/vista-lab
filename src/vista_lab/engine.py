"""One initiated stream owns one timeline, one detector and three causal estimators."""

from __future__ import annotations

from .clock import Timeline
from .detect import Detector
from .filters import Estimators, FilterConfig
from .model import DetectionConfig, Image, Sample


class Processor:
    def __init__(
        self,
        clock: str,
        fps: float,
        config: DetectionConfig | None = None,
        assumed_fps: bool = False,
        filters: FilterConfig | None = None,
    ):
        self.clock = Timeline(clock, fps, assumed_fps)
        self.detector = Detector(config)
        self.estimators = Estimators(self.detector.config.coast_ms, filters or FilterConfig())

    def step(self, image: Image, source_ms: float | None) -> Sample:
        obs = self.detector.update(image, self.clock.advance(source_ms))
        return Sample(obs, self.estimators.update(obs))

    def reset(self) -> None:
        """Forget object state while preserving the source's independent time axis."""
        self.detector.reset()
        self.estimators.reset()
