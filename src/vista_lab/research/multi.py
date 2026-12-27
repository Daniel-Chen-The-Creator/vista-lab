"""Multi-target tracking by globally assigned motion and size, with separate scoring."""

from __future__ import annotations

import math
from collections import defaultdict, deque
from dataclasses import asdict, dataclass, field
from pathlib import Path

import cv2
import numpy as np

from ..clock import Timeline
from ..detect import candidates
from ..model import Detection, DetectionConfig
from ..sources import capture, file_id
from .assignment import match
from .core import Rows, Study, number
from .media import Preview
from .mot_scores import evaluate_tracks, interruptions, read_targets
from .paper import ResearchPaper, fmt, percent


@dataclass(frozen=True)
class TrackConfig:
    coast_ms: float = 400.0
    max_tracks: int = 12
    score_radius_px: float = 10.0

    def __post_init__(self):
        number(self.coast_ms, 0, 5000, "Maximum gap")
        number(self.max_tracks, 1, 32, "Active tracks", integer=True)
        number(self.score_radius_px, 0.1, 10000, "Matching radius")


@dataclass
class Track:
    label: int
    history: deque = field(default_factory=lambda: deque(maxlen=8))
    missed: int = 0
    index: int = -1

    @property
    def last(self):
        return self.history[-1]

    def velocity(self, limit):
        """Least-squares velocity over the last eight observations, using the source clock."""
        if len(self.history) < 2:
            return 0.0, 0.0
        mid = sum(t for t, _ in self.history) / len(self.history)
        ss = sum((t - mid) ** 2 for t, _ in self.history)
        if ss < 1e-9:
            return 0.0, 0.0
        vx, vy = (
            1000 * sum((t - mid) * getattr(d, axis) for t, d in self.history) / ss
            for axis in ("x", "y")
        )
        s = limit / max(math.hypot(vx, vy), limit)
        return vx * s, vy * s

    def predict(self, ms, cfg, motion):
        t, d = self.last
        vx, vy = self.velocity(cfg.max_speed_px_s) if motion else (0.0, 0.0)
        return d.x + vx * (ms - t) / 1000, d.y + vy * (ms - t) / 1000


