"""Stereo trajectory report. Measurement uncertainty and reference errors remain distinct."""

from .paper import ResearchPaper, fmt, percent


def sparse_pdf(study, path):
    m, c = study.summary, study.configuration
    rig = c["rig"]
    g = c["gates"]
    p = ResearchPaper(path, "Stereo tracking")
    p.page(
        "01   Stereo vision",
        "Reconstructing 3D positions",
        f"{c['source']}. Rectified views yield a position in millimetres relative to the left camera. Every rejected pair keeps its original index and rejection reason.",
    )
    p.measures(
        [
            ("Accepted pairs", f"{m['valid']:,} / {m['total']:,}"),
            ("Coverage", percent(m["coverage"])),
            ("Median Z (mm)", fmt(m["median_z_mm"], 1)),
        ]
    )
    rows = study.tables["positions"]
    series = [("Measured", [(r["frame_index"], r["z_mm"]) for r in rows])]
    if any(r["reference_z_mm"] is not None for r in rows):
        series.append(("Reference", [(r["frame_index"], r["reference_z_mm"]) for r in rows]))
    else:
        series.extend(
            [(a.upper(), [(r["frame_index"], r[a + "_mm"]) for r in rows]) for a in ("x", "y")]
        )
        series[0] = ("Z", series[0][1])
    p.plot(
        308,
        "Optical depth (mm)" if len(series) == 2 else "Position in the left camera frame (mm)",
        "Frame index",
        series,
        height=133,
    )
    if m["compared"]:
        p.table(
            533,
            ["Reference pairs", "Z bias (mm)", "Z RMSE (mm)", "P95 (mm)", "3D RMSE (mm)"],
            [
                (
                    m["compared"],
                    fmt(m["bias_z_mm"]),
                    fmt(m["rmse_z_mm"]),
                    fmt(m["p95_abs_z_mm"]),
                    fmt(m["rmse_xyz_mm"]),
                )
            ],
            [108, 96, 106, 93, 117],
        )
        note = "Z bias is estimated minus reference depth. P95 is the 95th percentile absolute depth error. Spatial RMSE requires all three reference coordinates. Rejected pairs are excluded from the error statistics."
    else:
        p.table(
            533,
            ["Pairs", "Valid", "Rejected", "Mean model SD (mm)", "Reference errors"],
            [(m["total"], m["valid"], m["total"] - m["valid"], fmt(m["mean_sd_z_mm"]), "N/A")],
            [78, 78, 87, 143, 134],
        )
        note = "No accepted pair has a known reference depth. Accuracy cannot be inferred from model uncertainty. A separate measurement at a known distance can test the reconstruction."
    p.paragraph(46, 633, note, size=11.7, leading=17, bottom=698)
    p.page(
        "02   Geometry and limits",
        "How depth is recovered",
        "The rectified cameras have parallel viewing axes and a horizontal baseline. X increases to the right, Y downwards and Z away from the left camera.",
    )
    context = (
        "The source projects a moving 3D marker into two images. Independent colour detections provide the measured centres. Five right views omit the marker and three shift it vertically by seven pixels. The trajectory enters scoring only."
        if c["source"].startswith("Synthetic")
        else "Rectification, calibration and synchronized capture must precede measurement. Video timestamps are checked pairwise. The maximum permitted skew is "
        + f"{g['max_skew_ms']:g} ms. Matching timestamps alone cannot prove hardware synchronization."
    )
    if c.get("reference_count"):
        context = f"The experiment supplied {c['reference_count']} independent axial distances. {m['compared']} measurements could be compared. Reference distances were joined by frame after stereo reconstruction. Clock tolerance was {g['max_skew_ms']:g} ms."
    p.notes(
        [
            (
                "Intrinsics and scale",
                f"The images are {rig['width']} x {rig['height']} pixels. The horizontal and vertical focal lengths are {rig['fx_px']:g} and {rig['fy_px']:g} px. The left and right principal columns are {rig['cx_left_px']:g} and {rig['cx_right_px']:g} px. The common principal row is {rig['cy_px']:g} px. Baseline is {rig['baseline_mm']:g} mm.",
            ),
            (
                "Triangulation",
                "Corrected disparity is the left column minus the right column plus the right principal column minus the left one. Z is the horizontal focal length times baseline divided by corrected disparity. X uses the left column and Y the mean image row.",
            ),
            (
                "Acceptance",
                f"Reject row differences above {g['epipolar_px']:g} px and corrected disparities below {g['min_disparity_px']:g} px. Missing or ambiguous detections produce no coordinates. This analysis retains {m['valid']:,} of {m['total']:,} pairs. The export lists all causes of rejection.",
            ),
            (
                "First-order uncertainty",
                f"Assuming independent horizontal centre errors with SD {g['centre_sd_px']:g} px per eye, depth SD is depth times the combined disparity SD divided by corrected disparity. Mean predicted SD is {fmt(m['mean_sd_z_mm'])} mm. Calibration uncertainty is excluded.",
            ),
            ("Scope", context),
        ],
        step=107,
    )
    p.save()
