"""Causal single-colour disc detector with a size and displacement gate."""

from __future__ import annotations

import math
from collections import deque
from dataclasses import replace
from statistics import median
from time import perf_counter

import cv2
import numpy as np

from .model import Detection, DetectionConfig, Image, Observation, Stamp

_KERNEL = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))


def candidates(image: Image, cfg: DetectionConfig) -> list[Detection]:
    if image is None or not image.size:
        return []
    if image.ndim != 3 or image.shape[2] != 3 or image.dtype != np.uint8:
        raise ValueError("Expected a uint8 BGR image")
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)

    def segment(lo: int, hi: int) -> Image:
        return cv2.inRange(hsv, (lo, cfg.saturation_min, cfg.value_min), (hi, 255, 255))

    if cfg.hue_low <= cfg.hue_high:
        mask = segment(cfg.hue_low, cfg.hue_high)
    else:  # A red band can straddle OpenCV's hue wrap at 179 -> 0.
        mask = cv2.bitwise_or(segment(0, cfg.hue_high), segment(cfg.hue_low, 179))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, _KERNEL)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, _KERNEL)
    if cfg.shape == "blur":
        mask = cv2.morphologyEx(
            mask, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
        )
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    found: list[Detection] = []
    for contour in contours:
        area = cv2.contourArea(contour)
        if area < cfg.min_area_px2:
            continue
        if cfg.shape == "elongated":
            (x, y), sides, _ = cv2.minAreaRect(contour)
            minor, major = sorted(sides)
            if minor < 4 or not 1.35 <= major / minor <= 14:
                continue
            occupancy = area / (major * minor)
            if occupancy < 0.35:
                continue
            found.append(Detection(x, y, math.sqrt(area / math.pi), min(1.0, occupancy)))
            continue
        if cfg.shape == "blur":
            # Directional blur distorts circles. Use the filled area for radius and
            # require a compact, mostly convex component in its own orientation.
            a, b = cv2.minAreaRect(contour)[1]
            if min(a, b) < 3 or max(a, b) > 3.25 * min(a, b):
                continue
            solidity = area / max(cv2.contourArea(cv2.convexHull(contour)), 1.0)
            occupancy = area / (a * b)
            if solidity < 0.62 or occupancy < 0.40:
                continue
            m = cv2.moments(contour)
            found.append(
                Detection(
                    m["m10"] / area,
                    m["m01"] / area,
                    math.sqrt(area / math.pi),
                    min(solidity * occupancy, 1.0),
                )
            )
            continue
        length = cv2.arcLength(contour, True)
        circularity = 4 * math.pi * area / max(length**2, 1e-9)
        if circularity < 0.50:
            continue
        moments = cv2.moments(contour)
        _, radius = cv2.minEnclosingCircle(contour)
        fill = min(1.0, area / (math.pi * radius**2))
        x, y = moments["m10"] / area, moments["m01"] / area
        if fill < 0.72 or circularity < cfg.min_circularity:
            # A tiny touching speck can enlarge the enclosing circle. Recover the
            # round core only if it explains the area and the contour after opening.
            left, top, w, h = cv2.boundingRect(contour)
            roi = np.zeros((h + 2, w + 2), np.uint8)
            cv2.drawContours(roi, [contour], 0, 255, -1, offset=(1 - left, 1 - top))
            _, radius, _, loc = cv2.minMaxLoc(cv2.distanceTransform(roi, cv2.DIST_L2, 5))
            if not 0.90 <= math.pi * radius**2 / area <= 1.16:
                continue
            x, y = loc[0] + left - 1, loc[1] + top - 1
            distances = np.linalg.norm(contour[:, 0, :] - [x, y], axis=1)
            support = float(np.mean(np.abs(distances - radius) <= max(1.5, 0.10 * radius)))
            if support < cfg.min_circularity:
                continue
            circularity = support
        found.append(Detection(x, y, radius, min(1.0, circularity * fill)))
    return found


class Detector:
    def __init__(self, config: DetectionConfig | None = None):
        self.config = config or DetectionConfig()
        self.reset()

    def reset(self) -> None:
        self.last: Detection | None = None
        self.last_ms: float | None = None
        self.missed = False
        self.history: deque[tuple[float, float, float]] = deque(maxlen=15)

    def _trend(self, now_ms: float) -> tuple[float, float] | None:
        """Robust short linear extrapolation, used only to rank competing contours.

        Median long-baseline slopes downweight noisy one-frame displacements and
        partial merges. The reported raw position always remains a measured centre.
        """
        past = [row for row in self.history if 0 < now_ms - row[0] <= 700]
        if len(past) < 5:
            return None
        slopes = [
            ((x1 - x0) / (t1 - t0), (y1 - y0) / (t1 - t0))
            for i, (t0, x0, y0) in enumerate(past)
            for t1, x1, y1 in past[i + 1 :]
            if t1 - t0 >= 90
        ]
        if not slopes:
            return None
        sx, sy = map(median, zip(*slopes, strict=True))
        return (
            median(x + sx * (now_ms - t) for t, x, _ in past),
            median(y + sy * (now_ms - t) for t, _, y in past),
        )

    def update(self, image: Image, stamp: Stamp) -> Observation:
        start = perf_counter()
        found = candidates(image, self.config)
        age_ms = stamp.t_ms - self.last_ms if self.last_ms is not None else math.inf
        age = age_ms / 1000.0
        recent = self.last is not None and 0 < age_ms <= self.config.coast_ms
        if not recent:
            self.history.clear()
        trend = (
            self._trend(stamp.t_ms)
            if self.config.association == "trend" and len(found) > 1
            else None
        )
        choices = []
        for d in found:
            if recent and self.last is not None:
                dx, dy = d.x - self.last.x, d.y - self.last.y
                gate = self.config.max_speed_px_s * age + self.config.gate_margin_px
                if math.hypot(dx, dy) > gate or not 0.64 <= d.radius / self.last.radius <= 1.55:
                    continue
                distance = math.hypot(
                    dx - (self.last.vx or 0) * age, dy - (self.last.vy or 0) * age
                )
                if trend is not None:
                    distance = math.hypot(d.x - trend[0], d.y - trend[1])
                score = d.quality * math.exp(-distance / gate)
                d = replace(d, quality=score, vx=dx / age, vy=dy / age)
            else:
                score = d.quality * d.radius
            choices.append((score, d))
        if choices:
            hit = max(choices, key=lambda z: z[0])[1]
            state = "reacquired" if self.last and (self.missed or not recent) else "observed"
            self.last, self.last_ms, self.missed = hit, stamp.t_ms, False
            self.history.append((stamp.t_ms, hit.x, hit.y))
        else:
            self.missed = True
            hit = None
            state = "missing" if recent else "lost"
        return Observation(stamp, state, hit, (perf_counter() - start) * 1000.0)
