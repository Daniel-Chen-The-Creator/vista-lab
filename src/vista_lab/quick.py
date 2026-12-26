"""Compatibility entry point for the first V1 recording exercise."""

from pathlib import Path

from .db import Store
from .exports import export
from .run import synthetic_run
from .synthetic import Sequence


def quick(out: Path, seed: int) -> Path:
    """Create a standalone replay using the same pipeline as the workbench."""
    out.mkdir(parents=True, exist_ok=False)
    with Store(out / "vista.sqlite3") as db:
        exp = db.load(synthetic_run(db, Sequence(seed=seed)))
        export(exp, out)
    return out / "replay.html"