class Tracker:
    def __init__(self, config: TrackConfig, detector: DetectionConfig, *, motion=True, fps=30.0):
        self.maximum_step_ms = 1.5 * 1000 / fps
        self.config = config
        self.detector = detector
        self.motion = motion
        self.active: list[Track] = []
        self.next_id = 1
        self.previous = None
        self.rejected = 0
        self.ambiguous = 0

    def update(self, i: int, ms: float, detections: list[Detection]) -> Rows:
        if self.previous is not None and ms <= self.previous:
            raise ValueError("Use increasing timestamps")
        self.previous = ms
        # A zero gap still permits consecutive observations. A prolonged timestamp
        # discontinuity must not silently link two different objects.
        self.active = [
            t
            for t in self.active
            if ms - t.last[0] <= self.config.coast_ms + 1e-8
            or (
                not t.missed
                and i == t.index + 1
                and ms - t.last[0] <= max(self.maximum_step_ms, self.config.coast_ms)
            )
        ]
        cfg = self.detector
        centres = [t.predict(ms, cfg, self.motion) for t in self.active]
        ds = sorted(detections, key=lambda d: (-d.quality, -d.radius, d.x, d.y))
        self.rejected += max(0, len(ds) - 2 * self.config.max_tracks)
        ds = ds[: 2 * self.config.max_tracks]
        costs = []
        for t, (x, y) in zip(self.active, centres, strict=True):
            then, last = t.last
            dt = (ms - then) / 1000
            gate = cfg.gate_margin_px + cfg.max_speed_px_s * dt
            costs.append([])
            for d in ds:
                ratio = d.radius / last.radius
                dist = math.hypot(d.x - x, d.y - y)
                jump = math.hypot(d.x - last.x, d.y - last.y)
                valid = 0.57 <= ratio <= 1.72 and dist <= gate and jump <= gate
                cost = dist / gate + 0.32 * abs(math.log(ratio)) + 0.04 * (1 - d.quality)
                costs[-1].append(cost if valid else None)
        # Withhold a single unresolved blob shared by two approaching targets.
        ambiguous = set()
        for j, d in enumerate(ds):
            close = [
                k
                for k, (x, y) in enumerate(centres)
                if costs[k][j] is not None
                and math.hypot(x - d.x, y - d.y) <= self.active[k].last[1].radius + d.radius * 0.8
            ]
            if len(close) > 1 and all(sum(v is not None for v in costs[k]) == 1 for k in close):
                ambiguous.add(j)
                for row in costs:
                    row[j] = None
        self.ambiguous += len(ambiguous)
        choices = match(costs, miss=1.08)
        occupied = ambiguous.union(choices.values())
        rows = []

        def emit(t, state, x, y):
            vx, vy = t.velocity(cfg.max_speed_px_s)
            rows.append(
                dict(
                    frame_index=i,
                    time_ms=ms,
                    track_id=t.label,
                    state=state,
                    x_px=x,
                    y_px=y,
                    radius_px=t.last[1].radius,
                    vx_px_s=vx,
                    vy_px_s=vy,
                    elapsed_ms=ms - t.last[0],
                )
            )

        keep = []
        for k, t in enumerate(self.active):
            if k in choices:
                d = ds[choices[k]]
                state = "recovered" if t.missed else "measured"
                t.history.append((ms, d))
                t.index = i
                t.missed = 0
                emit(t, state, d.x, d.y)
            else:
                t.missed += 1
                if ms - t.last[0] > self.config.coast_ms + 1e-8:
                    continue
                emit(t, "coast", *centres[k])
            keep.append(t)
        self.active = keep
        for j, d in enumerate(ds):
            if j in occupied:
                continue
            if len(self.active) >= self.config.max_tracks:
                self.rejected += 1
                continue
            t = Track(self.next_id)
            self.next_id += 1
            t.index = i
            t.history.append((ms, d))
            self.active.append(t)
            emit(t, "new", d.x, d.y)
        return rows


def crossing():
    """Three equal-colour markers. Targets 1 and 2 have identical appearances."""
    for i in range(129):
        frame = np.full((360, 640, 3), (34, 25, 16), np.uint8)
        for x in range(20, 640, 40):
            for y in range(20, 360, 40):
                cv2.circle(frame, (x, y), 1, (77, 63, 48), -1)
        cv2.rectangle(frame, (148, 218), (219, 314), (79, 63, 49), -1)
        points = [
            (64 + 4 * i, 120 + round((i - 64) * 0.45)),
            (576 - 4 * i, 120 - round((i - 64) * 0.45)),
            (74 + round(3.65 * i), 265 + round(18 * math.sin(i / 14))),
        ]
        refs = []
        for label, (x, y) in enumerate(points, 1):
            seen = not (label == 3 and 26 <= i <= 33 or label == 1 and i == 64)
            if seen:
                cv2.circle(frame, (x, y), 14, (17, 126, 248), -1, cv2.LINE_AA)
                cv2.circle(frame, (x - 4, y - 5), 3, (80, 182, 255), -1, cv2.LINE_AA)
            refs.append(
                dict(
                    frame_index=i,
                    target_id=label,
                    x_px=x if seen else None,
                    y_px=y if seen else None,
                    visible=int(seen),
                )
            )
        yield frame, i * 1000 / 30, refs


