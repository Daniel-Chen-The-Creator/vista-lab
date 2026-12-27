"""Local research studio routes. Only application-generated IDs name saved studies."""

from __future__ import annotations

import json
import re
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from ..exports import zip_export
from ..hand.files import read_zip
from ..hand.importer import import_pair
from ..model import DetectionConfig
from ..replay import WEB
from ..run import synthetic_run, video_run
from ..synthetic import RENDERER, Sequence, Synthetic
from .agreement import paired_review
from .core import history, manifest
from .media import MAX_BYTES, Preview
from .multi import TrackConfig, run_multi
from .preset import Preset
from .review import as_rows, csv_labels, demo_clip, draft, evaluate, read_rows
from .sync import Clock, catalog, synchronize
from .tune import Search, run_search
from .tune_inputs import Recording


def studio_page():
    template = (WEB / "studio.html").read_text(encoding="utf-8")

    def joined(names):
        return "\n".join((WEB / n).read_text(encoding="utf-8") for n in names)

    return (
        template.replace("<!--MARK-->", joined(["mark.svg"]))
        .replace("/*STYLE*/", joined(["style.css", "studio.css"]))
        .replace(
            "/*SCRIPT*/",
            joined(
                [
                    "studio.js",
                    "studio-review.js",
                    "studio-multi.js",
                    "studio-sync.js",
                    "studio-tune.js",
                    "studio-orbit.js",
                    "studio-depth.js",
                ]
            ),
        )
    ).encode()


def saved(api, study, **temporary):
    directory = study.save(api.server.database.parent)
    return {**manifest(directory), "detail": study.detail, **temporary}


def result_file(api, folder, name):
    if not (folder / "study.json").is_file() or folder.is_symlink():
        raise ValueError("Unknown research study")
    if name == "bundle.zip":
        with TemporaryDirectory(dir=folder.parent) as temp:
            content = zip_export(folder, Path(temp) / name).read_bytes()
    else:
        path = folder / name
        if not path.is_file() or path.is_symlink():
            raise ValueError("Unavailable result file")
        content = path.read_bytes()
    mime = {
        ".zip": "application/zip",
        ".csv": "text/csv",
        ".pdf": "application/pdf",
        ".json": "application/json",
        ".npz": "application/octet-stream",
        ".ply": "application/octet-stream",
    }
    return api.respond(content, mime[Path(name).suffix], name=f"vista-{folder.name[:8]}-{name}")


def get(api, path):
    home = api.server.database.parent
    if path == "/api/studio/history":
        return api.json(history(home))
    frame = re.fullmatch(r"/api/studio/frame/([0-9a-f]{32})/(\d{1,5})", path)
    if frame:
        return api.respond(api.server.memory.frame(frame[1], int(frame[2])), "image/jpeg")
    request = re.fullmatch(
        r"/api/studio/study/([0-9a-f]{32})/(bundle\.zip|report\.pdf|(?:study|preset|detector|filters|rig|rectification)\.json|depth\.npz|cloud\.ply|[a-z_]+\.csv)",
        path,
    )
    if request:
        return result_file(api, home / "research" / request[1], request[2])
    raise ValueError("Unknown research resource")


def upload(api, path):
    if api.headers.get("Content-Type", "").split(";")[0] != "application/octet-stream":
        raise ValueError("Choose a binary video file")
    path.write_bytes(api.read_body(MAX_BYTES))
    cfg = json.loads(api.headers.get("X-Settings", "{}"))
    if not isinstance(cfg, dict):
        raise ValueError("Invalid input settings")
    return cfg


def parts(api, folder, names, *, minimum=None):
    """Bound a local binary upload. Client names never enter server paths."""
    if api.headers.get("Content-Type", "").split(";")[0] != "application/octet-stream":
        raise ValueError("Select local files")
    lengths = json.loads(api.headers.get("X-Parts", "[]"))
    minimum = len(names) if minimum is None else minimum
    if (
        not isinstance(lengths, list)
        or not minimum <= len(lengths) <= len(names)
        or any(type(n) is not int or not 0 < n <= MAX_BYTES for n in lengths)
    ):
        raise ValueError("Invalid file sizes or file count")
    settings = json.loads(api.headers.get("X-Settings", "{}"))
    if not isinstance(settings, dict):
        raise ValueError("Invalid analysis settings")
    data = memoryview(api.read_body(MAX_BYTES * 2))
    if sum(lengths) != len(data):
        raise ValueError("Incomplete file upload")
    files = []
    cursor = 0
    for j, length in enumerate(lengths):
        file = Path(folder) / names[j]
        file.write_bytes(data[cursor : cursor + length])
        files.append(file)
        cursor += length
    return settings, files


def preview_key(api, preview):
    key = uuid4().hex
    api.server.memory.put(key, preview)
    return key


def multi_route(api, store, example):
    preview = Preview()
    with TemporaryDirectory(dir=store.path.parent) as d:
        cfg, files = (
            (api.read_json(), [])
            if example
            else parts(api, d, ["sample.video", "labels.csv"], minimum=1)
        )
        labels = files[1].read_text(encoding="utf-8-sig") if len(files) > 1 else None
        study = run_multi(
            None if example else files[0],
            detector=DetectionConfig(**cfg.get("detector", {})),
            options=TrackConfig(**cfg.get("options", {})),
            labels=labels,
            preview=preview,
        )
    return saved(api, study, preview=preview_key(api, preview))


