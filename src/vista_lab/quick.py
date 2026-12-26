"""Smallest reproducible experiment, independent of a server or camera."""

from __future__ import annotations

import base64
import csv
import json
from pathlib import Path

import cv2

from .engine import Processor
from .synthetic import Sequence, Synthetic


def picture(image, width: int = 480) -> str:
    if image.shape[1] > width:
        height = round(image.shape[0] * width / image.shape[1])
        image = cv2.resize(image, (width, height), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 79])
    if not ok:
        raise ValueError("Preview encoding failed")
    return "data:image/jpeg;base64," + base64.b64encode(buf).decode("ascii")


def quick(out: Path, seed: int) -> Path:
    spec = Sequence(seed=seed)
    stream = Synthetic(spec)
    processor = Processor("synthetic", spec.fps)
    out.mkdir(parents=True, exist_ok=False)
    rows = []
    with (out / "observations.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "frame_index",
                "t_ms",
                "status",
                "x_px",
                "y_px",
                "radius_px",
                "quality",
                "vx_px_s",
                "vy_px_s",
            ]
        )
        for frame, time in stream.frames():
            obs = processor.step(frame, time).observation
            d = obs.detection
            writer.writerow(
                [obs.stamp.index, time, obs.status]
                + ([d.x, d.y, d.radius, d.quality, d.vx, d.vy] if d else [None] * 6)
            )
            if d:
                cv2.circle(frame, (round(d.x), round(d.y)), round(d.radius) + 5, (211, 230, 85), 2)
            rows.append([picture(frame), obs.status, round(time)])
    report = out / "replay.html"
    report.write_text(
        """<!doctype html><meta charset="utf-8"><title>VISTA Lab · Optical replay</title>
<style>body{max-width:640px;margin:5vh auto;background:#101620;color:#dde7f0;font:16px system-ui}
img,input{width:100%;accent-color:turquoise} button{padding:10px}</style>
<h1>VISTA Lab</h1><p>Single-colour detection · synthetic pixels · raw</p>
<img id="img" alt="Annotated frame"><input id="seek" type="range" min="0" value="0" aria-label="Frame">
<button id="play">Play</button> <output id="status"></output>
<script>const rows="""
        + json.dumps(rows)
        + """;
const el=id=>document.getElementById(id), seek=el('seek');
seek.max=rows.length-1;let timer;
function draw(){let [src,state,t]=rows[+seek.value];el('img').src=src;
el('status').textContent='Frame '+seek.value+' · '+t+' ms · '+state;}
function pause(){clearInterval(timer);timer=null;el('play').textContent='Play'}
el('play').onclick=()=>{if(timer)return pause();if(seek.value===seek.max)seek.value=0;
el('play').textContent='Pause';timer=setInterval(()=>{seek.stepUp();draw();
if(seek.value===seek.max)pause()},1000/30)};
seek.oninput=()=>{pause();draw()};draw();</script>""",
        encoding="utf-8",
    )
    return report
