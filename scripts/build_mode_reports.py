"""Generate the public example reports and compact, verifiable numerical evidence."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from vista_lab.cli import parser
from vista_lab.db import Store
from vista_lab.research.commands import compute
from vista_lab.research.core import rows_csv

ROOT = Path(__file__).resolve().parents[1]
REPORTS = {
    "multi": ("Multi-Target", ["scores", "identities"]),
    "sync": ("Synchronized-Replay", ["contacts", "fingers"]),
    "tune": ("Parameter-Search", ["ranking", "heldout", "profiles"]),
    "depth": ("Stereo-Tracking", ["counts", "positions"]),
}


def build(mode):
    name, tables = REPORTS[mode]
    with TemporaryDirectory() as tmp, Store(Path(tmp) / "mode.sqlite") as store:
        study = compute(parser().parse_args([mode, "--example"]), store)
    dest = ROOT / "examples/research" / mode
    dest.mkdir(parents=True, exist_ok=True)
    results = {"configuration": study.configuration, "summary": study.summary}
    results["configuration"].pop("run_id", None)  # Session-specific storage key
    (dest / "results.json").write_text(
        json.dumps(results, indent=2, allow_nan=False, sort_keys=True) + "\n", encoding="utf-8"
    )
    for table in tables:
        rows_csv(dest / f"{table}.csv", study.tables[table])
    if "preset" in study.artifacts:
        (dest / "preset.json").write_text(
            json.dumps(study.artifacts["preset"], indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
    report = ROOT / "output/pdf" / f"VISTA-Lab-{name}.pdf"
    study.render(study, report)
    print(report.name)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--mode", choices=list(REPORTS))
    args = cli.parse_args()
    for mode in [args.mode] if args.mode else REPORTS:
        build(mode)
