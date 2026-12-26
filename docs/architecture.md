# System architecture

The dependency direction keeps truth outside the tracking process. Replay reads recorded outputs and never reuses the state of a running detector.

```mermaid
flowchart LR
   I[Synthetic pixels / video / explicit camera] --> T[Source clock]
   T --> D[HSV and motion gate]
   D --> A[Raw centre]
   D --> B[Exponential smoothing]
   D --> C[Kalman estimate]
   A --> S[(SQLite)]
   B --> S
   C --> S
   G[Reference labels] --> E[Scoring]
   S --> E
   E --> P[Offline PDF and CSV]
   S --> R[Local replay]
   C --> Z[Virtual zone]
   Z --> M[Mock intent JSONL]
   H[HandSim CSV] --> V[Read-only comparison]
   V --> R
```

The input timeline uses milliseconds. Velocities are in pixels per second. A validated planar mapping may also express position in millimetres. The observation stream is shared across alternatives. Check the engineering log for the verified implementation status of each milestone.
