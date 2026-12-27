"""User-seeded local appearance baseline. Only the first image and box initiate a run."""

from __future__ import annotations

import math

import cv2
import numpy as np

from ..sources import capture, file_id
from .core import Study, number
from .paper import ResearchPaper, fmt, percent
from .review import as_rows, read_rows


class Template:
    """Correlate a fixed and a slowly updated colour template in a local search window."""

    def __init__(self, frame, box):
        self.height, self.width = frame.shape[:2]
        if len(box) != 4:
            raise ValueError("Provide left, top, width and height in pixels.")
        x, y, w, h = box
        for v, limit in ((x, self.width), (y, self.height), (w, self.width), (h, self.height)):
            number(v, 0, limit, "Box coordinate")
        if min(w, h) < 8 or x + w > self.width or y + h > self.height:
            raise ValueError("Use an initial box inside the image with sides of at least 8 pixels.")
        self.x, self.y = x + w / 2, y + h / 2
        self.vx, self.vy = 0.0, 0.0
        self.factor = min(1.0, 48 / max(w, h))
        self.w, self.h = round(w * self.factor), round(h * self.factor)
        if min(self.w, self.h) < 5:
            raise ValueError("Choose a less elongated target.")
        self.radius = max(30, round(max(w, h) * 1.65))
        self.misses = 0
        self.base = self._patch(frame)
        if np.max(self.base.std(axis=(0, 1))) < 2:
            raise ValueError("The selected region lacks texture. Include the target boundary.")
        self.recent = self.base.copy()

    def _patch(self, frame):
        w = round(self.w / self.factor)
        h = round(self.h / self.factor)
        patch = cv2.getRectSubPix(frame, (w, h), (self.x - 0.5, self.y - 0.5))
        return self._features(patch, self.w, self.h)

    @staticmethod
    def _features(image, w, h):
        small = cv2.resize(image, (w, h), interpolation=cv2.INTER_AREA)
        lab = cv2.cvtColor(small, cv2.COLOR_BGR2LAB).astype(np.float32)
        lab[:, :, 1:] *= 2.5
        return cv2.GaussianBlur(lab, (3, 3), 0.7)

    def step(self, frame):
        if frame.shape[:2] != (self.height, self.width):
            raise ValueError("Frame dimensions changed.")
        gap = min(self.misses + 1, 3)
        px, py = self.x + self.vx * gap, self.y + self.vy * gap
        reach = round(self.radius * (1 + 0.25 * min(self.misses, 3)))
        x0, y0 = max(0, round(px) - reach), max(0, round(py) - reach)
        x1, y1 = min(self.width, round(px) + reach), min(self.height, round(py) + reach)
        w, h = round((x1 - x0) * self.factor), round((y1 - y0) * self.factor)
        if w < self.w or h < self.h:
            self.misses += 1
            self.vx = self.vy = 0.0
            return None, None, None
        sx, sy = (x1 - x0) / w, (y1 - y0) / h
        scene = self._features(frame[y0:y1, x0:x1], w, h)
        fixed = cv2.matchTemplate(scene, self.base, cv2.TM_CCOEFF_NORMED)
        recent = cv2.matchTemplate(scene, self.recent, cv2.TM_CCOEFF_NORMED)
        response = 0.4 * fixed + 0.6 * recent
        yy, xx = np.ogrid[: response.shape[0], : response.shape[1]]
        dist = np.hypot(x0 + (xx + self.w / 2) * sx - px, y0 + (yy + self.h / 2) * sy - py)
        row, col = np.unravel_index(np.argmax(response - 0.14 * dist / reach), response.shape)
        score = float(response[row, col])
        if score < 0.31:
            self.misses += 1
            return None, None, score
        x = float(x0 + (col + self.w / 2) * sx)
        y = float(y0 + (row + self.h / 2) * sy)
        self.vx = 0.35 * self.vx + 0.65 * (x - self.x) / (1 + self.misses)
        self.vy = 0.35 * self.vy + 0.65 * (y - self.y) / (1 + self.misses)
        self.x, self.y = x, y
        self.misses = 0
        if score >= 0.56:
            self.recent = 0.85 * self.recent + 0.15 * scene[row : row + self.h, col : col + self.w]
        return x, y, score


def follow(frames, box):
    iterator = iter(frames)
    first = next(iterator, None)
    if first is None:
        raise ValueError("An initial image is required.")
    tracker = Template(first, box)
    for i, frame in enumerate(iterator, 1):
        x, y, score = tracker.step(frame)
        yield dict(frame_index=i, x_px=x, y_px=y, correlation=score)


