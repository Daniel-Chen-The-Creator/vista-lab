"""Shared recording path for synthetic frames and local videos."""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Iterable
from dataclasses import asdict
from itertools import chain
from pathlib import Path

from .annotations import read_labels
from .calibration import Calibration
from .db import Store, encode
from .engine import Processor
from .filters import ALGORITHMS, FilterConfig
from .hand.protocol import MockHandAdapter, Reading, ZoneConfig
from .model import DetectionConfig, Image, Reference, Sample
from .scoring import score
from .sources import SourceError, capture, file_id
from .synthetic import RENDERER, Sequence, Synthetic

DEFAULT_TOLERANCE_MS = 17.0
BATCH_SIZE = 30


def record(
    store: Store,
    processor: Processor,
    frames: Iterable[tuple[Image, float]],
    metadata: dict,
    reference: Callable[[int], Reference | None] | None = None,
    preview: Callable[[Image, Sample], None] | None = None,
    last_label: int | None = None,
) -> str:
    """Save one run in short transactions, leaving a readable prefix after a failure."""
    rid = store.begin(**metadata)
    samples = []
    saved = 0
    state = None
    try:
        zone = metadata["config"].get("zone")
        adapter = MockHandAdapter(rid, ZoneConfig(**zone)) if zone else None
        for image, time_ms in frames:
            sample = processor.step(image, time_ms)
            o = sample.observation
            if adapter:
                # Simulated time is the source timeline. No wall-clock or future label enters the gate.
                measurement = Reading.from_estimate(o, sample.estimates["kalman"], adapter.zone)
                sample.events.append(adapter.process(measurement, now_ms=o.stamp.t_ms))
            if reference:
                sample.reference = reference(o.stamp.index)
            if o.status != state:
                sample.events.append({"kind": "transition", "from": state, "to": o.status})
                state = o.status
            if o.stamp.issue:
                sample.events.append({"kind": "clock", "reason": o.stamp.issue})
            samples.append(sample)
            if preview:
                preview(image, sample)
            if len(samples) - saved >= BATCH_SIZE:
                store.append(rid, samples[saved:])
                saved = len(samples)
        if not samples:
            raise SourceError("No frames to analyse. Choose another source or run Demo.")
        if last_label is not None and last_label >= len(samples):
            raise ValueError("Annotation index extends beyond the decoded video")
        store.append(rid, samples[saved:])
        saved = len(samples)
        metrics = score(samples, metadata["scene"], metadata["config"]["tolerance_ms"])
        store.finish(rid, metrics)
    except BaseException as exc:
        # Preserve valid, unflushed data on user interruption or decode failure.
        try:
            if isinstance(exc, (KeyboardInterrupt, SourceError, ValueError)):
                store.append(rid, samples[saved:])
        finally:
            store.finish(rid, {}, error=type(exc).__name__)
        raise
    return rid


def settings(
    detector: DetectionConfig,
    tolerance_ms: float = DEFAULT_TOLERANCE_MS,
    filters: FilterConfig | None = None,
) -> dict:
    detector_config = asdict(detector)
    if detector.shape == "disc":
        # Retain byte-equivalent 4.0 detector snapshots.
        del detector_config["shape"]
    return {
        "detector": detector_config,
        "algorithms": ALGORITHMS,
        "filter": asdict(filters or FilterConfig()),
        "tolerance_ms": tolerance_ms,
    }


def synthetic_run(
    store: Store,
    spec: Sequence | None = None,
    *,
    detector: DetectionConfig | None = None,
    filters: FilterConfig | None = None,
    tolerance_ms: float = DEFAULT_TOLERANCE_MS,
    group: dict | None = None,
    zone: ZoneConfig | None = None,
    default_zone: bool = True,
) -> str:
    spec = spec or Sequence()
    source = Synthetic(spec)
    detector = detector or DetectionConfig()
    config = settings(detector, tolerance_ms, filters)
    config.update(sequence=asdict(spec), renderer=RENDERER, group=group)
    if default_zone and zone is None and spec.scene == "demo":
        zone = ZoneConfig(
            x=spec.width * 380 / 640,
            y=spec.height * 170 / 480,
            w=spec.width * 130 / 640,
            h=spec.height * 160 / 480,
        )
    if zone:
        zone.check_image(spec.width, spec.height)
        config["zone"] = asdict(zone)
    identifier = hashlib.sha256((RENDERER + encode(asdict(spec))).encode()).hexdigest()
    meta = dict(
        source="synthetic",
        input_id="synthetic:" + identifier,
        scene=spec.scene,
        seed=spec.seed,
        width=spec.width,
        height=spec.height,
        fps=spec.fps,
        config=config,
    )
    return record(
        store,
        Processor("synthetic", spec.fps, detector, filters=filters),
        source.frames(),
        meta,
        source.reference,
    )


def video_run(
    store: Store,
    path: Path,
    *,
    detector: DetectionConfig | None = None,
    filters: FilterConfig | None = None,
    labels: Path | None = None,
    calibration: Calibration | None = None,
    setup_id: str | None = None,
    preview: Callable[[Image, Sample], None] | None = None,
) -> str:
    detector = detector or DetectionConfig()
    with capture(path) as cap:
        stream = cap.frames()
        first = next(stream)
        height, width = first[0].shape[:2]
        if calibration:
            calibration.check_setup(width, height, setup_id)
        refs = read_labels(labels, width, height) if labels else {}
        config = settings(detector, filters=filters)
        config.update(
            calibration=asdict(calibration) if calibration else None,
            fps_assumed=cap.assumed_fps,
            annotation_id=file_id(labels) if labels else None,
        )
        meta = dict(
            source="video",
            calibration_id=calibration.calibration_id if calibration else None,
            input_id=file_id(path),
            scene="local_video",
            width=width,
            height=height,
            fps=cap.fps,
            config=config,
        )
        return record(
            store,
            Processor("video_pts", cap.fps, detector, cap.assumed_fps, filters),
            chain((first,), stream),
            meta,
            refs.get,
            preview,
            max(refs, default=None),
        )
