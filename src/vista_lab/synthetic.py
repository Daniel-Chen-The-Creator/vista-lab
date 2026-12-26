"""Deterministic lab scenes. A random-access renderer also serves replay after a seek."""

from __future__ import annotations

import math
from dataclasses import dataclass

import cv2
import numpy as np

from .model import Image, Reference

TEST_SCENES = (
    "constant",
    "turn",
    "brightness",
    "short_occlusion",
    "long_occlusion",
    "distractor",
    "stationary",
)
SCENES = ("demo", "clean", *TEST_SCENES)
RENDERER = "bench-1.0"


@dataclass(frozen=True)
class Sequence:
    scene: str = "demo"
    seed: int = 42
    frames: int = 210
    fps: float = 30.0
    width: int = 640
    height: int = 480
    radius: int = 18

    def __post_init__(self) -> None:
        if self.scene not in SCENES:
            raise ValueError(f"Unknown scene {self.scene}")
        if any(
            type(v) is not int
            for v in (self.seed, self.frames, self.width, self.height, self.radius)
        ):
            raise ValueError("Seed, frame count, dimensions and radius must be integers")
        if not (0 <= self.seed < 2**32 and 2 <= self.frames <= 100000 and 0 < self.fps <= 240):
            raise ValueError("Invalid seed, frame count or FPS")
        if not (
            160 <= self.width <= 3840
            and 120 <= self.height <= 2160
            and 3 <= self.radius <= min(self.width, self.height) * 0.095
        ):
            raise ValueError("Invalid synthetic dimensions or radius")


def _bench(w: int, h: int) -> Image:
    """A matte optical bench with a grid, registration marks and subtle fixed texture."""
    y, x = np.mgrid[0:h, 0:w]
    illumination = np.exp(-((x / w - 0.48) ** 2 + (y / h - 0.34) ** 2) * 3.4)
    noise = np.random.default_rng(173).normal(0, 1.5, (h, w))
    base = (
        np.dstack(
            [base + illumination * gain + noise for base, gain in ((35, 34), (26, 28), (17, 23))]
        )
        .clip(0, 255)
        .astype(np.uint8)
    )
    spacing = max(16, w // 16)
    for a in range(w // 2 % spacing, w, spacing):
        cv2.line(base, (a, 0), (a, h), (64, 51, 39), 1, cv2.LINE_AA)
    for b in range(h // 2 % spacing, h, spacing):
        cv2.line(base, (0, b), (w, b), (64, 51, 39), 1, cv2.LINE_AA)
        for a in range(w // 2 % spacing, w, spacing):
            cv2.circle(base, (a, b), 1, (99, 84, 68), -1, cv2.LINE_AA)
    for x0, sx in ((17, 1), (w - 18, -1)):
        for y0, sy in ((17, 1), (h - 18, -1)):
            cv2.line(base, (x0, y0), (x0 + sx * 16, y0), (143, 129, 108), 1)
            cv2.line(base, (x0, y0), (x0, y0 + sy * 16), (143, 129, 108), 1)
    return base


def _ball(image: Image, x: int, y: int, r: int, value: float = 1.0) -> None:
    for size in range(r, 0, -1):
        k = (r - size) / r
        color = (
            int((15 + 59 * k) * value),
            int((92 + 82 * k) * value),
            int((222 + 33 * k) * value),
        )
        cv2.circle(
            image, (x - round(r * k * 0.28), y - round(r * k * 0.35)), size, color, -1, cv2.LINE_AA
        )
    cv2.circle(
        image,
        (x - r // 3, y - r // 3),
        max(1, r // 6),
        tuple(int(c * value) for c in (162, 224, 255)),
        -1,
        cv2.LINE_AA,
    )


class Synthetic:
    def __init__(self, spec: Sequence):
        self.spec = spec
        rng = np.random.default_rng(spec.seed)
        self.offset = rng.uniform(-0.045, 0.045, 2)
        self.jitter = rng.normal(0, 1.7, (spec.frames, 2))
        self.base = (
            np.zeros((spec.height, spec.width, 3), np.uint8)
            if spec.scene == "clean"
            else _bench(spec.width, spec.height)
        )

    def reference(self, index: int) -> Reference:
        s = self.spec
        if not 0 <= index < s.frames:
            raise IndexError(index)
        u = index / (s.frames - 1)
        visible = True
        x, y = 0.115 + 0.77 * u, 0.65 - 0.34 * u
        if s.scene == "stationary":
            x, y = 0.5, 0.5
        elif s.scene == "turn":
            x, y = 0.135 + 1.39 * min(u, 1 - u), 0.31 + 0.38 * u
        elif s.scene in ("short_occlusion", "long_occlusion"):
            start = round(0.38 * s.frames)
            count = round(0.20 * s.frames) if s.scene == "long_occlusion" else 6
            visible = not start <= index < start + count
        elif s.scene == "demo":
            # One reversal after a short occlusion. Motion does not depend on the detector.
            x = 0.10 + min(1.04 * u, 0.79 - 1.22 * (u - 0.76))
            y = 0.64 - 0.205 * math.sin(math.pi * (1.32 * u - 0.06)) + 0.13 * u
            start = math.ceil(0.335 * (s.frames - 1))
            visible = not start <= index < start + 7
        if s.scene != "clean":
            x += self.offset[0]
            y += self.offset[1]
        return Reference(index, float(x * s.width), float(y * s.height), visible)

    def image(self, index: int) -> Image:
        s = self.spec
        ref = self.reference(index)
        assert ref.x is not None and ref.y is not None
        image = self.base.copy()
        if s.scene == "clean":
            cv2.circle(image, (round(ref.x), round(ref.y)), s.radius, (0, 128, 255), -1)
            return image
        u = index / (s.frames - 1)
        for k in range(3):
            x0 = int(s.width * (0.19 + 0.286 * k + 0.04 * math.sin(6 * u + k)))
            y0 = int(s.height * (0.23 + 0.28 * k + 0.04 * math.cos(10 * u + k)))
            cv2.circle(image, (x0, y0), 4, (35, 124, 231), -1, cv2.LINE_AA)
        if s.scene == "distractor":
            # A similarly sized disc crosses the genuine path after initialization.
            _ball(
                image,
                int(s.width * (0.89 - 0.77 * u)),
                int(s.height * (0.29 + 0.39 * u)),
                s.radius - 1,
            )
        if not ref.visible:
            left = round((0.405 + self.offset[0]) * s.width)
            width = int(s.width * (0.19 if s.scene == "long_occlusion" else 0.115))
            cv2.rectangle(image, (left, 55), (left + width, s.height - 55), (82, 70, 53), -1)
            for a in range(65, s.height - 65, 12):
                cv2.line(image, (left + 5, a), (left + width - 5, a), (95, 81, 64), 1)
            return image
        x, y = round(ref.x + self.jitter[index, 0]), round(ref.y + self.jitter[index, 1])
        value = 0.575 + 0.39 * math.cos(u * 5 * math.pi) if s.scene == "brightness" else 1.0
        cv2.ellipse(
            image,
            (x + 4, y + s.radius // 2),
            (s.radius + 2, s.radius - 1),
            0,
            0,
            360,
            (29, 22, 16),
            -1,
            cv2.LINE_AA,
        )
        _ball(image, x, y, s.radius, value)
        return image

    def frames(self):
        for i in range(self.spec.frames):
            yield self.image(i), i * 1000 / self.spec.fps
