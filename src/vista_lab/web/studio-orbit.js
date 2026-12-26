"use strict";
function Orbit(canvas) {
  const ctx = canvas.getContext("2d");
  let yaw = -0.53,
    pitch = 0.26,
    zoom = 1,
    drag,
    points = [],
    centre = [0, 0, 0],
    span = 200,
    focus = null,
    path = false,
    scheduled;
  function set(data, trace = false) {
    path = trace;
    focus = null;
    points = data.map((r) =>
      r.z_mm == null ? null : [r.x_mm, r.y_mm, r.z_mm],
    );
    const valid = points.filter(Boolean);
    if (valid.length) {
      const min = [0, 1, 2].map((j) => Math.min(...valid.map((p) => p[j]))),
        max = [0, 1, 2].map((j) => Math.max(...valid.map((p) => p[j])));
      centre = min.map((v, i) => (max[i] + v) / 2);
      span = Math.max(20, ...min.map((v, i) => max[i] - v));
    }
    draw();
  }
  function draw() {
    const rect = canvas.getBoundingClientRect(),
      w = rect.width,
      h = rect.height;
    if (!w || !h) return;
    const ratio = Math.min(window.devicePixelRatio || 1, 2);
    if (
      canvas.width !== Math.round(w * ratio) ||
      canvas.height !== Math.round(h * ratio)
    ) {
      canvas.width = Math.round(w * ratio);
      canvas.height = Math.round(h * ratio);
    }
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    ctx.fillStyle = "#0b1928";
    ctx.fillRect(0, 0, w, h);
    const cy = Math.cos(yaw),
      sy = Math.sin(yaw),
      cp = Math.cos(pitch),
      sp = Math.sin(pitch);
    const rotate = ([x, y, z]) => [
      cy * x + sy * z,
      cp * y - sp * (-sy * x + cy * z),
      sp * y + cp * (-sy * x + cy * z),
    ];
    function project(p) {
      const [a, b, z] = rotate(p.map((v, i) => v - centre[i]));
      const k = (zoom * 0.73 * Math.min(w, h)) / span;
      return [w * 0.5 + a * k, h * 0.49 + b * k, z];
    }
    function line(a, b, ink, weight = 1) {
      ctx.strokeStyle = ink;
      ctx.lineWidth = weight;
      ctx.beginPath();
      ctx.moveTo(a[0], a[1]);
      ctx.lineTo(b[0], b[1]);
      ctx.stroke();
    }
    function dot(p, r, c) {
      ctx.beginPath();
      ctx.fillStyle = c;
      ctx.arc(p[0], p[1], r, 0, Math.PI * 2);
      ctx.fill();
    }
    const tick = span / 10;
    const plane = (x, z) =>
      project([
        centre[0] + x * tick,
        centre[1] + span * 0.5,
        centre[2] + z * tick,
      ]);
    for (let j = -5; j <= 5; j++) {
      line(plane(j, -5), plane(j, 5), "#20384c");
      line(plane(-5, j), plane(5, j), "#20384c");
    }
    if (!points.some(Boolean)) {
      ctx.fillStyle = "#cee7ff";
      ctx.font = "13px system-ui";
      ctx.textAlign = "center";
      ctx.fillText("No accepted points", w / 2, h / 2);
      return;
    }
    if (path) {
      let prev;
      for (let j = 0; j < points.length; j++) {
        if (!points[j]) {
          prev = null;
          continue;
        }
        const cur = project(points[j]);
        if (prev) line(prev, cur, j <= focus ? "#73d9ff" : "#4d718f", 2.1);
        if (j % 6 === 0 || !prev) dot(cur, 2.5, "#c7ebff");
        prev = cur;
      }
    } else {
      const cloud = points.filter(Boolean).map((p) => [...project(p), p[2]]);
      cloud.sort((a, b) => b[2] - a[2]);
      const lo = Math.min(...cloud.map((p) => p[3])),
        hi = Math.max(...cloud.map((p) => p[3]));
      const ramp = Array.from(
        { length: 128 },
        (_, j) =>
          "rgb(" +
          Math.round(19 + j * 1.73) +
          "," +
          Math.round(121 + j * 0.98) +
          ",255)",
      );
      for (const [x, y, , z] of cloud) {
        const t = (z - lo) / Math.max(1e-7, hi - lo);
        ctx.fillStyle = ramp[Math.round(127 * t)];
        ctx.fillRect(x - 1.05, y - 1.05, 2.1, 2.1);
      }
    }
    const picked = typeof focus === "number" ? points[focus] : focus;
    if (picked) {
      const p = project(picked);
      dot(p, 7.5, "#071829");
      dot(p, 5.5, "#ffd886");
      const guide = project([picked[0], centre[1] + span * 0.5, picked[2]]);
      ctx.setLineDash([3, 4]);
      line(p, guide, "#ffd886");
      ctx.setLineDash([]);
    }
    const origin = [42, h - 47];
    ctx.font = "bold 10px system-ui";
    ctx.textAlign = "center";
    for (const [axis, label, color] of [
      [[1, 0, 0], "X", "#ffbb85"],
      [[0, 1, 0], "Y", "#9be7bc"],
      [[0, 0, 1], "Z", "#7bbcfc"],
    ]) {
      const [a, b] = rotate(axis);
      line(origin, [origin[0] + a * 24, origin[1] + b * 24], color, 2);
      ctx.fillStyle = color;
      ctx.fillText(label, origin[0] + a * 33, origin[1] + b * 33 + 3);
    }
    ctx.font = "11px system-ui";
    ctx.textAlign = "right";
    ctx.fillStyle = "#b9d4e7";
    ctx.fillText(
      "Grid step " + Number(tick.toPrecision(4)) + " mm",
      w - 12,
      h - 13,
    );
  }
  function requestDraw() {
    if (!scheduled)
      scheduled = requestAnimationFrame(() => {
        scheduled = null;
        draw();
      });
  }
  canvas.onpointerdown = (e) => {
    drag = [e.clientX, e.clientY, yaw, pitch];
    canvas.setPointerCapture(e.pointerId);
  };
  canvas.onpointermove = (e) => {
    if (!drag) return;
    yaw = drag[2] + (e.clientX - drag[0]) * 0.01;
    pitch = Math.max(
      -1.57,
      Math.min(1.57, drag[3] + (e.clientY - drag[1]) * 0.01),
    );
    requestDraw();
  };
  canvas.onlostpointercapture =
    canvas.onpointerup =
    canvas.onpointercancel =
      () => {
        drag = null;
      };
  canvas.onkeydown = (e) => {
    const dir = {
      ArrowUp: [0, -0.1],
      ArrowDown: [0, 0.1],
      ArrowLeft: [-0.1, 0],
      ArrowRight: [0.1, 0],
    }[e.key];
    if (dir) {
      yaw += dir[0];
      pitch += dir[1];
      requestDraw();
      e.preventDefault();
    }
  };
  new ResizeObserver(requestDraw).observe(canvas);
  return {
    set,
    draw,
    highlight(point) {
      focus = point;
      requestDraw();
    },
    scale(v) {
      zoom = v;
      requestDraw();
    },
    view(a, b) {
      yaw = a;
      pitch = b;
      requestDraw();
    },
  };
}
