"""Offline, explicitly constructed links between independent vision and HandSim clocks."""

from __future__ import annotations

from bisect import bisect_left
from collections import Counter
from dataclasses import dataclass
from statistics import fmean

import numpy as np

from ..db import Store
from ..hand import FINGERS, MODES
from ..hand.files import read_pair
from ..hand.importer import details, import_pair
from ..model import Experiment
from .checkpoints import check_events, timing_page
from .core import Study, number
from .paper import ResearchPaper, fmt


def nearest(times: list[float], target: float, tolerance: float):
    """Find a sample without extrapolation. Equal distances select the earlier sample."""
    if not times or target < times[0] - 1e-7 or target > times[-1] + 1e-7:
        return None, None, "outside"
    j = bisect_left(times, target)
    if j == len(times) or j and target - times[j - 1] <= times[j] - target + 1e-10:
        j -= 1
    residual = times[j] - target
    if abs(residual) > tolerance + 1e-7:
        return None, residual, "tolerance"
    return j, residual, "matched"


def intent_frames(exp):
    return [
        s.observation.stamp.index
        for s in exp.samples
        if any(e.get("kind") == "mock_intent" for e in s.events)
    ]


@dataclass(frozen=True)
class Clock:
    """Map an anchor frame to a hand time, optionally fitting the rate to a second pair."""

    anchor_frame: int | None = None
    offset_ms: float = 0.0
    rate: float = 1.0
    tolerance_ms: float = 17.0
    second_frame: int | None = None
    second_ms: float | None = None

    def fit(self, times, intents):
        if not times or any(b <= a for a, b in zip(times[:-1], times[1:], strict=True)):
            raise ValueError("Select a nonempty recording with increasing timestamps.")
        anchor = self.anchor_frame
        if anchor is None:
            anchor = intents[0] if intents else 0
        number(anchor, 0, len(times) - 1, "Anchor frame", integer=True)
        number(self.offset_ms, -1e8, 1e8, "Cycle time at anchor")
        number(self.tolerance_ms, 0, 5000, "Matching tolerance")
        if (self.second_frame is None) != (self.second_ms is None):
            raise ValueError("A second pair needs both a video frame and a cycle time.")
        rate = self.rate
        if self.second_frame is not None:
            if rate != 1.0:
                raise ValueError("Use a fixed clock rate or two anchor pairs.")
            k = number(self.second_frame, anchor + 1, len(times) - 1, "Second frame", integer=True)
            end = number(self.second_ms, 0, 1e8, "Second cycle time")
            rate = (end - self.offset_ms) / (times[k] - times[anchor])
        number(rate, 0.01, 100.0, "Hand clock rate")
        return anchor, rate


def catalog(store: Store):
    """List usable source pairs. Importing the bundled fixture is idempotent."""
    example = import_pair(store, read_pair())["batch_id"]
    batches = []
    for b in store.db.execute("SELECT batch_id,source FROM hand_batches ORDER BY rowid DESC"):
        entry = details(store, b["batch_id"])
        batches.append(dict(id=b["batch_id"], source=b["source"], cycles=entry["cycles"]))
    runs = [r for r in store.runs() if r["status"] == "complete" and r["frame_count"] > 0]
    default = next(
        (
            r["run_id"]
            for r in runs
            if r["scene"] == "demo" and store.info(r["run_id"])["config"].get("zone")
        ),
        None,
    )
    return dict(runs=runs, batches=batches, fixture=example, default=default)


def cycle_data(store: Store, identity: str, mode: str, cycle: int):
    if mode not in MODES:
        raise ValueError("Select M0 or M1")
    info = details(store, identity)
    if cycle is None:
        available = info["cycles"][mode]
        if not available:
            raise ValueError("No cycles available for this mode.")
        cycle = available[0]
    number(cycle, 1, 2**53 - 1, "Cycle", integer=True)
    key = identity, mode, cycle
    cond = " WHERE batch_id=? AND mode=? AND cycle=?"
    window = store.db.execute("SELECT * FROM hand_cycles" + cond, key).fetchone()
    if window is None:
        raise ValueError("Unknown cycle for this mode and batch.")
    samples = {k: [] for k in FINGERS}
    for row in store.db.execute(
        "SELECT finger,local_ms,t_ms,command_permille,fsr_adc,state,fault FROM hand_relative"
        + cond
        + " ORDER BY finger,local_ms",
        key,
    ):
        samples[row["finger"]].append(dict(row))
    contacts = {
        r[0]: r[1]
        for r in store.db.execute("SELECT finger,contact_confirm_ms FROM hand_summary" + cond, key)
    }
    return (
        dict(
            source=info["source"],
            batch_id=identity,
            mode=mode,
            cycle=cycle,
            origin_ms=window["start_ms"],
            end_ms=window["end_ms"],
        ),
        samples,
        contacts,
    )


