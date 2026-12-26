# Experiment data dictionary

## Time and missing values

Frame indices start at zero. The source time origin is the first accepted timestamp, expressed in milliseconds. `source_ms` preserves the input value where finite. Synthetic input uses an exact frame clock. Video uses presentation time from OpenCV. Live capture uses a monotonic timestamp immediately after read. Invalid source time advances the timeline by one nominal frame and sets `clock=fps_fallback` plus a reason in `issue`. A source with missing FPS defaults to 30 Hz for this purpose. An ordinary forward skip retains its true elapsed interval.

`NULL` in SQLite, empty CSV fields and JSON `null` indicate unavailable values. Coordinates start at the top left. The x axis points right and the y axis points down. A missing centre is distinct from a measured zero. Time spent computing an output, the source clock and the user-controlled playback rate are separate quantities.

## Relational schema

See [schema.sql](../src/vista_lab/schema.sql) for keys, checks, foreign keys and indexes.

| Relation | Observation unit | Meaning |
| --- | --- | --- |
| runs | One recorded input pass | UUID, UTC creation, recording/complete/interrupted state, source kind, input digest, scene, seed, image shape, nominal FPS, calibration ID, exact JSON configuration, versions and environment |
| observations | Run and frame | Source time, actual elapsed interval, fallback reason, accepted raw centre in px, enclosing radius in px, measured velocity in px/s, geometric match quality and detection time in ms |
| estimates | Run, frame and algorithm | Position in px, velocity in px/s, state, additional estimator cost in ms |
| predictions | Run, origin frame, algorithm, horizon and method | Position forecast in px computed at the origin |
| annotations | Run and frame | Optional reference centre and visibility, only for scoring |
| events | Run, frame and kind | JSON payload for state transitions, clock repairs and simulation events |
| metrics | Run, algorithm and name | Numeric result, unit and sample count or denominator |

All alternatives share one observation row. A batch of up to 30 frames is committed in one transaction. A hard interruption can leave the last partial batch unsaved and the run marked recording. An ordinary interruption marks the run interrupted. Both statuses remain inspectable and are excluded from the complete-run SQL summary. Reanalysis creates a new UUID. Report regeneration recomputes metrics for the selected run only.

## Interchange

- `tracks.csv` contains one row per estimator and frame. Filter by `algorithm` before counting detections. `processing_ms` includes the detector and the selected estimator. Encoding, input decoding, display and SQL are outside the timed portion.
- `metrics.csv` retains full numeric precision and support counts. The PDF rounds for display. `coverage` is valid positions divided by all frames, including model-only positions. `visible_miss_rate` divides raw misses by labelled visible frames.
- `predictions.csv` preserves the origin and forecast horizon. Results outside a recording may still appear here, even though they have no evaluation target.
- `recovery.csv` records one row per labelled hidden-to-visible transition. An empty end frame means no valid detection before the next gap or the end. A value of zero milliseconds indicates recovery at the first visible frame.
- `events.jsonl` contains each recorded event with run ID, frame and source time. `config.json` contains the run metadata including detector parameters and environment.
- `replay.html` includes the synthetic images and numerical series for standalone use. For a local recording it contains only numerical trajectories. Neither raw video nor camera frames are embedded.
