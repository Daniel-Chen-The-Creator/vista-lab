"""Portable, validated detector and estimator settings, independent of evaluation data."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

from ..filters import ALGORITHMS, FilterConfig
from ..model import DetectionConfig

SCHEMA = "vista.preset/1"


@dataclass(frozen=True)
class Preset:
    detector: DetectionConfig = DetectionConfig()
    filters: FilterConfig = FilterConfig()

    def to_dict(self):
        return dict(
            format=SCHEMA,
            algorithms=ALGORITHMS,
            detector=asdict(self.detector),
            filter=asdict(self.filters),
        )

    @classmethod
    def parse(cls, obj):
        if (
            not isinstance(obj, dict)
            or obj.get("format") != SCHEMA
            or obj.get("algorithms") != ALGORITHMS
        ):
            raise ValueError("Use a VISTA Lab parameter preset with matching algorithm versions.")
        expected = cls().to_dict()
        if set(obj) != set(expected) or any(
            not isinstance(obj[k], dict) or set(obj[k]) != set(expected[k])
            for k in ("detector", "filter")
        ):
            raise ValueError("The parameter preset has missing or unexpected fields.")
        try:
            return cls(DetectionConfig(**obj["detector"]), FilterConfig(**obj["filter"]))
        except (TypeError, OverflowError) as exc:
            raise ValueError("Invalid parameter type in preset.") from exc

    @classmethod
    def read(cls, path: Path):
        return cls.parse(json.loads(path.read_text(encoding="utf-8")))