def synchronize(
    store: Store,
    exp: Experiment,
    *,
    batch_id: str | None = None,
    mode="M1",
    cycle: int | None = None,
    clock: Clock | None = None,
    checkpoints: str | None = None,
):
    if exp.meta["status"] != "complete":
        raise ValueError("Select a complete visual recording.")
    if not batch_id:
        batch_id = import_pair(store, read_pair())["batch_id"]
    hand, series, confirmations = cycle_data(store, batch_id, mode, cycle)
    clock = clock or Clock()
    times = [s.observation.stamp.t_ms for s in exp.samples]
    intents = intent_frames(exp)
    anchor, rate = clock.fit(times, intents)
    mapped = [clock.offset_ms + (t - times[anchor]) * rate for t in times]
    config = dict(
        hand=hand,
        run_id=exp.meta["run_id"],
        input_id=exp.meta["input_id"],
        source=exp.meta["source"],
        width=exp.meta["width"],
        height=exp.meta["height"],
        zone=exp.meta["config"].get("zone"),
        fps=exp.meta["fps"],
        anchor_frame=anchor,
        anchor_ms=times[anchor],
        anchor_is_intent=anchor in intents,
        offset_ms=clock.offset_ms,
        rate=rate,
        second_frame=clock.second_frame,
        second_ms=clock.second_ms,
        tolerance_ms=clock.tolerance_ms,
        mapping="constructed",
        match_rule="nearest within support, earlier on tie",
    )
    alignments = []
    sample_usage = []
    contacts = []
    finger_stats = []
    raw_times = {finger: [x["local_ms"] for x in rows] for finger, rows in series.items()}
    line = []
    for i, sample in enumerate(exp.samples):
        state = sample.estimates["kalman"]
        obs = sample.observation
        raw = sample.estimates["raw"]
        line.append(
            dict(
                frame_index=i,
                vision_ms=times[i],
                source_ms=obs.stamp.source_ms,
                clock_issue=obs.stamp.issue,
                target_ms=mapped[i],
                raw_x_px=raw.x,
                raw_y_px=raw.y,
                x_px=state.x,
                y_px=state.y,
                status=state.status,
                intent=int(i in intents),
                matched_fingers=0,
            )
        )
    for finger in FINGERS:
        rows = series[finger]
        local = raw_times[finger]
        errors = []
        reasons = Counter()
        used = Counter()
        for i, target in enumerate(mapped):
            j, delta, status = nearest(local, target, clock.tolerance_ms)
            record = rows[j] if j is not None else {}
            if j is not None:
                used[j] += 1
                line[i]["matched_fingers"] += 1
                errors.append(abs(delta))
            reasons[status] += 1
            alignments.append(
                dict(
                    frame_index=i,
                    vision_ms=times[i],
                    mapped_ms=target,
                    batch_id=batch_id,
                    mode=mode,
                    cycle=hand["cycle"],
                    finger=finger,
                    status=status,
                    sample_ms=record.get("local_ms"),
                    hand_original_ms=record.get("t_ms"),
                    residual_ms=delta,
                    command_permille=record.get("command_permille"),
                    fsr_adc=record.get("fsr_adc"),
                    state=record.get("state"),
                    fault=record.get("fault"),
                )
            )
        for k, row in enumerate(rows):
            sample_usage.append(
                dict(
                    finger=finger,
                    hand_original_ms=row["t_ms"],
                    sample_ms=row["local_ms"],
                    matched_frames=used[k],
                )
            )
        finger_stats.append(
            dict(
                finger=finger,
                matched=reasons["matched"],
                outside=reasons["outside"],
                tolerance=reasons["tolerance"],
                mean_abs_ms=fmean(errors) if errors else None,
                max_abs_ms=max(errors, default=None),
                samples=len(local),
                selected=len(used),
                unused=len(local) - len(used),
            )
        )
        contact = confirmations[finger]
        first_hold = next((r["local_ms"] for r in rows if r["state"] == "HOLD"), None)
        if contact is None:
            k = residual = None
            relation = "unreported"
        else:
            k, residual, relation = nearest(mapped, contact, clock.tolerance_ms)
        contacts.append(
            dict(
                finger=finger,
                contact_ms=contact,
                first_hold_ms=first_hold,
                frame_index=k,
                vision_ms=times[k] if k is not None else None,
                frame_minus_contact_ms=residual,
                status=relation,
            )
        )
    counts = Counter(r["status"] for r in alignments)
    errors = [abs(r["residual_ms"]) for r in alignments if r["status"] == "matched"]
    totals = dict(
        frames=len(times),
        intents=intents,
        all_fingers=sum(r["matched_fingers"] == len(FINGERS) for r in line),
        some_fingers=sum(0 < r["matched_fingers"] < len(FINGERS) for r in line),
        requests=len(alignments),
        matched=counts["matched"],
        outside=counts["outside"],
        tolerance=counts["tolerance"],
        mean_abs_ms=fmean(errors) if errors else None,
        p95_abs_ms=float(np.percentile(errors, 95)) if errors else None,
        contacts=sum(r["contact_ms"] is not None for r in contacts),
        mapped_contacts=sum(r["frame_index"] is not None for r in contacts),
        unused=sum(r["unused"] for r in finger_stats),
        samples=sum(r["samples"] for r in finger_stats),
    )
    tables = dict(vision=line, alignment=alignments, contacts=contacts, fingers=finger_stats)
    if checkpoints is not None:
        summary, stats, checked = check_events(checkpoints, config, line, raw_times)
        totals["checkpoints"] = summary
        tables.update(checkpoint_stats=stats, checkpoints=checked)
    return Study(
        "sync", config, totals, dict(**tables, sample_usage=sample_usage), sync_pdf, tables
    )


