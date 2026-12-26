"""Numerical comparison of a selected preset against fixed factory settings."""

from .paper import ResearchPaper, fmt, percent


def tune_pdf(study, path):
    m, c = study.summary, study.configuration
    p = ResearchPaper(path, "Parameter search")
    p.page(
        "01   Parameter selection",
        "Testing a tracking preset",
        f"{c['source']} study. The search compares {m['candidates']} configurations on {m['dev_count']} development recordings. Only the winner and the default settings reach the {m['held_count']} held-out recordings.",
    )
    p.measures(
        [
            ("Default loss (px)", fmt(m["default_loss_px"])),
            ("Selected loss (px)", fmt(m["selected_loss_px"])),
            ("Relative gain", percent(m["relative_gain"])),
        ]
    )
    p.table(
        300,
        ["Profile", "EMA (ms)", "Noise (px)", "Accel. SD", "Dev. loss", "Test loss", "Coverage"],
        [
            (
                r["profile"],
                f"{r['ema_tau_ms']:g}",
                fmt(r["measurement_sd_px"], 1),
                f"{r['acceleration_sd_px_s2']:g}",
                fmt(r["loss_px"]),
                fmt(m[name + "_loss_px"]),
                percent(m[name + "_coverage"]),
            )
            for r, name in [(m["baseline"], "default"), (m["winner"], "selected")]
        ],
        [77, 71, 78, 72, 72, 73, 77],
    )
    # Ordered pairs are independent clips. A paired dot plot avoids suggesting a temporal trend.
    pairs = study.tables["heldout"]
    from ..publication import BLACK, BLUE, BOLD, LEFT, RIGHT, WHITE

    p.text(LEFT, 427, "Held-out loss by recording (px)", 13, BOLD)
    scale = max(max(row["selected_loss_px"], row["default_loss_px"]) for row in pairs) or 1.0
    x0 = LEFT + 36
    width = RIGHT - x0 - 8
    for k in range(3):
        value = scale * k / 2
        y = 576 - 122 * k / 2
        p.line(x0, y, RIGHT, y, BLUE, 1.2)
        p.text(x0 - 6, y + 3, fmt(value, 1), 9, align="right")
    for j, row in enumerate(pairs):
        x = x0 + width * (j + 0.5) / len(pairs)
        a, b = (576 - 122 * row[key + "_loss_px"] / scale for key in ("default", "selected"))
        p.line(x, a, x, b, BLACK, 1.1)
        p.circle(x, a, 4.3, WHITE, BLACK, 1.2)
        p.circle(x, b, 2.9, BLACK)
        if len(pairs) <= 22 or j % max(1, len(pairs) // 12) == 0:
            p.text(x, 594, str(j + 1), 9, align="center")
    for j, (title, col) in enumerate([("Default", WHITE), ("Selected", BLACK)]):
        x = LEFT + 7 + 104 * j
        p.circle(x, 618, 3.5, col, BLACK, 1.2)
        p.text(x + 11, 621, title, 10, BOLD)
    p.text(RIGHT, 621, "Recording index", 10, align="right")
    p.paragraph(
        LEFT,
        662,
        f"The selected preset improves {m['improved']} of {m['held_count']} held-out results. In {m['worse']} cases the loss increases. Coverage denotes the mean fraction of visible labels with a raw observation. Loss includes the cost of missed estimates. Values are averaged over recordings with equal weight.",
        size=11.4,
        leading=16,
        bottom=724,
    )
    p.page(
        "02   Selection protocol",
        "Keeping the test set separate",
        "Development labels propose colour settings and rank each candidate. Held-out labels enter only after the selected parameters have been fixed.",
    )
    d = c["preset"]["detector"]
    context = (
        "Five motion and appearance conditions use disjoint seeds for five development and fifteen test clips. Each clip has 75 frames. This tests new perturbations of the same renderer. The results apply to these rendered conditions."
        if c["source"] == "Synthetic"
        else "The study uses independent input files and rejects identical decoded streams. Different files may still show the same scene. Use separate recording sessions and collect fresh test labels after any further adjustment."
    )
    p.notes(
        [
            ("Recordings", context),
            (
                "Search space",
                f"The search crosses {m['profile_count']} detector profiles with EMA time constants of 12, 35 and 90 ms. Kalman position noise takes 0.8, 1.8 or 3.2 px. Acceleration noise takes 120, 400 or 1,200 pixels per second squared. A tie favours the earlier candidate.",
            ),
            (
                "Position loss",
                f"Visible-frame Euclidean errors are capped at {c['miss_px']:g} px. A missing estimate incurs that cap. Kalman and EMA receive weights of {c['kalman_weight']:.1%} and {1 - c['kalman_weight']:.1%} within the filtered term. This term contributes 80% of the cost. The remaining 20% is the capped raw centre error.",
            ),
            (
                "Hidden frames",
                "Where hidden labels exist, each clip also incurs one quarter of the cap times the fraction of hidden frames with a raw detection. The reported relative gain divides the reduction in mean held-out loss by default loss.",
            ),
            (
                "Selected detector",
                f"The {d['shape']} detector uses OpenCV hues {d['hue_low']} through {d['hue_high']}, saturation at least {d['saturation_min']}, value at least {d['value_min']} and area at least {d['min_area_px2']:g} square pixels. The export preserves the ranked grid, preset and paired errors.",
            ),
        ],
        step=107,
    )
    p.save()
