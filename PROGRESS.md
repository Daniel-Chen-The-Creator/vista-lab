# VISTA-DEV-001 • Engineering log

## Intake and environment · 2026-12-26 UTC

- Read the complete 5,248-character v1.0 task brief (SHA-256 e707b39d5e953f3cc337bec809d7b5cb6a474a119d0fccc20f109a426ff0d008). Its milestone labels are independent of the brief version. Empty general workspace, no applicable parent AGENTS.md or existing VISTA checkout. Created a local vista-lab directory with no commits or remote.
- Before the attachment arrived, located a public five-finger simulator copy for possible integration. Scope corrected on reading the brief. Use only results/simulation/{summary,traces}.csv as external read-only data, no execution of simulator code, firmware changes, remote writes or device access. The named HandSim ZIP is absent. Also build independent synthetic_fixture inputs.
- Initial Python 3.12 virtual environment moved outside project. Installed CPython 3.11 with uv for the requested primary environment. Ran `uv python install 3.11 --no-bin`, `uv venv --python 3.11 .venv`, `source .venv/bin/activate`, `uv pip install -e '.[test,dev]'` and verified imports of OpenCV, pandas, NumPy, Matplotlib, pytest.
- New files so far include pyproject.toml, .gitignore, src/vista_lab/__init__.py, README.md, PROGRESS.md. Next, close the image-to-log-to-replay loop.

## V1 · Single-target tracking

- Passed 10 tests. Clean constant motion, radius 15 px at 640 x 480 over 150 frames had 150/150 detections and 0.40735 px radial RMSE. File decode tested using a generated MJPEG clip. Camera rejection and release tested using a fake capture only. No device access requested. First loop produced 210 rows plus a scrub-enabled inline replay.
- Early failure: a touching dot enlarged the enclosing circle and caused three false misses. Added a circular-core test with a distance transform and area/support checks. The first pytest run also caught six blank frames in a requested seven-frame occlusion. Replaced fractional endpoints with exact indices. Final replay has no raw points at 71-77, reacquisition at 78. Estimate-only holds end at 350 ms.
- Environment Chrome policy blocked direct file:// navigation. First HTML bytes were loaded into an offline Playwright page, play/pause and seek to 74/78 worked. Browser UI checks will also use loopback and a repeatable test runner.
- Changed src/vista_lab/{clock,detect,engine,model,quick,sources,synthetic}.py, tests/test_tracking.py, requirements.txt and pyproject.toml. Ran `python -c "from pathlib import Path; from vista_lab.quick import quick; quick(Path('results/first-loop-v1'),42)"`, `python -m pytest -q tests/test_tracking.py`, `ruff format src tests`, `ruff check src tests`, `uv pip compile pyproject.toml --extra test -o requirements.txt --no-emit-package vista-lab`.
- Subsequent direct user instructions authorize GitHub updates and require English academic PDFs in black, white and light blue. Keep interactive HTML for offline playback. GitHub denied creation of a separate private repository via gh (HTTP 403). No writes made to unrelated repositories. Preserve local commits while waiting for an authorized target.
- Next: transactional SQLite, replay workbench, exports and recomputable scores.

**Repository checkpoint.** The user created an empty public vista-lab repository and explicitly requested public updates. Verified main is empty and push access is available. Use a GitHub noreply address and label the AI-assisted commits. Added cli.py and __main__.py, reran the tests and exercised `python -m vista_lab demo --headless --seed 42`.

## Public research plan · priority publication

- Confirmed the V1 local and remote commits match. The user requested publication of the project directories and English research plan before work resumes on V2.
- Added configs/benchmark.json, examples/{annotations.csv,clean-regression.json}, src/vista_lab/{publication.py,fonts,hand/data,web/mark.svg}, scripts/{verify_clean,generate_fixture,build_plan}.py, docs/{architecture,hardware-roadmap}.md and output/pdf/VISTA-Lab-Research-Plan.pdf.
- Ran `python scripts/verify_clean.py`, `python scripts/generate_fixture.py`, `python scripts/build_plan.py`, `pdfinfo`, `pdffonts`, `pdftotext -layout`, `pdftoppm -scale-to 820 -png`, `ruff check src scripts tests` and `python -m pytest -q`. Review of the first render caught substituted glyphs with irregular spacing. Embedded licensed fonts and inspected all nine newly rendered pages. Synthetic hand fixture has 20 summary rows and 3,000 samples.
- The plan states hypotheses and the measurement protocol. Only the initial clean regression is presented as an observed vision result. Next: V2.

## V2 · Experiment workbench

- Added src/vista_lab/{db,schema.sql,run,scoring,annotations,exports,publication,report,server,live,replay,cli,quick}, web/{index.html,style.css,charts.js,app.js}, hand/fixture.py, tests/test_{store,ui}.py and docs/data-dictionary.md. The service binds only to loopback. The quick entry point now shares the full pipeline. The simulator view uses the independent fixture pending V4 validation.
- Ran `python -m vista_lab --home results/validation demo --headless --seed 42`, `audit`, `report --run-id latest`, `repeat --config results/validation/runs/41db7f482011476cbeeef3e150eff551/config.json` and `ui --no-browser --port 8793` with the same home. 210 frames, seven missing observations, no duplicate times, missing indices or partial estimate rows. Two independent runs gave identical 420 non-ID, non-runtime track rows. Forced a decode failure after 39 frames and verified prefix recovery. SQL metrics were recomputed and compared against CSV and PDF values.
- Inspected Chromium renders at 1366 x 768, 1440 x 900, 1280 x 720 and 390 x 844. Fixed clipped experiment labels and legend borders. Our first Playwright polling expression failed under the content security policy. Switched to locator assertions without weakening the policy. Tests exercised pause, real pointer drag, step, restart, switching experiments, reviewing failures, CSV ZIP and PDF downloads, offline HTML with networking disabled, two-cycle M0/M1 playback and explicit camera start/stop using a fake device.
- `ruff check src scripts tests`, `ruff format --check src scripts tests`, Node syntax checks and `python -m pytest -q` passed (28 tests). No real camera, macOS, or hardware run. Next: implement three causal estimators, synthetic planar validation and a frozen paired benchmark.
