# Reproduction and offline installation

The [standalone installation and run guide](../output/pdf/VISTA-Lab-Installation-and-Run-Guide.pdf) covers 4.6.0 on macOS. See page 12 for expected results, page 13 for the offline procedure and pages 15 to 16 for the five modes and the Mac checks.

## Installation with local wheels

Use a networked machine with the **same operating system, architecture and CPython 3.11** as the target to prepare the wheels. Use the unpacked project root as the working directory. Store downloaded packages outside the repository.

```sh
python3.11 -m pip download --only-binary=:all: --dest ../vista-wheels -r requirements.txt "setuptools>=75" wheel
```

Copy the source folder and `vista-wheels` to the offline computer as sibling directories. From the source directory, run the following commands in a new terminal.

```sh
python3.11 -m venv .venv
source .venv/bin/activate
export PIP_NO_INDEX=1
export PIP_FIND_LINKS="$(python -c 'from pathlib import Path; print(Path("../vista-wheels").resolve().as_uri())')"
python -m pip install -r requirements.txt
python -m pip install -e .
python -m pip check
python -m vista_lab demo --headless --seed 42
python -m pytest -q -rs
```

On a networked machine, a fresh terminal restores normal pip behaviour. Runtime dependencies are fixed in [pyproject.toml](../pyproject.toml). The [requirements file](../requirements.txt) includes exact transitive versions and the base tests. The virtual environment is intentionally excluded from distribution.

## Native checks and prepared Mac caches

Use CPython 3.11 on macOS 13 or later. Check the running interpreter with `python3.11 -c "import platform; print(platform.machine())"`. The supplied caches target native `arm64` and `x86_64` separately. Keep `vista-wheels` and `vista-lab` side by side. Verify the prepared download from inside the source directory with `python3.11 scripts/verify_mac_cache.py` before installing. The [pinned hashes](../configs/macos-wheels.json) cover all dependencies plus setuptools 84.2.1 and wheel 0.48.0. A fresh download of a compatible distribution can have different filenames. Only use the exact inventory for the prepared caches.

After installation, run `python scripts/check_platform.py --output results/check.json`. This writes a new JSON record with OS, architecture, CPython, OpenCV and workbench versions, the five temporary example studies and loopback status. It does not open a camera. Use a new output name for each repeat. To check access on your own machine, close other camera applications and deliberately run `python scripts/check_platform.py --camera-index 0 --output results/camera-check.json` using the appropriate index. One frame is read into memory before release. Record the camera model separately.

The [first completed Mac run](https://github.com/Daniel-Chen-The-Creator/vista-lab/actions/runs/52132840724) covered package installation and non-browser tests on macOS 26.7.3. [Recorded checks](../examples/validation/platforms.json) include architecture and CPython versions. The [second completed run](https://github.com/Daniel-Chen-The-Creator/vista-lab/actions/runs/52134406755) verified the 23-wheel cache, installed with package indexes disabled and passed 173 application tests plus 11 browser tests. The [hosted workflow](../.github/workflows/macos-check.yml) installs the browser test tooling separately. The hardware and the target browser require their own checks. The [field protocol](validation.md) describes separate public-data runs and the limits of their evidence. Rebuilding the English field report from its checked-in numerical records needs no video downloads.

## Verification sequence

```sh
python scripts/verify_clean.py
python -m vista_lab demo --headless --seed 42
python -m vista_lab audit
python -m vista_lab report --run-id latest
python -m vista_lab repeat --config examples/demo/config.json
python -m vista_lab benchmark --config configs/benchmark.json
python -m vista_lab association
python -m vista_lab calibrate --synthetic
python -m vista_lab hand-demo --mock
python -m vista_lab hand-import --fixture
python -m vista_lab validate-events examples/hand-events.jsonl
python -m vista_lab summary
```

The acceptance check requires at least 99% coverage and at most 2 px RMSE over 150 clean frames. The published result is 150/150 and 0.40735 px. For the default demo expect 210 frames, seven missing detections, zero time repairs and one simulated intent. The main study should contain 35 complete runs, 105 algorithm rows and 5,285 source frames. The crossing follow-up contains 20 different test sequences.

Use `python scripts/check_results.py` after the commands above to compare the most recent matching exports against published data. IDs, local environment and processing times vary. The script reports deviations rather than editing any evidence. Across CPU architectures and OpenCV builds, differences in numerical kernels may affect the last digits or a contour decision. Review the affected sequences if results diverge.

A benchmark ID appears before the first case. To recover a checkpoint, use `python -m vista_lab benchmark --config configs/benchmark.json --resume ID`. Keep its database, benchmark directory, protocol and split together. The published manifest identifies rows in the original run. A fresh installation generates its own run IDs and does not need the original database.

## Optional development checks

Base tests use generated images and videos. A browser and full public simulator reference are optional. To include Chromium, install the development dependencies and a supported browser on a connected machine once. If a system browser is available, set `VISTA_CHROMIUM` to its executable or use the system Chromium search path.

```sh
python -m pip install -e '.[test,dev]'
python -m playwright install chromium
python -m pytest -q -m browser
python -m pytest -q --cov=vista_lab --cov-report=term-missing
ruff format --check src tests scripts
ruff check src tests scripts
```

To include the full external regression, set `VISTA_HANDSIM` to the directory or ZIP with the [specified simulation CSVs](hand-interface.md). The public data are synthetic. The archive reader is independently tested using generated ZIPs. The tests never request a real camera. A fake camera verifies explicit consent, idle release, reset and stop conditions.

## Rebuild the documents

The following commands rebuild the original plan, installation manual, presentation guide, printable target and hand study. The hand script reads the pinned public aggregates by default. It needs the cited pair of public CSVs only when the optional `--reference` argument is supplied.

```sh
python scripts/build_plan.py
python scripts/build_install_guide.py
python scripts/build_stereo_target.py
python scripts/build_field_validation.py
python scripts/build_demo_guide.py
python scripts/build_hand_study.py
python -m vista_lab calibrate --print-board output/pdf/VISTA-Lab-Calibration-Target.pdf
python scripts/collect_reports.py
```

The collection script binds the current six source documents with bookmarks and retains their page numbering. The installation manual and the printable calibration target remain separate downloads. The benchmark, association and individual reports are created with the numerical outputs of their respective commands. New runs write into unique local result directories so that the published experimental record is preserved.

## Interpretation

The benchmark is a controlled simulation with five test seeds per scene. The follow-up was motivated by an observed identity switch and uses separate seeds. The [protocol](experiment-methods.md) defines sample selection, time matching and uncertainty. Real videos need independently labelled positions for error claims. The [hardware roadmap](hardware-roadmap.md) describes additional evidence and authorization needed for physical work.
