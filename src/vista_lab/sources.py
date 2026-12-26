"""Explicit OpenCV file/device sources. The library never requests a camera on import."""

from __future__ import annotations

import hashlib
import math
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

import cv2

from .model import Image


class SourceError(ValueError):
    """A recoverable error with a route back to the synthetic bench."""


def file_id(path: Path) -> str:
    with path.open("rb") as stream:
        return "sha256:" + hashlib.file_digest(stream, "sha256").hexdigest()


@dataclass
class Capture:
    device: cv2.VideoCapture
    camera: bool
    fps: float
    assumed_fps: bool
    expected_frames: int | None

    def frames(self, limit: int | None = None) -> Iterator[tuple[Image, float]]:
        i = 0
        shape = None
        while limit is None or i < limit:
            ok, image = self.device.read()
            now = time.monotonic_ns() / 1e6
            if not ok or image is None or not image.size:
                if self.camera:
                    raise SourceError("Camera stopped returning frames. Check access or run Demo.")
                if i == 0 or (self.expected_frames and i < self.expected_frames):
                    raise SourceError(
                        f"Video decoding stopped at frame {i}. Check the file or run Demo."
                    )
                break
            if shape is None:
                shape = image.shape
            if shape != image.shape:
                raise SourceError("Frame size changed. Split the video and recalibrate.")
            timestamp = now if self.camera else self.device.get(cv2.CAP_PROP_POS_MSEC)
            yield image, timestamp
            i += 1


@contextmanager
def capture(source: Path | int) -> Iterator[Capture]:
    """The caller must explicitly pass an integer for a camera, or a local file path."""
    camera = type(source) is int
    if camera:
        if source < 0:
            raise SourceError("Choose a nonnegative camera index.")
    elif not isinstance(source, Path) or not source.is_file():
        raise SourceError("Choose a readable local video or run Demo.")
    device = cv2.VideoCapture(source if camera else str(source.resolve()))
    try:
        if not device.isOpened():
            if camera:
                raise SourceError("Camera unavailable. Check Camera privacy settings or run Demo.")
            raise SourceError("Cannot open video. Try a supported MP4/MOV/AVI file or run Demo.")
        fps = device.get(cv2.CAP_PROP_FPS)
        assumed = not (math.isfinite(fps) and 0 < fps <= 1000)
        count = device.get(cv2.CAP_PROP_FRAME_COUNT) if not camera else 0.0
        yield Capture(
            device,
            camera,
            30.0 if assumed else fps,
            assumed,
            round(count) if math.isfinite(count) and count > 0 else None,
        )
    finally:
        device.release()
