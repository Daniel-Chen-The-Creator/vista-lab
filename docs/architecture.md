# System architecture

Recorded runs share one processing path. Labels are joined after estimation. Replay reads immutable samples and never sends a simulated intent again.

```mermaid
flowchart LR
  subgraph Input
    A[Synthetic renderer] --> I[Pixels and source time]
    B[Local video] --> I
    C[Explicit live camera] --> I
  end
  subgraph Causal
    I --> T[Source clock and repairs]
    T --> D[HSV, shape and motion gate]
    D --> E[Raw, EMA and Kalman]
    E --> P[Hold and velocity forecasts]
    E --> Z[Virtual zone]
    D --> Z
    Z --> M[Mock intent or status]
  end
  subgraph Evidence
    G[Reference centres and visibility] --> S[(SQLite)]
    D --> S
    E --> S
    P --> S
    M --> S
    S --> Q[Scoring]
    Q --> O[Paired study and PDF]
    S --> R[Replay, CSV and JSONL]
    K[Validated plane calibration] --> R
  end
  H[HandSim CSV pair] --> V[(Separate simulator tables)]
  V --> U[Cycle comparison]
  U --> W[Local workbench]
  R --> W
  E --> L[Transient live view]
  L --> W
```

Only recordings write vision observations to SQLite. Live camera frames and estimates go to the transient view. Synthetic demos enable the virtual zone. The camera has no route to an actuator. The simulator has no temporal join with the vision runs.

## Components

| Responsibility | Implementation | Boundary |
| --- | --- | --- |
| Images and time | [synthetic.py](../src/vista_lab/synthetic.py), [sources.py](../src/vista_lab/sources.py), [clock.py](../src/vista_lab/clock.py) | Pixel arrays and timestamps enter the processor. Label callbacks are held by the recorder. |
| Detection and estimation | [engine.py](../src/vista_lab/engine.py), [detect.py](../src/vista_lab/detect.py), [filters.py](../src/vista_lab/filters.py) | Each source owns fresh state. All alternatives share one causal measurement. |
| Recording and persistence | [run.py](../src/vista_lab/run.py), [db.py](../src/vista_lab/db.py), [schema.sql](../src/vista_lab/schema.sql) | Append frame batches in transactions. Load a consistent snapshot. A new pass receives a new ID. |
| Evaluation | [scoring.py](../src/vista_lab/scoring.py), [benchmark.py](../src/vista_lab/benchmark.py), [association.py](../src/vista_lab/association.py) | Only the scorer can inspect future references. Paired differences are formed within a sequence. |
| Plane mapping | [board.py](../src/vista_lab/board.py), [calibration.py](../src/vista_lab/calibration.py) | Fit and check markers have separate IDs. Map supported image points only after validation. |
| Offline integration | [hand](../src/vista_lab/hand/) | Validate an event stream or import a pair of CSVs into separate tables. No simulator code executes. |
| Interaction | [server.py](../src/vista_lab/server.py), [web](../src/vista_lab/web/), [live.py](../src/vista_lab/live.py), [replay.py](../src/vista_lab/replay.py) | Loopback server with origin and host checks. Inline assets make the replay portable. Live images and recent video previews have bounded memory retention. |
| Reporting | [exports.py](../src/vista_lab/exports.py), [report.py](../src/vista_lab/report.py), [study.py](../src/vista_lab/study.py), [publication.py](../src/vista_lab/publication.py) | Full-precision tables feed the numerical record. Academic PDFs round values for reading and embed fonts. |

## Time domains

- Source time controls integration, prediction horizons, recovery and the demonstration gate. Timestamps use ms and velocities use seconds. A clock repair is preserved in the record.
- Wall-clock cost measures the detector and each estimator separately. A benchmark worker uses one OpenCV thread. Machine load affects timing.
- Playback time determines which saved frame the viewer displays. A seek changes neither estimator state nor the database.
- Simulator clocks restart by mode. Subtract each mode and cycle origin for the relative plots.

## Failure and recovery

A clean interruption commits a valid partial chunk when possible. A hard termination may lose the in-flight chunk. The SQL summary excludes incomplete runs. The benchmark checkpoint is replaced after each completed sequence. A resume verifies identity, configuration, order, database integrity and scores before publication. See the [data dictionary](data-dictionary.md) and [reproduction guide](reproduction.md).
