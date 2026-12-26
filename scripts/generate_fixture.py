"""Make a small, explicitly synthetic HandSim v1 shape fixture from scratch."""

import csv
import statistics
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from vista_lab.hand import FINGERS, MODES

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "src/vista_lab/hand/data"
ARCHIVE = ROOT / "examples/VISTA-Lab-Synthetic-Hand.zip"


def generate(dest: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    with (
        (dest / "summary.csv").open("w", newline="", encoding="utf-8") as a,
        (dest / "traces.csv").open("w", newline="", encoding="utf-8") as b,
    ):
        summary, traces = csv.writer(a, lineterminator="\n"), csv.writer(b, lineterminator="\n")
        summary.writerow(
            [
                "source",
                "mode",
                "cycle",
                "finger",
                "contact_confirm_ms",
                "held_permille",
                "peak_adc",
                "mean_hold_adc",
            ]
        )
        traces.writerow(
            [
                "source",
                "mode",
                "cycle",
                "t_ms",
                "finger",
                "state",
                "command_permille",
                "fsr_adc",
                "fault",
            ]
        )
        for mode in MODES:
            for cycle in (1, 2):
                # Timing and ADC values are invented to exercise the importer and plots.
                prefix = ["synthetic_fixture", mode, cycle]
                holds = {finger: [] for finger in FINGERS}
                peaks = {finger: 0 for finger in FINGERS}
                stops = [60 if mode == "M0" else 33 + i * 4 + cycle * 2 for i in range(5)]
                for k in range(150):
                    t_ms = (cycle - 1) * 3000 + k * 20
                    for i, finger in enumerate(FINGERS):
                        command = max(0, min(k + 1, stops[i]) - max(0, k - 89)) * 10
                        state = (
                            ("HOLD" if k + 1 >= stops[i] else "APPROACH")
                            if k < 90
                            else ("RELEASE" if command else "OPEN")
                        )
                        adc = max(
                            0,
                            round(
                                352
                                + (command - (33 + i * 4 + cycle * 2) * 10) * 1.2
                                + ((k + cycle + i) % 7)
                                - 3
                            ),
                        )
                        if k < 28:
                            adc = 0
                        peaks[finger] = max(peaks[finger], adc)
                        if state == "HOLD":
                            holds[finger].append(adc)
                        traces.writerow(prefix + [t_ms, finger, state, command, adc, "NONE"])
                for i, finger in enumerate(FINGERS):
                    contact = "" if mode == "M0" else (stops[i] - 1) * 20
                    summary.writerow(
                        prefix
                        + [
                            finger,
                            contact,
                            stops[i] * 10,
                            peaks[finger],
                            round(statistics.mean(holds[finger]), 3),
                        ]
                    )


def package(data: Path, archive: Path) -> None:
    """Publish only the two synthetic CSVs with stable paths and no host metadata."""
    with ZipFile(archive, "w") as z:
        for name in ("summary.csv", "traces.csv"):
            item = ZipInfo(f"synthetic_fixture/results/simulation/{name}")
            item.create_system = 3
            item.external_attr = 0o100644 << 16
            z.writestr(item, (data / name).read_bytes(), compress_type=ZIP_DEFLATED)


if __name__ == "__main__":
    generate(OUT)
    package(OUT, ARCHIVE)
