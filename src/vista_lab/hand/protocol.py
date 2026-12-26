"""Version 1 of the offline observation-to-intent contract. No device IO."""

from __future__ import annotations

import math
import re
from dataclasses import asdict, dataclass

from ..calibration import Calibration
from ..model import HORIZONS, VALID, Estimate, Observation, Point

VERSION = "vista.hand/1.0"
TARGET_ID = "target-01"
CLOCKS = ("synthetic", "video_pts", "monotonic")
STATES = (*VALID, "lost", "predicted", "missing")


def finite(v):
    return type(v) in (float, int) and math.isfinite(v)


def check_id(value):
    if not isinstance(value, str) or not re.fullmatch("[A-Za-z0-9][A-Za-z0-9._-]{0,79}", value):
        raise ValueError("Expected a short identifier")


@dataclass(frozen=True)
class ZoneConfig:
    """Simulation parameters only. Position units are px or mm, speed is per second."""

    x: float = 380
    y: float = 170
    w: float = 130
    h: float = 160
    units: str = "px"
    stable_frames: int = 5
    max_speed: float = 180
    ttl_ms: float = 80
    max_gap_ms: float = 100
    cooldown_ms: float = 800
    horizon_ms: int = 250

    def __post_init__(self):
        if self.units not in ("px", "mm"):
            raise ValueError("Zone units must be px or mm")
        if type(self.stable_frames) is not int or self.stable_frames < 1:
            raise ValueError("Set a positive integer stability window")
        if type(self.horizon_ms) is not int or self.horizon_ms not in HORIZONS:
            raise ValueError("Choose a supported forecast horizon")
        if not finite(self.x) or not finite(self.y):
            raise ValueError("Zone coordinates must be finite")
        for v in (self.w, self.h, self.max_speed, self.ttl_ms, self.max_gap_ms, self.cooldown_ms):
            if not finite(v) or v <= 0:
                raise ValueError("Zone size, speed and time intervals must be positive")
        if not finite(self.x + self.w) or not finite(self.y + self.h):
            raise ValueError("Zone exceeds coordinate limits")

    def contains(self, p: Point) -> bool:
        return self.x <= p[0] <= self.x + self.w and self.y <= p[1] <= self.y + self.h

    def check_image(self, width: int, height: int):
        if self.units == "px" and (
            self.x < 0 or self.y < 0 or self.x + self.w > width or self.y + self.h > height
        ):
            raise ValueError("Keep the virtual zone inside the image")


@dataclass(frozen=True)
class Reading:
    """The only inputs the adapter can see. Reference labels have no representation."""

    frame_index: int
    timestamp_ms: float
    clock_source: str
    clock_issue: str | None
    coordinate_frame: str
    units: str
    target_id: str
    observation_status: str
    estimate_status: str
    raw_position: Point | None
    position: Point | None
    velocity: Point | None
    forecast_horizon_ms: int
    forecast: Point | None
    calibration_id: str | None = None

    def check(self):
        if type(self.frame_index) is not int or self.frame_index < 0:
            raise ValueError("Invalid frame index")
        if not finite(self.timestamp_ms) or self.timestamp_ms < 0:
            raise ValueError("Invalid source time")
        for v in (self.coordinate_frame, self.units, self.target_id, self.clock_source):
            check_id(v)
        for v in (self.clock_issue, self.calibration_id):
            if v is not None:
                check_id(v)
        if self.observation_status not in STATES or self.estimate_status not in STATES:
            raise ValueError("Invalid observation or estimate status")
        if self.units not in ("px", "mm"):
            raise ValueError("Unsupported coordinate units")
        if type(self.forecast_horizon_ms) is not int or self.forecast_horizon_ms not in HORIZONS:
            raise ValueError("Invalid forecast horizon")
        for p in (self.raw_position, self.position, self.velocity, self.forecast):
            if p is not None and (
                not isinstance(p, (list, tuple)) or len(p) != 2 or not all(map(finite, p))
            ):
                raise ValueError("Expected a finite pair or null")

    @classmethod
    def from_estimate(
        cls,
        obs: Observation,
        estimate: Estimate,
        zone: ZoneConfig,
        calibration: Calibration | None = None,
    ) -> Reading:
        t, d = obs.stamp, obs.detection
        x, y, vx, vy = estimate.x, estimate.y, estimate.vx, estimate.vy
        rx, ry = (d.x, d.y) if d else (None, None)
        fx, fy = next(
            (
                (f.x, f.y)
                for f in estimate.forecasts
                if f.method == "cv" and f.horizon_ms == zone.horizon_ms
            ),
            (None, None),
        )
        mapped = calibration is not None and zone.units == "mm"
        if mapped:
            x, y, vx, vy = calibration.position_velocity(x, y, vx, vy)
            rx, ry, _, _ = calibration.position_velocity(rx, ry)
            fx, fy, _, _ = calibration.position_velocity(fx, fy)

        def point(a, b):
            return (a, b) if a is not None and b is not None else None

        return cls(
            t.index,
            t.t_ms,
            t.clock,
            t.issue,
            "plane" if mapped else "image",
            "mm" if mapped else "px",
            TARGET_ID,
            obs.status,
            estimate.status,
            point(rx, ry),
            point(x, y),
            point(vx, vy),
            zone.horizon_ms,
            point(fx, fy),
            calibration.calibration_id if mapped else None,
        )


