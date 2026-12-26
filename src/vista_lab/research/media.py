"""Ephemeral frame transport. Source files never become part of a study bundle."""

from __future__ import annotations

import threading
from collections import OrderedDict

import cv2

from ..model import Image

MAX_BYTES = 128 * 1024 * 1024
MAX_FRAMES = 3600


class Preview:
    """A bounded JPEG stream for editing. The detector always sees the full source."""

    def __init__(self):
        self.frames = []
        self.size = 0

    def append(self, frame: Image):
        h, w = frame.shape[:2]
        scale = min(1.0, 960 / w, 640 / h)
        if scale < 1:
            frame = cv2.resize(
                frame,
                (max(1, round(w * scale)), max(1, round(h * scale))),
                interpolation=cv2.INTER_AREA,
            )
        ok, jpg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 88])
        if not ok:
            raise ValueError("Cannot encode the frame preview")
        self.size += jpg.size
        if len(self.frames) >= MAX_FRAMES or self.size > MAX_BYTES:
            raise ValueError("Preview budget exceeded. Trim the clip or use the command line.")
        self.frames.append(jpg.tobytes())


class Memory:
    """Share a global memory budget across tabs. Expiry never changes stored results."""

    def __init__(self):
        self.videos = OrderedDict()
        self.lock = threading.Lock()

    def put(self, key, preview):
        with self.lock:
            self.videos[key] = preview
            while len(self.videos) > 5 or sum(p.size for p in self.videos.values()) > 2 * MAX_BYTES:
                self.videos.popitem(last=False)

    def frame(self, key, i):
        with self.lock:
            video = self.videos.get(key)
            if video is None or i >= len(video.frames):
                raise ValueError("Preview expired. Reopen the source to restore the frames.")
            self.videos.move_to_end(key)
            return video.frames[i]

    def contains(self, key, length):
        with self.lock:
            return key in self.videos and len(self.videos[key].frames) == length
