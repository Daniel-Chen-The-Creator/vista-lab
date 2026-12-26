"""Separate, replayable video sources for development and held-out evaluation."""

from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass
from pathlib import Path

import cv2
import numpy as np

from ..annotations import read_labels
from ..clock import Timeline
from ..db import encode
from ..model import DetectionConfig
from ..sources import capture, file_id
from ..synthetic import RENDERER, Sequence, Synthetic


@dataclass(frozen=True)
class Recording:
    name: str
    spec: Sequence | None = None
    video: Path | None = None
    labels: Path | None = None

    def identity(self):
        if self.spec:
            return (
                "synthetic:"
                + hashlib.sha256((RENDERER + encode(asdict(self.spec))).encode()).hexdigest()
            )
        return file_id(self.video)

    def frames(self):
        if self.spec:
            rng = Synthetic(self.spec)
            timing = Timeline("synthetic", self.spec.fps)
            for i, (frame, t) in enumerate(rng.frames()):
                yield frame, timing.advance(t), rng.reference(i)
        else:
            with capture(self.video) as stream:
                timing = Timeline("video_pts", stream.fps, stream.assumed_fps)
                refs = {}
                for i, (frame, t) in enumerate(stream.frames()):
                    if not i:
                        refs = read_labels(self.labels, frame.shape[1], frame.shape[0])
                    yield frame, timing.advance(t), refs.get(i)
                if max(refs) > i:
                    raise ValueError("A reference index exceeds the decoded video length.")

    def describe(self):
        return dict(
            name=self.name,
            input_id=self.identity(),
            spec=asdict(self.spec) if self.spec else None,
            labels_id=file_id(self.labels) if self.labels else None,
        )


def fixtures(seed: int, *, held: bool):
    """Fixed sizes and scenarios. Disjoint independent perturbations for the two folds."""
    specs = [
        ("turn", 11),
        ("brightness", 10),
        ("distractor", 10),
        ("short_occlusion", 11),
        ("stationary", 6),
    ]
    return [
        Recording(
            scene,
            Sequence(
                scene=scene,
                seed=seed + 100 * rep + j,
                frames=75,
                fps=30,
                width=384,
                height=288,
                radius=radius,
            ),
        )
        for rep in (range(1, 4) if held else [0])
        for j, (scene, radius) in enumerate(specs)
    ]


def hue_from_centres(recordings):
    """A small colour proposal from labelled development points on a circular hue axis."""
    patches = []
    for clip in recordings:
        for im, _, r in clip.frames():
            if r is None or not r.visible:
                continue
            x, y = int(r.x), int(r.y)
            patch = im[max(0, y - 1) : y + 2, max(0, x - 1) : x + 2]
            hsv = cv2.cvtColor(patch, cv2.COLOR_BGR2HSV).reshape(-1, 3)
            valid = hsv[(hsv[:, 1] >= 35) & (hsv[:, 2] >= 20)]
            if len(valid):
                patches.extend(valid[:, 0].tolist())
    if not patches:
        return None
    mean = np.exp(1j * np.asarray(patches) * np.pi / 90).mean()
    if abs(mean) < 0.25:
        return None
    return round(float(np.angle(mean) * 90 / np.pi)) % 180


def detector_grid(hue, base: DetectionConfig):
    """Two fixed controls, then proposals centred only on development labels."""
    from dataclasses import replace

    values = {
        "Default": base,
        "Small": replace(base, min_area_px2=75, value_min=35, saturation_min=95),
    }
    if hue is not None:
        for label, margin, sat, val, area, shape in [
            ("Narrow", 6, 110, 55, 85, "disc"),
            ("Dim", 11, 65, 30, 75, "disc"),
            ("Large", 16, 75, 50, 165, "disc"),
            ("Blur", 11, 65, 35, 100, "blur"),
        ]:
            values[label] = replace(
                base,
                hue_low=(hue - margin) % 180,
                hue_high=(hue + margin) % 180,
                saturation_min=sat,
                value_min=val,
                min_area_px2=area,
                shape=shape,
            )
    return values