def run_multi(
    path: Path | None = None,
    *,
    detector: DetectionConfig | None = None,
    options: TrackConfig | None = None,
    labels: str | None = None,
    preview: Preview | None = None,
) -> Study:
    cfg = detector or DetectionConfig()
    options = options or TrackConfig()
    tracks, previous, frames, truth = [], [], [], []
    width = height = 0

    def collect(stream, clock):
        nonlocal width, height
        tracker = Tracker(options, cfg, fps=fps)
        baseline = Tracker(options, cfg, motion=False, fps=fps)
        for im, time, refs in stream:
            stamp = clock.advance(time)
            height, width = im.shape[:2]
            detections = candidates(im, cfg)
            now = tracker.update(stamp.index, stamp.t_ms, detections)
            prev = baseline.update(stamp.index, stamp.t_ms, detections)
            tracks.extend(now)
            previous.extend(prev)
            frames.append(
                dict(
                    frame_index=stamp.index,
                    time_ms=stamp.t_ms,
                    clock_issue=stamp.issue,
                    candidates=len(detections),
                    active=len(now),
                    measured=sum(r["state"] != "coast" for r in now),
                )
            )
            if preview is not None:
                preview.append(im)
            truth.extend(refs)
        return tracker

    if path:
        uid = file_id(path)
        with capture(path) as source:
            fps = source.fps
            assumed = source.assumed_fps
            tracker = collect(
                ((im, t, []) for im, t in source.frames()), Timeline("video_pts", fps, assumed)
            )
    else:
        uid = "crossing-v1"
        fps = 30
        assumed = False
        tracker = collect(crossing(), Timeline("synthetic", fps))
    if not tracks:
        raise ValueError("No targets found. Check the colour, shape and minimum area.")
    if labels is not None:
        truth = read_targets(labels, width, height, len(frames))
    tables = {"frames": frames, "tracks": tracks}
    scores = []
    if truth:
        tables["labels"] = truth
        for method, rows in (("Motion", tracks), ("Last centre", previous)):
            summary, events = evaluate_tracks(rows, truth, options.score_radius_px)
            if labels is not None:
                gap_summary, gaps = interruptions(truth, events)
                summary.update(gap_summary)
                if gaps:
                    tables.setdefault("interruptions", []).extend(
                        dict(method=method, **row) for row in gaps
                    )
            scores.append({"method": method, **summary})
            if method == "Motion" and events:
                tables["matches"] = events
        if path is None and labels is None:
            # Alternate identity histories give the same pixels after an exact collision.
            reversed_ids = [
                dict(r, target_id=3 - r["target_id"])
                if r["frame_index"] > 64 and r["target_id"] < 3
                else r
                for r in truth
            ]
            counter, _ = evaluate_tracks(tracks, reversed_ids, options.score_radius_px)
            scores.append({"method": "Reversal", **counter})
        tables["scores"] = scores
        tables["baseline"] = previous
    per_id = defaultdict(list)
    for r in tracks:
        per_id[r["track_id"]].append(r)
    table = []
    for label, rows in per_id.items():
        table.append(
            dict(
                track_id=label,
                first=rows[0]["frame_index"],
                last=rows[-1]["frame_index"],
                measured=sum(r["state"] != "coast" for r in rows),
                coast=sum(r["state"] == "coast" for r in rows),
                recoveries=sum(r["state"] == "recovered" for r in rows),
            )
        )
    tables["identities"] = table
    config = dict(
        source="Local video" if path else "Synthetic crossing",
        input_id=uid,
        width=width,
        height=height,
        fps=fps,
        assumed_fps=assumed,
        detector=asdict(cfg),
        **asdict(options),
    )
    summary = dict(
        frames=len(frames),
        track_count=len(table),
        peak=max(r["active"] for r in frames),
        measured=sum(r["measured"] for r in table),
        coasts=sum(r["coast"] for r in table),
        recoveries=sum(r["recoveries"] for r in table),
        rejected=tracker.rejected,
        ambiguous=tracker.ambiguous,
        clock_issues=sum(bool(r["clock_issue"]) for r in frames),
        scores=scores,
    )
    return Study(
        "multi",
        config,
        summary,
        tables,
        multi_pdf,
        dict(tracks=tracks, frames=frames, identities=table),
    )


