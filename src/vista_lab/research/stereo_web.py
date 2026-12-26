"""In-memory stereo previews and independent manual triangulations."""

from __future__ import annotations

from tempfile import TemporaryDirectory

from ..model import DetectionConfig
from .core import KEY, manifest, number
from .dense import DenseOptions, probe
from .geometry import Gates, Rig
from .media import Preview
from .stereo import measurement, run_depth, sparse_study


def origin(home, study_id):
    if not isinstance(study_id, str) or not KEY.fullmatch(study_id):
        raise ValueError("Select a stereo study")
    folder = home / "research" / study_id
    if not (folder / "study.json").is_file() or folder.is_symlink():
        raise ValueError("Unknown stereo study")
    info = manifest(folder)
    if info["mode"] != "depth":
        raise ValueError("Select a stereo study")
    return folder, info


def manual(home, obj):
    _, info = origin(home, obj["study_id"])
    c = info["configuration"]
    if c["method"] not in ("sparse", "dense") or c["source"] == "Measured image pairs":
        raise ValueError("Choose a source with images.")
    rig = Rig(**c["rig"])
    gates = Gates(**c["gates"])
    limit = 1 if c["method"] == "dense" else info["summary"]["total"]
    i = number(obj["index"], 0, limit - 1, "Frame", integer=True)
    reference = obj.get("reference_z_mm")
    if reference is not None:
        number(reference, 0.001, 1e9, "Known depth")
    if obj.get("left") is None or obj.get("right") is None:
        raise ValueError("Click a corresponding point in each image.")
    row = measurement(i, None, rig, gates, obj["left"], obj["right"], ref=(None, None, reference))
    return sparse_study(
        [row],
        rig,
        gates,
        "Manually paired points",
        c["input_ids"],
        metadata=dict(parent_study=info["study_id"], source_index=i),
    )


def stereo_route(api, store, action):
    from .web import parts, preview_key, saved

    home = store.path.parent
    if action == "manual":
        return saved(api, manual(home, api.read_json()))
    if action == "probe":
        obj = api.read_json()
        folder, info = origin(home, obj["study_id"])
        if info["configuration"]["method"] != "dense":
            raise ValueError("Choose a depth map.")
        return probe(folder / "depth.npz", Rig(**info["configuration"]["rig"]), obj["x"], obj["y"])
    previews = [Preview(), Preview(), Preview()]
    with TemporaryDirectory(dir=home) as d:
        if action in ("example", "texture"):
            cfg, files, rig = api.read_json(), [], None
        elif action in ("videos", "images", "dense", "points"):
            names = ["centres.csv"] if action == "points" else ["left.video", "right.video"]
            cfg, files = parts(api, d, names)
            if action == "points" and files[0].stat().st_size > 2_000_000:
                raise ValueError("Choose a coordinate CSV below 2 MB.")
            rig = Rig(**cfg["rig"])
        else:
            raise ValueError("Unknown stereo analysis.")
        study = run_depth(
            action,
            files,
            rig=rig,
            gates=Gates(**cfg.get("gates", {})),
            detector=DetectionConfig(**cfg.get("detector", {})),
            options=DenseOptions(**cfg.get("options", {})),
            previews=previews,
        )
    keys = [preview_key(api, clip) for clip in previews if clip.frames]
    return saved(api, study, previews=keys)
