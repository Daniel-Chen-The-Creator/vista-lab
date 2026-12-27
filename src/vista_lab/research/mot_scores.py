"""Independent reference ingestion and centre-based multi-object evaluation."""

from __future__ import annotations

import csv
import io
import math
from collections import Counter, defaultdict

from .assignment import assignment, match
from .core import Rows, number


def read_targets(text: str, w: int, h: int, n: int) -> Rows:
    """Label all targets of interest on each selected frame. Partial frame sets are allowed."""
    if not isinstance(text, str) or len(text) > 4_000_000:
        raise ValueError("Select a multi-target CSV under 4 MB.")
    stream = csv.DictReader(io.StringIO(text.lstrip("\ufeff")))
    fields = ["frame_index", "target_id", "x_px", "y_px", "visible"]
    if sorted(stream.fieldnames or []) not in (sorted(fields), sorted([*fields, "occluded"])):
        raise ValueError("Use frame_index,target_id,x_px,y_px,visible and optional occluded.")
    seen = set()
    counts = Counter()
    rows = []
    try:
        for r in stream:
            if None in r or None in r.values():
                raise ValueError("Unexpected number of fields")
            i = number(int(r["frame_index"]), 0, n - 1, "Frame", integer=True)
            target = number(int(r["target_id"]), 1, 2**31 - 1, "Target ID", integer=True)
            visible = number(int(r["visible"]), 0, 1, "Visibility", integer=True)
            counts[i] += 1
            if counts[i] > 64 or (i, target) in seen:
                raise ValueError("Use up to 64 unique targets per frame.")
            seen.add((i, target))
            x, y = (float(r[key]) if r[key].strip() else None for key in ("x_px", "y_px"))
            if (
                (x is None) != (y is None)
                or (visible and x is None)
                or (x is not None and not (0 <= x < w and 0 <= y < h))
            ):
                raise ValueError("Check the coordinates.")
            row = dict(frame_index=i, target_id=target, x_px=x, y_px=y, visible=visible)
            if "occluded" in r:
                row["occluded"] = number(int(r["occluded"]), 0, 1, "Occlusion flag", integer=True)
            rows.append(row)
    except (csv.Error, TypeError, ValueError, KeyError) as e:
        raise ValueError(f"Invalid multi-target label at line {stream.line_num}. {e}") from e
    if not rows:
        raise ValueError("The reference CSV is empty.")
    return sorted(rows, key=lambda r: (r["frame_index"], r["target_id"]))


def global_matches(pairs: Counter) -> int | None:
    """Maximise the number of gated correspondences under a global one-to-one ID map."""
    sources = sorted({a for a, _ in pairs})
    ids = sorted({b for _, b in pairs})
    if not sources:
        return 0
    # Avoid unbounded cubic work for severely fragmented custom recordings.
    if max(len(sources), len(ids)) > 256:
        return None
    cost = [[-pairs[a, b] for b in ids] + [0] * max(0, len(sources) - len(ids)) for a in sources]
    return -sum(cost[i][j] for i, j in enumerate(assignment(cost)))


def evaluate_tracks(tracks: Rows, labels: Rows, radius: float):
    """Use observed centres only. Count identity changes across gaps at the next match."""
    by_ref = defaultdict(list)
    observed = defaultdict(list)
    for r in labels:
        by_ref[r["frame_index"]].append(r)
    for t in tracks:
        if t["state"] != "coast":
            observed[t["frame_index"]].append(t)
    earlier = {}
    pairs = Counter()
    events = []
    gt = found = switches = 0
    distances = []
    for i, rows in sorted(by_ref.items()):
        targets = [r for r in rows if r["visible"]]
        pred = observed[i]
        gt += len(targets)
        found += len(pred)
        costs = []
        for r in targets:
            costs.append([])
            for p in pred:
                d = math.hypot(r["x_px"] - p["x_px"], r["y_px"] - p["y_px"])
                if d <= radius:
                    pairs[r["target_id"], p["track_id"]] += 1
                costs[-1].append(d if d <= radius else None)
        # A missed target costs more than every possible distance in this frame.
        chosen = match(costs, miss=(len(targets) + 1) * radius + 1)
        for k, r in enumerate(targets):
            key = r["target_id"]
            track_id = d = None
            event = "miss"
            if k in chosen:
                j = chosen[k]
                track_id = pred[j]["track_id"]
                d = costs[k][j]
                distances.append(d)
                changed = key in earlier and earlier[key] != track_id
                event = "switch" if changed else "hit"
                switches += int(changed)
                earlier[key] = track_id
            events.append(
                dict(frame_index=i, target_id=key, track_id=track_id, error_px=d, event=event)
            )
        for j, t in enumerate(pred):
            if j not in chosen.values():
                events.append(
                    dict(
                        frame_index=i,
                        target_id=None,
                        track_id=t["track_id"],
                        error_px=None,
                        event="extra",
                    )
                )
    tp = len(distances)
    idtp = global_matches(pairs)
    fp, fn = found - tp, gt - tp
    return dict(
        labelled_frames=len(by_ref),
        visible=gt,
        observations=found,
        matches=tp,
        false_positives=fp,
        misses=fn,
        switches=switches,
        precision=tp / found if found else None,
        recall=tp / gt if gt else None,
        mota=1 - (fp + fn + switches) / gt if gt else None,
        idtp=idtp,
        idf1=2 * idtp / (gt + found) if gt + found and idtp is not None else None,
        rmse_px=math.sqrt(sum(d * d for d in distances) / tp) if tp else None,
    ), events


def interruptions(labels: Rows, events: Rows):
    """Count one event per target and contiguous gap, never bridging unlabelled frames.

    Interrupted targets may be partially visible. Both adjacent clear frames must
    exist and have measured matches before retention can be credited.
    """
    by_id = defaultdict(dict)
    for r in labels:
        by_id[r["target_id"]][r["frame_index"]] = bool(r.get("occluded") or not r["visible"])
    observed = {
        (e["target_id"], e["frame_index"]): e["track_id"]
        for e in events
        if e["target_id"] is not None
    }
    out = []
    for target, frames in sorted(by_id.items()):
        for start, blocked in sorted(frames.items()):
            if not blocked or frames.get(start - 1):
                continue
            end = start
            while frames.get(end + 1):
                end += 1
            before = observed.get((target, start - 1))
            after = observed.get((target, end + 1))
            if start - 1 not in frames or end + 1 not in frames:
                status = "unlabelled_boundary"
            elif before is None or after is None:
                status = "missed_boundary"
            else:
                status = "retained" if before == after else "changed"
            out.append(
                dict(
                    target_id=target,
                    first_frame=start,
                    last_frame=end,
                    duration_frames=end - start + 1,
                    prior_id=before,
                    next_id=after,
                    outcome=status,
                )
            )
    counts = Counter(row["outcome"] for row in out)
    return dict(
        episodes=len(out),
        **{
            key: counts[key]
            for key in ("retained", "changed", "unlabelled_boundary", "missed_boundary")
        },
    ), out
