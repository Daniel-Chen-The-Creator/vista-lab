"""Build an English report from the offline replay and simulator evidence."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from vista_lab.db import Store
from vista_lab.hand import FINGERS
from vista_lab.hand.evaluation import challenge_gate, evaluate_batch
from vista_lab.hand.files import read_pair
from vista_lab.hand.fixture import fixture
from vista_lab.hand.importer import import_pair
from vista_lab.hand.validation import validate_file
from vista_lab.publication import BLACK, BLUE, BOLD, LEFT, MONO, RIGHT, SPAN, Paper
from vista_lab.report import trace

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "examples/hand-study.json"
LOG = ROOT / "examples/hand-events.jsonl"
DEST = ROOT / "output/pdf/VISTA-Lab-Hand-Simulation.pdf"
REVISION = "7017d211d0d2bdf8836d970b3ce58befe26ffeff"
SUMMARY = "fd1e2a99763b413f24f3d506922108af10be7918575b79a656d0617ede7e3d02"
TRACES = "0dbb096c9ef84651dc52b2dac1e82aaaf10f2aa3b13fafd235d68a74b9eb7d39"


def measure(path: Path | None) -> dict:
    # Keep the provenance of this specific publication fixed. The importer also accepts other batches.
    pair = read_pair(path)
    if path is not None and pair.hashes != (SUMMARY, TRACES):
        raise ValueError("This study cites a specific published CSV pair. The file digests differ.")
    with TemporaryDirectory() as tmp, Store(Path(tmp) / "readings.sqlite") as store:
        info = import_pair(store, pair, reference=path is not None)
        if import_pair(store, pair)["imported"]:
            raise ValueError("Duplicate import")
        return evaluate_batch(store, info["batch_id"])


def vision(p: Paper, summary, events):
    params = events[0]["zone"]
    p.next_page()
    p.text(LEFT, 47, "VISTA Lab", 15, BOLD)
    p.text(RIGHT, 47, "SIMULATION STUDY", 10, BOLD, align="right")
    p.line(LEFT, 65, RIGHT, 65, BLACK, 0.8)
    p.text(LEFT - 2, 138, "From visual tracking", 44, BOLD)
    p.text(LEFT - 2, 189, "to simulated intent", 44, BOLD)
    p.paragraph(
        LEFT,
        233,
        "An offline evaluation of a virtual grasp region and two control policies",
        size=16,
        leading=21,
        bottom=263,
    )
    p.fill(LEFT, 277, SPAN, 87, BLUE)
    for i, (n, label) in enumerate(
        [
            (summary["events"], "Image frames"),
            (summary["reasons"]["prediction_only"], "Prediction-only frames"),
            (summary["intents"], "Simulated intents"),
        ]
    ):
        x = LEFT + 17 + 170 * i
        p.text(x, 320, str(n), 29, BOLD)
        p.text(x, 345, label, 10.5)
    p.block(
        411,
        "Research question",
        "Can a causal vision pipeline issue a single simulated intent on stable entry, suppress repeated triggers during a visit and reject prediction-only frames? The test uses a synthetic disc with a temporary occlusion.",
        495,
    )
    rows = []
    for code, name in [
        ("collecting_observations", "First eligible entry"),
        ("stable_entry", "Intent recorded"),
        ("awaiting_exit", "Cooldown complete"),
        ("observed_exit", "Observed exit"),
    ]:
        e = next(r for r in events if r["reason"] == code)
        rows.append(
            [
                name,
                e["frame_index"],
                f"{e['timestamp_ms'] / 1000:.3f}",
                f"{e['position'][0]:.1f}",
                f"{e['position'][1]:.1f}",
            ]
        )
    p.table(
        505,
        ["Transition", "Frame", "Time (s)", "X (px)", "Y (px)"],
        rows,
        [186, 72, 90, 86, 86],
        height=25,
    )
    p.paragraph(
        LEFT,
        659,
        f"The confirmation rule requires {params['stable_frames']} consecutive detections. Both the observed and Kalman centres must fall inside the region. Table coordinates are Kalman estimates. No device commands were generated.",
        size=11,
        leading=15,
        bottom=705,
    )
    p.footer()


def challenge(p, rows, params):
    p.page(
        "01   Controlled checks",
        "When should the gate close?",
        "A positive control and eight adverse cases test the state transition. Every trial starts with a fresh adapter. The outcome is a count of offline events.",
    )
    cells = []
    for item in rows:
        cells.append([item["case"], item["result"].replace("_", " ").capitalize(), item["intents"]])
    p.table(210, ["Condition", "Final decision", "Intents"], cells, [215, 218, 87], height=23)
    p.paragraph(
        LEFT,
        462,
        "Each trial contains five samples 20 ms apart. Except for the uncalibrated trial, which requests millimetres from the outset, adverse trials change the last sample. In the control, all five observations are stationary and inside the zone.",
        size=10.5,
        leading=15,
        bottom=516,
    )
    p.block(
        551,
        "Decision rule",
        f"The rectangle spans x = {params['x']:g} to {params['x'] + params['w']:g} px and y = {params['y']:g} to {params['y'] + params['h']:g} px. The maximum estimated speed is {params['max_speed']:g} px/s. Samples expire after {params['ttl_ms']:g} ms. A frame gap over {params['max_gap_ms']:g} ms interrupts an entry. A forecast cannot substitute for a new detection.",
        635,
    )
    p.block(
        660,
        "Rearming",
        f"The gate waits {params['cooldown_ms']:g} ms, then requires both centres outside. Only a new stable visit can trigger again. These values define a software test and have no hardware safety meaning.",
        725,
    )


def comparison(p, public):
    modes = public["modes"]
    p.page(
        "02   Simulator comparison",
        "Fixed and contact stops",
        "M0 applies a fixed closing command. M1 stops each finger when the simulator confirms contact. The two modes are compared descriptively over their own cycles.",
    )

    def stat(mode, field):
        v = modes[mode]["cycle_means"][field]
        return f"{v['mean']:.2f} ({v['sd']:.2f})" if v["n"] else "N/A"

    rows = []
    for label, field in [
        ("Held command (per mille)", "held_permille"),
        ("Peak ADC (counts)", "peak_adc"),
        ("Mean hold ADC (counts)", "mean_hold_adc"),
        ("Contact time (ms)", "contact_confirm_ms"),
    ]:
        rows.append([label, stat("M0", field), stat("M1", field)])
    p.table(207, ["Cycle summary", "M0", "M1"], rows, [210, 155, 155], height=26)
    p.paragraph(
        LEFT,
        360,
        "Within each cycle, average the five finger summaries. Entries give the mean and sample standard deviation in parentheses over 20 cycles per mode. M0 has no contact confirmation. The table uses the published synthetic summaries.",
        size=10.5,
        leading=15,
        bottom=409,
    )
    p.text(LEFT, 449, "Finger variation under M1", 15, BOLD)
    rows = []
    for finger in FINGERS:
        g = modes["M1"]["fingers"][finger]
        rows.append(
            [
                finger.title(),
                g["held_permille"]["n"],
                *[
                    f"{g[k]['mean']:.1f}"
                    for k in ("held_permille", "peak_adc", "contact_confirm_ms")
                ],
            ]
        )
    p.table(
        465,
        ["Finger", "Cycles", "Held (per mille)", "Peak ADC", "Contact (ms)"],
        rows,
        [100, 77, 126, 104, 113],
        height=23,
    )
    reduction = (
        modes["M0"]["cycle_means"]["held_permille"]["mean"]
        - modes["M1"]["cycle_means"]["held_permille"]["mean"]
    )
    p.block(
        647,
        "Interpretation",
        f"M1 used {reduction:.1f} fewer command units per thousand on average. These simulator outputs cannot determine force, slip, physical safety or grasp success. Independent physical measurements would be required.",
        724,
    )


def consistency(p, public, small):
    p.page(
        "03   Data integrity",
        "From traces to summaries",
        "The input audit compares per-finger summaries with values recalculated from the corresponding mode, cycle and finger. The two datasets are analysed separately.",
    )
    rows = []
    for name, item in [("Public simulation", public), ("Local fixture", small)]:
        audit = item["audit"]
        rows.append(
            [
                name,
                f"{item['trace_rows']:,}",
                f"{audit['peak_matches']} / {item['summary_rows']}",
                f"{audit['command_matches']} / {item['summary_rows']}",
                f"{audit['confirmation_matches']} / {audit['confirmation_pairs']}",
            ]
        )
    p.table(
        210,
        ["Dataset", "Samples", "Peaks", "Commands", "Times"],
        rows,
        [150, 88, 92, 98, 92],
        height=26,
    )
    p.paragraph(
        LEFT,
        312,
        "Cells give exact matches over eligible summaries. Compare the sampled maximum ADC, maximum command and first CONTACT time. The local fixture encodes confirmation at the onset of HOLD. Blank M0 confirmations are excluded.",
        size=10.5,
        leading=15,
        bottom=359,
    )
    p.block(
        401,
        "Mean hold signal",
        f"Recomputing the arithmetic mean over samples marked HOLD gave maximum absolute discrepancies of {public['audit']['max_hold_difference']:.4f} counts in the public simulation and {small['audit']['max_hold_difference']:.4f} counts in the fixture. The cause cannot be established from the two CSVs alone.",
        478,
    )
    series = {}
    for mode in ("M0", "M1"):
        samples = fixture()["cycles"]["1"]["traces"][mode]["index"]
        series[mode] = [(r[0] / 1000, r[1]) for r in samples]
    trace(p, series, 517, 107, "Index finger command (per mille) over cycle time (s)")
    p.paragraph(
        LEFT,
        694,
        "The plot uses cycle 1 of the independently generated fixture. Time starts at each mode's first sample in the cycle. The vision sequence has its own clock and is never aligned to these curves.",
        size=10.5,
        leading=15,
        bottom=728,
    )


def provenance(p):
    p.page(
        "04   Reproduction",
        "Sources and scope",
        "The vision log, the small software fixture and the public simulation have distinct origins. Each can be checked independently.",
    )
    p.block(
        211,
        "Vision log",
        "The image sequence uses seed 42 at 640 x 480 px and 30 Hz. Each record preserves source time, receipt time, status, observed and estimated centres, velocity, forecast and gate settings. The validator reconstructs every state transition.",
        292,
    )
    p.block(
        327,
        "Public simulation",
        "The public dataset consists of summary.csv and traces.csv under results/simulation in the following GitHub repository. This audit covers those files only. Equivalence to a separately distributed HandSim archive remains unverified.",
        400,
    )
    p.text(LEFT, 422, "Daniel-Chen-The-Creator / Tendon-Driven-Robotic-Hand-Research", 11, BOLD)
    p.text(LEFT, 444, "Commit   " + REVISION, 10, MONO)
    p.text(
        LEFT,
        467,
        "The two SHA-256 file digests and numerical summaries are preserved in examples/hand-study.json.",
        10.2,
    )
    p.block(
        509,
        "Offline reproduction",
        "Run these commands from the source directory. The final command rechecks the vision events and local fixture, then reads the saved aggregate results for the public dataset. To repeat the CSV audit, add --reference followed by the dataset root.",
        589,
    )
    for i, line in enumerate(
        [
            "python -m vista_lab hand-demo --mock",
            "python -m vista_lab validate-events examples/hand-events.jsonl",
            "python scripts/build_hand_study.py",
        ]
    ):
        p.text(LEFT, 608 + 21 * i, line, 10, MONO)
    p.paragraph(
        LEFT,
        690,
        "The software and report were prepared with AI assistance. These synthetic checks establish behaviour for the stated inputs only. There were no physical hand trials.",
        size=10.5,
        leading=15,
        bottom=724,
    )


def build(reference=None, path=DEST):
    events = [json.loads(line) for line in LOG.read_text(encoding="utf-8").splitlines()]
    summary = validate_file(LOG)
    small = measure(None)
    if reference is not None:
        public = measure(reference)
    else:
        public = json.loads(EVIDENCE.read_text(encoding="utf-8"))["public"]
        if (public["summary_sha256"], public["traces_sha256"]) != (SUMMARY, TRACES):
            raise ValueError("Reference fingerprints differ")
    challenge_rows = challenge_gate()
    record = {
        "source_commit": REVISION,
        "fixture": small,
        "public": public,
        "vision": summary,
        "trials": challenge_rows,
    }
    if reference is not None:
        EVIDENCE.write_text(
            json.dumps(record, ensure_ascii=True, allow_nan=False, indent=2) + "\n",
            encoding="utf-8",
        )
    elif json.loads(EVIDENCE.read_text(encoding="utf-8")) != record:
        raise ValueError("Fresh checks differ from the saved report inputs")
    p = Paper(
        path,
        "VISTA Lab | From visual tracking to simulated intent",
        "VISTA Lab    /    Offline hand simulation",
    )
    vision(p, summary, events)
    challenge(p, challenge_rows, events[0]["zone"])
    comparison(p, public)
    consistency(p, public, small)
    provenance(p)
    p.save()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--reference", type=Path, help="Read both reference CSVs and refresh aggregate results"
    )
    args = cli.parse_args()
    build(args.reference)
    print(DEST)