def open_video(api, store, example):
    preview = Preview()
    with TemporaryDirectory(dir=store.path.parent) as d:
        path = Path(d) / ("practice.avi" if example else "source.video")
        config = api.read_json() if example else upload(api, path)
        sample = demo_clip(path) if example else {}
        rid = video_run(
            store,
            path,
            detector=DetectionConfig(**config.get("detector", {})),
            preview=lambda im, _: preview.append(im),
        )
    api.server.memory.put(rid, preview)
    exp = store.load(rid)
    if example:
        api.server.practice_id = exp.meta["input_id"]
    return dict(
        run_id=rid,
        width=exp.meta["width"],
        height=exp.meta["height"],
        frames=[
            dict(t=s.observation.stamp.t_ms, x=s.estimates["raw"].x, y=s.estimates["raw"].y)
            for s in exp.samples
        ],
        draft=draft(store, exp.meta),
        practice=as_rows(sample),
    )


def review_route(api, store, action):
    if action in ("open", "example"):
        return open_video(api, store, action == "example")
    obj = api.read_json(3 * 1024 * 1024)
    info = store.info(obj["run_id"])
    if info["source"] != "video" or info["status"] != "complete":
        raise ValueError("Open a complete recording.")
    if action == "draft":
        return draft(store, info, obj)
    if action == "parse":
        return as_rows(csv_labels(obj["csv"], info["width"], info["height"], info["frame_count"]))
    if action == "compare":
        other = csv_labels(obj["csv"], info["width"], info["height"], info["frame_count"])
        return saved(
            api, paired_review(info, read_rows(obj["rows"], info), other, obj.get("threshold", 5.0))
        )
    if action == "score":
        exp = store.load(info["run_id"])
        study = evaluate(
            exp,
            read_rows(obj["rows"], info),
            obj.get("threshold", 5.0),
            source="Synthetic practice video"
            if api.server.practice_id == info["input_id"]
            else "Local video",
        )
        study.detail["errors"] = study.tables["errors"]
        return saved(api, study)
    raise ValueError("Unknown review action")


def sync_route(api, store, action):
    if action == "sources":
        api.read_json()
        return catalog(store)
    if action == "import":
        batch = import_pair(store, read_zip(BytesIO(api.read_body(64 << 20))))
        return dict(batch_id=batch["batch_id"], **catalog(store))
    if action != "align":
        raise ValueError("Unknown synchronization request")
    cfg = api.read_json(1024 * 1024)
    exp = store.load(cfg["run_id"])
    meta = exp.meta
    if len(exp.samples) > 12000:
        raise ValueError("For long recordings use the sync command.")
    study = synchronize(
        store,
        exp,
        batch_id=cfg["batch_id"],
        mode=cfg["mode"],
        cycle=cfg["cycle"],
        clock=Clock(**cfg["clock"]),
        checkpoints=cfg.get("checkpoints"),
    )
    rid = meta["run_id"]
    cached = api.server.memory.contains(rid, len(exp.samples))
    if (
        not cached
        and meta["source"] == "synthetic"
        and meta["config"].get("renderer") == RENDERER
        and len(exp.samples) <= 3600
    ):
        synthetic = Synthetic(Sequence(**meta["config"]["sequence"]))
        preview = Preview()
        try:
            for image, _ in synthetic.frames():
                preview.append(image)
        except ValueError:
            # Even when a source exceeds the preview budget its trajectory is usable.
            pass
        else:
            api.server.memory.put(rid, preview)
            cached = True
    return saved(api, study, preview=rid if cached else None)


def tune_route(api, store, action):
    if action == "example":
        return saved(api, run_search(Search(**api.read_json())))
    if action == "open":
        with TemporaryDirectory(dir=store.path.parent) as d:
            cfg, files = parts(api, d, ["development.video", "dev.csv", "held.video", "held.csv"])
            if max(files[1].stat().st_size, files[3].stat().st_size) > 2_000_000:
                raise ValueError("Each reference CSV must be under 2 MB.")
            study = run_search(
                Search(**cfg),
                development=[Recording("video", video=files[0], labels=files[1])],
                held=[Recording("video", video=files[2], labels=files[3])],
            )
        return saved(api, study)
    if action in ("apply", "validate"):
        preset = Preset.parse(api.read_json())
        if action == "validate":
            return preset.to_dict()
        rid = synthetic_run(store, detector=preset.detector, filters=preset.filters)
        return dict(run_id=rid)
    raise ValueError("Unknown tuning request")


def post(api, store, path):
    if path.startswith("/api/studio/review/"):
        return review_route(api, store, path.rsplit("/", 1)[1])
    if path in ("/api/studio/multi/example", "/api/studio/multi/open"):
        return multi_route(api, store, path.endswith("/example"))
    if path.startswith("/api/studio/sync/"):
        return sync_route(api, store, path.rsplit("/", 1)[1])
    if path.startswith("/api/studio/tune/"):
        return tune_route(api, store, path.rsplit("/", 1)[1])
    if path.startswith("/api/studio/depth/"):
        from .stereo_web import stereo_route

        return stereo_route(api, store, path.rsplit("/", 1)[1])
    raise ValueError("Unknown research mode")