class MockHandAdapter:
    """One instance per run, one visual target. All outputs are JSON records only."""

    def __init__(
        self,
        run_id: str,
        zone: ZoneConfig | None = None,
        *,
        clock: str = "synthetic",
        calibration: Calibration | None = None,
    ):
        check_id(run_id)
        if clock not in CLOCKS:
            raise ValueError("Unknown source clock")
        self.run_id = run_id
        self.zone = zone or ZoneConfig()
        self.clock = clock
        self.calibration = calibration
        self.streak = 0
        self.last_time = None
        self.last_frame = None
        self.last_received = None
        self.previous_position = None
        self.locked_until = None

    def _validity(self, r: Reading, now_ms: float) -> str | None:
        z = self.zone
        if r.clock_issue is not None or r.clock_source != self.clock:
            return "clock_anomaly"
        if now_ms < r.timestamp_ms or (
            self.last_received is not None and now_ms < self.last_received
        ):
            return "clock_anomaly"
        if self.last_time is not None and (
            r.timestamp_ms <= self.last_time or r.frame_index <= self.last_frame
        ):
            return "out_of_order"
        if now_ms - r.timestamp_ms > z.ttl_ms:
            return "stale"
        if r.target_id != TARGET_ID:
            return "target_mismatch"
        if z.units == "mm" and (
            self.calibration is None or self.calibration.calibration_id != r.calibration_id
        ):
            return "missing_calibration"
        if r.units != z.units or r.coordinate_frame != ("image" if z.units == "px" else "plane"):
            return "coordinate_mismatch"
        if r.forecast_horizon_ms != z.horizon_ms:
            return "horizon_mismatch"
        if r.estimate_status == "predicted" or r.observation_status == "predicted":
            return "prediction_only"
        if r.observation_status not in VALID or r.estimate_status not in VALID:
            return "no_detection"
        if r.raw_position is None or r.position is None or r.velocity is None:
            return "incomplete_measurement"
        return None

    def process(self, r: Reading, *, now_ms: float) -> dict:
        """Process once at the supplied time in the same clock domain as the reading."""
        try:
            r.check()
            if not finite(now_ms) or now_ms < 0:
                raise ValueError("Invalid arrival time")
        except (ValueError, TypeError, OverflowError):
            self.streak = 0
            self.previous_position = None
            raise
        z = self.zone
        invalid = self._validity(r, now_ms)
        t = r.timestamp_ms
        gap = t - self.last_time if self.last_time is not None else None
        skipped = gap is not None and (gap > z.max_gap_ms or r.frame_index != self.last_frame + 1)
        # Do not move the high-water marks backwards on out-of-order deliveries.
        if (
            r.clock_source == self.clock
            and r.clock_issue is None
            and invalid not in ("clock_anomaly", "out_of_order")
        ):
            self.last_time = t
            self.last_frame = r.frame_index
            self.last_received = now_ms
        state, reason = "blocked", invalid
        streak = 0
        if not invalid:
            inside = z.contains(r.position)
            raw_inside = z.contains(r.raw_position)
            if self.locked_until is not None and t < self.locked_until:
                state, reason = "cooldown", "cooldown_active"
            elif not inside and not raw_inside:
                state = "outside"
                reason = "observed_exit" if self.locked_until is not None else "outside_zone"
                self.locked_until = None
            elif self.locked_until is not None:
                state, reason = "latched", "awaiting_exit"
            elif not (inside and raw_inside):
                state, reason = "boundary", "centres_disagree"
            elif skipped:
                reason = "interrupted_sequence"
            elif math.hypot(*r.velocity) > z.max_speed or (
                self.previous_position is not None
                and math.dist(r.position, self.previous_position) * 1000 > z.max_speed * gap
            ):
                reason = "excess_motion"
            else:
                streak = self.streak + 1
                if streak >= z.stable_frames:
                    state, reason = "intent", "stable_entry"
                    self.locked_until = t + z.cooldown_ms
                else:
                    state, reason = "entering", "collecting_observations"
        self.streak = streak if state == "entering" else 0
        self.previous_position = r.position if self.streak else None
        return {
            "schema_version": VERSION,
            "run_id": self.run_id,
            "kind": "mock_intent" if state == "intent" else "zone_state",
            **asdict(r),
            "received_ms": now_ms,
            "zone": asdict(z),
            "zone_state": state,
            "stable_count": streak,
            "reason": reason,
        }