def score_template(rows, refs, threshold):
    number(threshold, 0.01, 1e5, "Tolerance")
    errors = []
    scored = []
    hidden = extras = visible = 0
    for row in rows:
        ref = refs.get(row["frame_index"])
        d = None
        if ref and ref.visible:
            visible += 1
            if row["x_px"] is not None:
                d = math.hypot(row["x_px"] - ref.x, row["y_px"] - ref.y)
                errors.append(d)
        elif ref:
            hidden += 1
            extras += int(row["x_px"] is not None)
        scored.append({**row, "error_px": d})
    if not visible:
        raise ValueError("Mark a visible position after frame zero.")
    hits = sum(d <= threshold for d in errors)
    return dict(
        visible=visible,
        compared=len(errors),
        hits=hits,
        hidden=hidden,
        hidden_detections=extras,
        coverage=len(errors) / visible,
        hit_rate=hits / visible,
        rmse_px=math.sqrt(sum(d * d for d in errors) / len(errors)) if errors else None,
    ), scored


def template_study(path, box, labels, threshold):
    from ..annotations import read_labels

    with capture(path) as stream:
        rows = list(follow((im for im, _ in stream.frames()), box))
        width = int(stream.device.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(stream.device.get(cv2.CAP_PROP_FRAME_HEIGHT))
    config = dict(
        input_id=file_id(path),
        width=width,
        height=height,
        frame_count=len(rows) + 1,
        box=list(box),
        threshold_px=threshold,
        method="local-template-v1",
    )
    refs = read_rows(as_rows(read_labels(labels, width, height)), config)
    summary, rows = score_template(rows, refs, threshold)
    return Study("review", config, summary, dict(template=rows, labels=as_rows(refs)), template_pdf)


def template_pdf(study, path):
    m, c = study.summary, study.configuration
    p = ResearchPaper(path, "Initialised appearance tracking")
    p.page(
        "01   Appearance baseline",
        "Tracking from one box",
        "A human supplies the first target box. Every subsequent position uses only the current image and earlier observations. Frame zero is excluded from evaluation.",
    )
    p.measures(
        [
            ("Labelled visible", str(m["visible"])),
            ("Coverage", percent(m["coverage"])),
            ("Hit rate", percent(m["hit_rate"])),
        ]
    )
    p.plot(
        329,
        "Centre error on visible frames (px)",
        "Frame index",
        [("Template", [(r["frame_index"], r["error_px"]) for r in study.tables["template"]])],
        height=145,
    )
    p.notes(
        [
            (
                "Accuracy",
                f"The tracker returned {m['compared']} positions on visible frames. Of these, {m['hits']} were within {c['threshold_px']:g} px. The root mean square error over available positions was {fmt(m['rmse_px'])} px.",
            ),
            (
                "Missing estimates",
                f"A visible frame without a position fails the hit test. Of {m['hidden']} labelled hidden frames, {m['hidden_detections']} produced an estimate. The graph omits unavailable comparisons.",
            ),
        ],
        top=552,
        step=90,
        size=11,
    )
    p.page(
        "02   Protocol",
        "What the initial box supplies",
        "Compare this tracker with other initialised methods under the same annotation budget. Starting with an object location changes the task.",
    )
    p.notes(
        [
            (
                "Initialisation",
                "Left, top, width and height in image pixels are "
                + ", ".join(f"{x:g}" for x in c["box"])
                + ". The reference labels are loaded after the trajectory has been calculated.",
            ),
            (
                "Matching",
                "A velocity prediction centres a local search. Normalised cross-correlation in Lab colour space scores both the initial appearance and a slowly updated template. A distance penalty discourages abrupt jumps.",
            ),
            (
                "Update",
                "An appearance score below 0.31 results in a missing position. At 0.56 or higher the latest patch contributes 15% to the adaptive template. The initial template stays unchanged.",
            ),
            (
                "Failure modes",
                "Scale change, sustained occlusion, similar colours and camera motion can cause drift. Correlation measures image similarity and cannot establish the identity of a target.",
            ),
            (
                "Reproduction",
                "The export contains the input digest, box, estimated positions, scores and labels. Repeat the review command with the same video, box, CSV and tolerance.",
            ),
        ],
        step=107,
    )
    p.finish()