def multi_pdf(study, path):
    m, c = study.summary, study.configuration
    p = ResearchPaper(path, "Multi-target tracking")
    p.page(
        "01   Trajectory analysis",
        "Following multiple targets",
        f"{c['source']}. Each visible component can update at most one identity. A track can continue without a measurement for up to {c['coast_ms']:g} ms.",
    )
    p.measures(
        [
            ("Frames", f"{m['frames']:,}"),
            ("Distinct identities", f"{m['track_count']:,}"),
            ("Recoveries", f"{m['recoveries']:,}"),
        ]
    )
    top = sorted(study.tables["identities"], key=lambda r: -r["measured"])[:3]
    by_id = defaultdict(dict)
    for r in study.tables["tracks"]:
        if r["state"] != "coast":
            by_id[r["track_id"]][r["frame_index"]] = r["x_px"]
    p.plot(
        305,
        "Horizontal centre of the most observed tracks (px)",
        "Frame index",
        [
            (f"Track {k}", [(i, by_id[k].get(i)) for i in range(m["frames"])])
            for k in [v["track_id"] for v in top]
        ],
        height=121,
    )
    if m["scores"]:
        p.table(
            517,
            ["Condition", "Matches", "Misses", "Extra", "Switches", "IDF1", "RMSE (px)"],
            [
                (
                    s["method"],
                    s["matches"],
                    s["misses"],
                    s["false_positives"],
                    s["switches"],
                    percent(s["idf1"]),
                    fmt(s["rmse_px"]),
                )
                for s in m["scores"]
            ],
            [97, 68, 63, 52, 72, 73, 95],
        )
        note = (
            "Reversal changes the reference identities after the collision while preserving every pixel. The same estimated paths then incur identity changes. Appearance and position alone cannot resolve this ambiguity."
            if len(m["scores"]) == 3
            else "Motion predicts a centre from recent observations. Last centre retains the previous location. Both trackers process identical detections. Only measured centres enter the scores."
        )
    else:
        p.table(
            517,
            ["Track", "First frame", "Last frame", "Observed", "Predicted", "Recoveries"],
            [
                (r["track_id"], r["first"], r["last"], r["measured"], r["coast"], r["recoveries"])
                for r in top
            ],
            [63, 88, 88, 85, 94, 102],
        )
        note = "No independent reference labels were supplied. The table describes the longest observed tracks. Recovery counts measure continuity of the assigned IDs. True identity accuracy is unknown."
    if "interruptions" in study.tables:
        counts = m["scores"][0]
        note = (
            f"Across {counts['episodes']} annotated interruptions, motion retained {counts['retained']} identities and changed {counts['changed']}. "
            f"At the boundaries {counts['missed_boundary']} lacked a measured match and {counts['unlabelled_boundary']} lacked labels. Only adjacent measured matches can establish retention."
        )
    p.paragraph(46, 671, note, size=11.4, leading=16, bottom=727)
    p.page(
        "02   Method and interpretation",
        "What preserves identity?",
        "A one-to-one assignment links colour components across frames. Prediction bridges a gap only while a track remains active.",
    )
    p.notes(
        [
            (
                "Candidate extraction",
                f"The {c['width']} x {c['height']} image stream uses a hue interval from {c['detector']['hue_low']} to {c['detector']['hue_high']}. Up to {c['max_tracks']} tracks can coexist. The detector withheld {m['ambiguous']} ambiguous components and dropped {m['rejected']} candidates at capacity.",
            ),
            (
                "Association",
                "Motion fits velocity to the latest eight observations. Last centre uses zero velocity for matching. A global minimum-cost assignment combines gated distance, size ratio and contour quality. Each track has an option to remain unmatched.",
            ),
            (
                "Gaps and recovery",
                f"Solid observations account for {m['measured']:,} positions. Another {m['coasts']:,} positions are predictions, excluded from the figure and reference scores. A later observation on the same track counts as a recovery. Retired IDs are never reused.",
            ),
            (
                "Reference matching",
                f"On each labelled frame a second assignment maximises matches within {c['score_radius_px']:g} px, then minimises centre distance. Misses and extras are unmatched labels and detections. A switch occurs when the next match for a target has a different track ID.",
            ),
            (
                "Identity score",
                "IDF1 is twice the matched count under one global identity mapping divided by the sum of visible labels and observations. RMSE uses frame-level matches. Scores depend on complete target labels within every reviewed frame.",
            ),
        ],
        step=107,
    )
    p.save()
