"""An initiated stream owns exactly one timeline and one detector."""

from __future__ import annotations

from .clock import Timeline
from .detect import Detector
from .model import DetectionConfig, Estimate, Image, Sample


class Processor:
    def __init__(
        self,
        clock: str,
        fps: float,
        config: DetectionConfig | None = None,
        assumed_fps: bool = False,
    ):
        self.clock = Timeline(clock, fps, assumed_fps)
        self.detector = Detector(config)

    def step(self, image: Image, source_ms: float | None) -> Sample:
        obs = self.detector.update(image, self.clock.advance(source_ms))
        d = obs.detection
        estimate = (
            Estimate("raw", obs.status, d.x, d.y, d.vx, d.vy) if d else Estimate("raw", obs.status)
        )
        # A short gap can have a held position. It remains separate from measurement.
        last = self.detector.last
        held = Estimate("hold", obs.status)
        if last and obs.status != "lost":
            held = Estimate("hold", obs.status if d else "predicted", last.x, last.y, 0.0, 0.0)
        return Sample(obs, {"raw": estimate, "hold": held})

    def reset(self) -> None:
        self.detector.reset()