def sync_pdf(study, path):
    s, c = study.summary, study.configuration
    hand = c["hand"]
    p = ResearchPaper(path, "Synchronized replay")
    p.page(
        "01   Offline replay",
        "Aligning two clocks",
        f"An explicit time mapping pairs a {s['frames']:,}-frame visual recording with HandSim mode {hand['mode']}, cycle {hand['cycle']}. Each finger is matched independently.",
    )
    p.measures(
        [
            ("All five fingers", f"{s['all_fingers']:,} frames"),
            ("Matched samples", f"{s['matched']:,}"),
            ("Mean gap (ms)", fmt(s["mean_abs_ms"])),
        ]
    )
    p.table(
        302,
        ["Finger", "Contact (ms)", "First hold (ms)", "Frame", "Offset (ms)", "Result"],
        [
            (
                r["finger"].title(),
                r["contact_ms"] if r["contact_ms"] is not None else "N/A",
                r["first_hold_ms"] if r["first_hold_ms"] is not None else "N/A",
                r["frame_index"] if r["frame_index"] is not None else "N/A",
                fmt(r["frame_minus_contact_ms"]),
                r["status"].title(),
            )
            for r in study.tables["contacts"]
        ],
        [67, 94, 100, 60, 92, 107],
        height=26,
    )
    tracks = study.tables["alignment"]
    p.plot(
        492,
        "Simulated command on the visual timeline (parts per thousand)",
        "Frame index",
        [
            (
                f.title(),
                [(r["frame_index"], r["command_permille"]) for r in tracks if r["finger"] == f],
            )
            for f in ("thumb", "middle", "pinky")
        ],
        height=97,
    )
    p.paragraph(
        46,
        681,
        "Contact times come from the cycle summary. The offset is mapped frame time minus contact time. First hold denotes a recorded controller state. It cannot establish a successful grasp. Lines end where no sample meets the match criteria.",
        size=11.2,
        leading=15,
        bottom=726,
    )
    p.page(
        "02   Timing protocol",
        "How the records are paired",
        "The two recordings have independent origins. The map is an analyst-defined replay convention. Timing residuals describe sampling differences.",
    )
    source = "a visual intent" if c["anchor_is_intent"] else "a selected frame"
    rule = "two selected pairs" if c["second_frame"] is not None else "a fixed rate"
    p.notes(
        [
            (
                "Anchor and rate",
                f"Video frame {c['anchor_frame']} at {c['anchor_ms']:.2f} ms marks {source}. Its cycle time is {c['offset_ms']:g} ms. Using {rule}, each subsequent video millisecond advances the simulation clock by {c['rate']:.5g} ms. Earlier times follow the same linear rule.",
            ),
            (
                "Boundaries",
                f"The first sample in this mode and cycle defines local zero at original time {hand['origin_ms']:,} ms. The nearest sample must lie within {c['tolerance_ms']:g} ms of the mapped time. Ties go to the earlier sample. The matcher never extrapolates or crosses cycles.",
            ),
            (
                "Coverage",
                f"Of {s['requests']:,} frame and finger pairs, {s['outside']:,} fall outside the recorded interval and {s['tolerance']:,} exceed the tolerance. The 95th percentile absolute residual is {fmt(s['p95_abs_ms'])} ms. The same sample can serve several visual frames.",
            ),
            (
                "Contact interpretation",
                f"The summary reports {s['contacts']} confirmations. Of these, {s['mapped_contacts']} have a nearby visual frame. An absent confirmation stays unreported. Simulated sensor readings are ADC counts and have no calibrated force units.",
            ),
            (
                "Replication",
                "The export preserves the video digest, batch, mode, cycle, frame times, original hand timestamps, signed sample residuals and match reasons. The alignment is for offline comparison only. It cannot measure physical response latency.",
            ),
        ],
        step=107,
    )
    if "checkpoints" in s:
        timing_page(p, study)
    p.save()
