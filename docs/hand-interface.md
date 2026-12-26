# Offline hand interface

This application records a simulated intention to grasp. There is no serial transport, physical command, firmware component or actuator connection. Vision and the simulator remain separate projects.

## Try the complete loop

```sh
python -m vista_lab hand-demo --mock
python -m vista_lab validate-events examples/hand-events.jsonl
python -m vista_lab hand-import --fixture
python -m vista_lab ui
```

The first command saves a fresh synthetic vision run and prints the path of its `hand-events.jsonl`. Pass that path to `validate-events` to check a new recording. The second command validates the [published example](../examples/hand-events.jsonl). The fixture is always available in the user interface. Importing it also creates an inspectable local SQLite batch.

Use **Hand simulation** to choose a dataset, cycle and finger. The two curves compare commands and ADC counts on the relative simulator time axis. The table shows all five fingers at the selected time. A blank marker indicates no value at that instant. Underlined M1 contact times jump to the nearest sample. The visual event buttons switch back to the vision recording. There is no time mapping or nearest-neighbour join between these independent sources.

## Contract

Each UTF-8 line holds exactly one object using [schema vista.hand/1.0](../src/vista_lab/hand/event.schema.json). The separate general `events.jsonl` also includes tracker and input-clock diagnostics. Only `hand-events.jsonl` follows the dedicated hand schema.

| Fields | Meaning |
| --- | --- |
| `schema_version`, `run_id`, `frame_index` | Contract version, immutable experiment identifier and consecutive zero-based index |
| `timestamp_ms`, `received_ms`, `clock_source`, `clock_issue` | Source-relative capture time, reception time in that same domain, clock identifier and any fallback reason |
| `coordinate_frame`, `units`, `calibration_id` | Image coordinates in px or a validated plane in mm, with a matching calibration when required |
| `target_id`, `observation_status`, `estimate_status` | Single target identity, detector availability and causal estimator state |
| `raw_position`, `position`, `velocity` | Observed centre, Kalman position and velocity as two-component arrays. Velocity units are position units per second. Missing values are null. |
| `forecast_horizon_ms`, `forecast` | Extrapolation interval and forecast point if available. These are diagnostic only. |
| `zone`, `stable_count` | Complete simulation settings and current eligible streak |
| `zone_state`, `reason`, `kind` | Resulting state, decision reason and either `zone_state` or `mock_intent` |

The validator rejects unknown or duplicate fields, nonfinite values, broken frame sequences, mixed run identifiers and changes to a run's configuration. It replays the decision rule and checks every output field. It cannot prove the origin or completeness of the last frame in an arbitrary log. Verify the expected frame count against the run and retain provenance separately.

The default demo supplies the synthetic source time as arrival time. It simulates zero transport delay. To exercise another clock, instantiate a separate `MockHandAdapter` and provide receipt timestamps in the same experiment-relative timebase. `--clock video_pts` or `--clock monotonic` selects that expectation for independent logs. Synthetic timing cannot establish physical control latency.

## State machine

The default [configuration](../configs/zone.json) defines a closed rectangle with top-left (380, 170), width 130 and height 160 px on a 640 × 480 image. Change it in **New run → Virtual zone and mock intent** or use `hand-demo --mock --zone configs/zone.json`. All thresholds are demonstration parameters.

1. Reject wrong clocks, out-of-order timestamps, stale readings, unmatched coordinates or target IDs, missing measurements and prediction-only updates. A rejected frame clears the entry count and cannot release a latch.
2. A valid visit needs both observed and estimated centres inside. A disagreement at the boundary resets the streak. Speeds and the displacement between successive eligible estimates must be at most 180 px/s. A gap over 100 ms or a skipped frame interrupts accumulation.
3. Emit one `mock_intent` on the fifth consecutive eligible frame. A sample older than 80 ms cannot contribute.
4. Wait 800 ms. After that period both measured and estimated centres must be observed outside before the next visit can qualify. Staying inside cannot produce a second intent.

The default run enters at frame 95, triggers at frame 99, finishes cooldown at 123 and rearms at 136. The seven prediction-only frames during occlusion are blocked. The badge always reflects the recorded Kalman decision even if the user inspects a different display estimator. Changing replay speed or seeking does not emit new events.

For plane measurements, supply a validated `Calibration` object to both `Reading.from_estimate` and the adapter after checking image size and setup ID. The projection rejects unsupported pixels. For a millimetre log, pass the matching `--calibration FILE` to the validator. A synthetic run without valid calibration cannot qualify for a millimetre zone.

## Read-only imports

```sh
python -m vista_lab hand-import --input /path/to/HandSim-Codex-v1.zip
python -m vista_lab hand-import --input /path/to/HandSim --reference
```

The optional `--reference` switch verifies only the expected full counts. Use **Import ZIP** in the local interface for a ZIP up to 64 MiB. The reader processes only `summary.csv` and `traces.csv` together in `evidence/reference/` or `results/simulation/`, in that order of preference. A ZIP may have a single enclosing folder. Each summary is limited to 4 MiB and the traces file to 64 MiB after decompression. Members are read in memory. Other files are never extracted or executed.

The importer accepts UTF-8 CSV with a header, named columns in any order and extra fields. Each cycle must have summaries and sampling series for thumb, index, middle, ring and pinky. The supported modes are M0 fixed closure and M1 per-finger contact stopping. M2 is outside this interface. Retain empty M0 confirmations as SQL NULL. Supplied contact times are relative to the cycle. A missing M1 confirmation stays missing.

- Summary columns are `source,mode,cycle,finger,contact_confirm_ms,held_permille,peak_adc,mean_hold_adc`.
- Required trace columns are `source,mode,cycle,t_ms,finger,state,command_permille,fsr_adc,fault`.
- The batch ID is derived from the two raw file digests. Byte-identical data in a folder and a ZIP share a batch. Reimport returns `imported=false`. New bytes create a separate batch. Failed imports roll back completely.
- The trace key is `(batch_id, mode, cycle, finger, t_ms)`. Time continues across cycles and can restart for each mode. The `hand_relative` view subtracts the minimum time of each batch, mode and cycle. Joining on time alone would duplicate unrelated samples.

```sql
SELECT mode, cycle, finger, t_ms, local_ms, command_permille, fsr_adc
FROM hand_relative
WHERE batch_id = ? AND cycle = ? AND finger = ?
ORDER BY mode, local_ms;
```

## Evidence and limits

The [five-page report](../output/pdf/VISTA-Lab-Hand-Simulation.pdf) covers an independently generated `synthetic_fixture` and the two [public simulation CSVs at the cited revision](https://github.com/Daniel-Chen-The-Creator/Tendon-Driven-Robotic-Hand-Research/tree/7017d211d0d2bdf8836d970b3ce58befe26ffeff/results/simulation). Public aggregate values and SHA-256 digests are in [hand-study.json](../examples/hand-study.json). The separately named archive was unavailable. ZIP mechanics were tested using local fixtures. The public CSVs yielded 200 summaries and 130,000 samples with 20 cycles per mode.

`python scripts/build_hand_study.py` rechecks the included fixture and vision log and uses archived public aggregates. To recompute all aggregates, add `--reference /path/to/HandSim` using the pinned public CSV pair. The study script checks both file digests. The general importer accepts other valid v1 datasets.

The reported command is a fraction of simulated travel in parts per thousand. ADC values are simulated counts. No measured force, retention, slip, object pose or grasp success follows from either a count or a HOLD flag. See the [future hardware roadmap](hardware-roadmap.md).
