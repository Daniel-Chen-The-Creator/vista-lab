"""Paired annotation review with separate visibility and location denominators."""

import math

import numpy as np

from .core import Study, number
from .paper import ResearchPaper, fmt, percent
from .review import as_rows, read_rows


def agreement(first, second, threshold=5.0):
    """Both dictionaries contain Reference objects indexed in the same video."""
    number(threshold, 0.01, 1e5, "Tolerance")
    common = first.keys() & second.keys()
    if not common:
        raise ValueError("The two reviews have no frames in common.")
    disagreements = 0
    errors = []
    rows = []
    for i in sorted(first.keys() | second.keys()):
        a, b = first.get(i), second.get(i)
        err = None
        if a is None or b is None:
            reason = "only_second" if not a else "only_first"
        elif a.visible != b.visible:
            reason = "visibility"
            disagreements += 1
        elif a.visible:
            err = math.hypot(a.x - b.x, a.y - b.y)
            errors.append(err)
            reason = "distance" if err > threshold else "agree"
        else:
            reason = "hidden"
        rows.append(
            dict(
                frame_index=i,
                first_visible=None if a is None else int(a.visible),
                second_visible=None if b is None else int(b.visible),
                distance_px=err,
                reason=reason,
            )
        )
    n = len(errors)
    return dict(
        first=len(first),
        second=len(second),
        common=len(common),
        mismatches=disagreements,
        visibility_agreement=1 - disagreements / len(common),
        paired_visible=n,
        within=sum(d <= threshold for d in errors),
        median_px=float(np.median(errors)) if n else None,
        p95_px=float(np.percentile(errors, 95)) if n else None,
        maximum_px=max(errors, default=None),
    ), rows


def paired_review(meta, first, second, threshold=5.0):
    first, second = (read_rows(as_rows(x), meta) for x in (first, second))
    summary, rows = agreement(first, second, threshold)
    config = {k: meta[k] for k in ("input_id", "width", "height", "frame_count")}
    config["threshold_px"] = threshold
    return Study(
        "review",
        config,
        summary,
        dict(first=as_rows(first), second=as_rows(second), agreement=rows),
        agreement_pdf,
        detail=dict(disputes=[r for r in rows if r["reason"] in ("visibility", "distance")]),
    )


def agreement_pdf(study, path):
    m = study.summary
    t = study.configuration["threshold_px"]
    p = ResearchPaper(path, "Independent annotation review")
    p.page(
        "01   Agreement",
        "Two reviews of one recording",
        "How closely do the two label sets agree? This comparison uses the shared frame indices. No detector positions enter the calculation.",
    )
    p.measures(
        [
            ("Shared frames", f"{m['common']:,}"),
            ("Visibility agreement", percent(m["visibility_agreement"])),
            ("Both visible", f"{m['paired_visible']:,}"),
        ]
    )
    p.table(
        301,
        ["Tolerance", "Within tolerance", "Median", "95th percentile", "Maximum"],
        [
            (
                f"{t:g} px",
                f"{m['within']} / {m['paired_visible']}",
                fmt(m["median_px"]),
                fmt(m["p95_px"]),
                fmt(m["maximum_px"]),
            )
        ],
        [88, 121, 91, 125, 95],
    )
    rows = study.tables["agreement"]
    p.plot(
        411,
        "Distance between centres (px)",
        "Frame index",
        [("Distance", [(r["frame_index"], r["distance_px"]) for r in rows])],
        height=133,
    )
    p.block(
        644,
        "Review before adjudication",
        f"The two reviewers supplied {m['first']} and {m['second']} labels. They disagreed on visibility in {m['mismatches']} shared frames. Inspect all flagged differences against the original recording. Agreement alone does not establish accuracy.",
        729,
    )
    p.page(
        "02   Review protocol",
        "Resolving disagreements",
        "Use the same source file, frame numbering and definition of the target centre. Preserve both original label files.",
    )
    p.notes(
        [
            (
                "Independent readings",
                "Hide tracking overlays. Ask each reviewer to work from the unaltered recording without seeing the other labels. The software cannot determine whether the reviewers worked independently.",
            ),
            (
                "Visibility",
                "A missing label means unreviewed. A hidden label is an explicit visibility judgement. Agreement includes shared hidden labels and excludes every index present in only one review.",
            ),
            (
                "Position",
                "Euclidean distance in original pixels is defined only when both reviewers mark a target as visible. The table reports pixel distances. N/A indicates that there were no paired visible points.",
            ),
            (
                "Review queue",
                f"Inspect rows flagged visibility or distance in agreement.csv. The latter exceed the inclusive tolerance of {t:g} px. Record the reason for each change. A third review may be needed for unresolved ambiguity.",
            ),
            (
                "Reproducibility",
                "The export includes both numeric label sets, the video digest and per-frame outcomes. Save a separate adjudicated CSV for downstream scoring and retain these inputs unchanged.",
            ),
        ],
        step=107,
    )
    p.finish()
