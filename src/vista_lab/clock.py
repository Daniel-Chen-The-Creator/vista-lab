"""Build a monotone experiment timeline without hiding source clock faults."""

import math

from .model import Stamp


class Timeline:
    def __init__(self, source: str, fps: float, assumed_fps: bool = False):
        if not math.isfinite(fps) or not 0 < fps <= 1000:
            raise ValueError("Expected FPS in (0, 1000]")
        self.source = source
        self.period = 1000.0 / fps
        self.assumed_fps = assumed_fps
        self.offset: float | None = None
        self.previous: Stamp | None = None

    def advance(self, time_ms: float | None) -> Stamp:
        prev = self.previous
        source = time_ms if time_ms is not None and math.isfinite(time_ms) else None
        issue = None
        fallback = 0.0 if prev is None else prev.t_ms + self.period
        if source is None or source < 0:
            t = fallback
            issue = "missing_timestamp" if source is None else "negative_timestamp"
        else:
            if self.offset is None:
                self.offset = source - fallback
            t = source - self.offset
            if prev and t <= prev.t_ms + 1e-7:
                t = fallback
                if prev.source_ms is not None and source < prev.source_ms:
                    issue = "backward_timestamp"
                elif prev.source_ms == source:
                    issue = "duplicate_timestamp"
                else:
                    issue = "timestamp_behind_timeline"
        if issue and self.assumed_fps:
            issue += "_assumed_30fps"
        stamp = Stamp(
            0 if prev is None else prev.index + 1,
            t,
            0.0 if prev is None else t - prev.t_ms,
            source,
            self.source if issue is None else "fps_fallback",
            issue,
        )
        self.previous = stamp
        return stamp
