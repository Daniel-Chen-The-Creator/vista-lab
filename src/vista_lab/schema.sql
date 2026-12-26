PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;
CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY,
    created_utc TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('recording','complete','interrupted')),
    source TEXT NOT NULL, input_id TEXT NOT NULL, scene TEXT NOT NULL, seed INTEGER,
    width INTEGER NOT NULL, height INTEGER NOT NULL, fps REAL NOT NULL,
    app_version TEXT NOT NULL, calibration_id TEXT,
    config_json TEXT NOT NULL, environment_json TEXT NOT NULL,
    frame_count INTEGER NOT NULL DEFAULT 0,
    error TEXT
);
CREATE INDEX IF NOT EXISTS run_groups ON runs(scene,status,created_utc DESC);
CREATE TABLE IF NOT EXISTS observations (
    run_id TEXT NOT NULL REFERENCES runs,
    frame_index INTEGER NOT NULL CHECK(frame_index>=0),
    t_ms REAL NOT NULL, dt_ms REAL NOT NULL, source_ms REAL, clock TEXT NOT NULL, issue TEXT,
    status TEXT NOT NULL,
    x_px REAL, y_px REAL, radius_px REAL, quality REAL, vx_px_s REAL, vy_px_s REAL,
    detection_ms REAL NOT NULL,
    CHECK((x_px IS NULL)=(y_px IS NULL)),
    CHECK((x_px IS NOT NULL)=(status IN ('observed','reacquired'))),
    PRIMARY KEY (run_id,frame_index),
    UNIQUE(run_id,t_ms)
);
CREATE TABLE IF NOT EXISTS estimates (
    run_id TEXT NOT NULL, frame_index INTEGER NOT NULL, algorithm TEXT NOT NULL,
    status TEXT NOT NULL, x_px REAL, y_px REAL, vx_px_s REAL, vy_px_s REAL, filter_ms REAL NOT NULL,
    PRIMARY KEY (run_id,frame_index,algorithm),
    CHECK((x_px IS NULL)=(y_px IS NULL)),
    FOREIGN KEY(run_id,frame_index) REFERENCES observations
);
CREATE TABLE IF NOT EXISTS predictions (
    run_id TEXT NOT NULL, frame_index INTEGER NOT NULL, algorithm TEXT NOT NULL,
    horizon_ms INTEGER NOT NULL, method TEXT NOT NULL, x_px REAL NOT NULL, y_px REAL NOT NULL,
    PRIMARY KEY (run_id,frame_index,algorithm,horizon_ms,method),
    FOREIGN KEY(run_id,frame_index,algorithm) REFERENCES estimates
);
CREATE TABLE IF NOT EXISTS annotations (
    run_id TEXT NOT NULL, frame_index INTEGER NOT NULL, x_px REAL, y_px REAL,
    visible INTEGER NOT NULL CHECK(visible IN (0,1)),
    CHECK((x_px IS NULL)=(y_px IS NULL)),
    CHECK(visible=0 OR x_px IS NOT NULL),
    PRIMARY KEY(run_id,frame_index),
    FOREIGN KEY(run_id,frame_index) REFERENCES observations
);
CREATE TABLE IF NOT EXISTS events (
    run_id TEXT NOT NULL, frame_index INTEGER NOT NULL, kind TEXT NOT NULL, payload_json TEXT NOT NULL,
    PRIMARY KEY(run_id,frame_index,kind),
    FOREIGN KEY(run_id,frame_index) REFERENCES observations
);
CREATE TABLE IF NOT EXISTS metrics (
    run_id TEXT NOT NULL REFERENCES runs,
    algorithm TEXT NOT NULL, name TEXT NOT NULL, value REAL, unit TEXT NOT NULL,
    n INTEGER NOT NULL CHECK(n>=0),
    PRIMARY KEY(run_id,algorithm,name)
);
CREATE INDEX IF NOT EXISTS metric_groups ON metrics(name,algorithm,run_id);

-- Hand data have their own time domain. There is deliberately no vision foreign key.
CREATE TABLE IF NOT EXISTS hand_batches (
    batch_id TEXT PRIMARY KEY, created_utc TEXT NOT NULL, source TEXT NOT NULL,
    summary_sha256 TEXT NOT NULL, traces_sha256 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS hand_summary (
    batch_id TEXT NOT NULL REFERENCES hand_batches,
    mode TEXT NOT NULL CHECK(mode IN ('M0','M1')), cycle INTEGER NOT NULL CHECK(cycle>=1),
    finger TEXT NOT NULL CHECK(finger IN ('thumb','index','middle','ring','pinky')),
    contact_confirm_ms INTEGER CHECK(contact_confirm_ms>=0),
    held_permille INTEGER NOT NULL CHECK(held_permille BETWEEN 0 AND 1000),
    peak_adc INTEGER NOT NULL CHECK(peak_adc>=0),
    mean_hold_adc REAL CHECK(mean_hold_adc>=0),
    CHECK(mode!='M0' OR contact_confirm_ms IS NULL),
    PRIMARY KEY(batch_id,mode,cycle,finger)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS hand_traces (
    batch_id TEXT NOT NULL, mode TEXT NOT NULL, cycle INTEGER NOT NULL,
    t_ms INTEGER NOT NULL CHECK(t_ms>=0), finger TEXT NOT NULL, state TEXT NOT NULL,
    command_permille INTEGER NOT NULL CHECK(command_permille BETWEEN 0 AND 1000),
    fsr_adc INTEGER NOT NULL CHECK(fsr_adc>=0), fault TEXT NOT NULL,
    PRIMARY KEY(batch_id,mode,cycle,finger,t_ms),
    FOREIGN KEY(batch_id,mode,cycle,finger) REFERENCES hand_summary
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS hand_cycles (
    batch_id TEXT NOT NULL REFERENCES hand_batches, mode TEXT NOT NULL, cycle INTEGER NOT NULL,
    start_ms INTEGER NOT NULL, end_ms INTEGER NOT NULL, samples INTEGER NOT NULL,
    PRIMARY KEY(batch_id,mode,cycle)
) WITHOUT ROWID;
CREATE VIEW IF NOT EXISTS hand_relative AS
    SELECT t.*, (t.t_ms-c.start_ms) AS local_ms
    FROM hand_traces AS t JOIN hand_cycles AS c USING(batch_id, mode, cycle);
PRAGMA user_version = 2;
