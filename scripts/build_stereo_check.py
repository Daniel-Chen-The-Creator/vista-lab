"""Offline validation on a calibrated Middlebury 2014 stereo pair with reference disparity."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from vista_lab.publication import BOLD
from vista_lab.research.dense import DenseOptions, compact_stereo
from vista_lab.research.geometry import Gates, Rig
from vista_lab.research.paper import ResearchPaper, fmt, percent
from vista_lab.research.stereo import image_file
from vista_lab.sources import file_id

ROOT = Path(__file__).resolve().parents[1]
RESULT = ROOT / "examples/research/depth/adirondack.json"
DATASET = "https://vision.middlebury.edu/stereo/data/scenes2014/datasets/Adirondack-perfect/"
DIGESTS = {
    "im0.png": "b322bad57398336a2730ad4363b267dff2324adcdf0b8aef2a01f931aeaf5ab9",
    "im1.png": "aeacdae282f68f20ea7175640e061ecddab686886b4a43fe5d4eff255f27beaa",
    "calib.txt": "eface1c113178399b8fc62470244cf4baea03a41304fc55ade487505e31604fe",
    "disp0.pfm": "7f60d0734b9a00c8ac56db21a36a2193b67e4ddb02d84360c476c094574a03ff",
}


def ground_truth(path: Path, rig: Rig):
    with path.open("rb") as stream:
        if stream.readline().strip() != b"Pf":
            raise ValueError("Expected a single-channel PFM file")
        w, h = map(int, stream.readline().split())
        if (w, h) != (rig.width, rig.height):
            raise ValueError("Disparity dimensions differ from calibration")
        # Middlebury disparities are already in pixels. The sign specifies endianness.
        dtype = "<f4" if float(stream.readline()) < 0 else ">f4"
        values = np.fromfile(stream, dtype=dtype)
        return np.flipud(values.reshape(h, w))


def errors(scan, ref, mask, rig):
    truth = ref[mask].astype(np.float64)
    disparity_error = np.abs(scan.disparity_px[mask] - truth)
    z_ref = rig.fx_px * rig.baseline_mm / (truth + rig.offset)
    absolute = np.abs(scan.z_mm[mask] - z_ref)
    return dict(
        pairs=int(mask.sum()),
        mae_px=float(disparity_error.mean()),
        bad2=float((disparity_error > 2.0).mean()),
        mae_mm=float(absolute.mean()),
        median_mm=float(np.median(absolute)),
        p95_mm=float(np.percentile(absolute, 95)),
        rmse_mm=float(np.sqrt(np.mean(absolute**2))),
        mean_relative=float(np.mean(absolute / z_ref)),
    )


def evaluate(source: Path):
    for name, checksum in DIGESTS.items():
        if file_id(source / name) != "sha256:" + checksum:
            raise ValueError(f"Unexpected Middlebury input {name}")
    rig = Rig.read(ROOT / "configs/stereo-adirondack.json")
    left, right = (image_file(source / f"im{i}.png", rig) for i in (0, 1))
    # Compute both maps before loading the disparity reference.
    scans = [
        compact_stereo(left, right, rig, Gates(), DenseOptions(disparities=288 // k, scale=k))
        for k in (1, 2)
    ]
    ref = ground_truth(source / "disp0.pfm", rig)
    valid = np.isfinite(ref) & ((ref + rig.offset) > 0)
    shared = valid & scans[0].valid & scans[1].valid
    summary = dict(
        source=DATASET,
        sha256=DIGESTS,
        valid_reference=int(valid.sum()),
        total=ref.size,
        shared=int(shared.sum()),
        results=[],
    )
    for k, scan in enumerate(scans, 1):
        accepted = valid & scan.valid
        summary["results"].append(
            dict(
                scale=k,
                disparities=288 // k,
                grid=scan.stats,
                coverage=float(accepted.sum() / valid.sum()),
                own=errors(scan, ref, accepted, rig),
                common=errors(scan, ref, shared, rig),
            )
        )
    return summary


def paper():
    s = json.loads(RESULT.read_text())
    a, b = s["results"]
    p = ResearchPaper(ROOT / "output/pdf/VISTA-Lab-Stereo-Validation.pdf", "Stereo validation")
    p.page(
        "01   Reference comparison",
        "Depth on a real stereo pair",
        "The Adirondack scene from Middlebury 2014 provides calibrated views and reference disparity. We compare full and half-resolution matching on the original image grid.",
    )
    p.measures(
        [
            ("Reference pixels", f"{s['valid_reference']:,}"),
            ("Shared pixels", f"{s['shared']:,}"),
            ("Shared fraction", percent(s["shared"] / s["valid_reference"])),
        ]
    )
    for j, (key, title) in enumerate(
        [("own", "Each method's accepted pixels"), ("common", "The same pixels for both methods")]
    ):
        y = 308 + 148 * j
        p.text(46, y, title, 14, BOLD)
        p.table(
            y + 14,
            ["Grid", "Support", "MAE (px)", "> 2 px", "Median (mm)", "P95 (mm)", "MAE (mm)"],
            [
                (
                    label,
                    percent(r[key]["pairs"] / s["valid_reference"]),
                    fmt(r[key]["mae_px"]),
                    percent(r[key]["bad2"]),
                    fmt(r[key]["median_mm"]),
                    fmt(r[key]["p95_mm"]),
                    fmt(r[key]["mae_mm"]),
                )
                for label, r in [("Full", a), ("Half", b)]
            ],
            [55, 67, 72, 61, 96, 84, 85],
            size=9.7,
        )
    p.notes(
        [
            (
                "Reading the two comparisons",
                "Support divides the number of matched reference pixels by all finite reference pixels. MAE is mean absolute error. The first two error columns use disparity. The last three use absolute axial depth error. The shared comparison removes the difference in pixel selection.",
            )
        ],
        top=603,
        step=117,
    )
    p.page(
        "02   Experimental protocol",
        "Where depth is uncertain",
        "Occlusion, repeated texture and image borders reduce coverage. A small median error can coexist with a long tail of correspondence failures.",
    )
    p.notes(
        [
            (
                "Calibration",
                "Both 2880 x 1988 images have a focal length of 4161.221 pixels and a baseline of 176.252 mm. Add 209.059 pixels to left minus right disparity before converting to depth. The reference undergoes the same geometric conversion.",
            ),
            (
                "Scale and matching",
                "Both settings use three-way semi-global block matching and a five-pixel window. The full grid searches 288 disparities and the half grid 144. The reduced images use area averaging. Each reduced disparity is doubled and assigned to its original two-by-two cell.",
            ),
            (
                "Support and rejection",
                "The reverse search uses the mirrored right image. A candidate must agree with its reverse match to within one original pixel. Only finite reference values enter evaluation. Rejected points remain missing. Matching never uses the reference.",
            ),
            (
                "Scope",
                "These results describe one calibrated static scene. Nearby pixels are dependent observations. Pixel counts do not measure the number of independent trials. Textureless areas, moving scenes and calibration drift require separate tests.",
            ),
            (
                "Source",
                "Scharstein et al., High-Resolution Stereo Datasets with Subpixel-Accurate Ground Truth, GCPR, 2014. Middlebury Adirondack, perfect rectification. The archived summary includes the source location and four file digests.",
            ),
        ],
        step=107,
    )
    p.save()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path)
    args = parser.parse_args()
    if args.source is not None:
        RESULT.parent.mkdir(parents=True, exist_ok=True)
        RESULT.write_text(
            json.dumps(evaluate(args.source), indent=2, sort_keys=True, allow_nan=False) + "\n"
        )
    paper()
