# VISTA Lab

**Vision-based Intelligent Sensing, Tracking and Analysis**

[Research plan and experimental protocol (PDF)](output/pdf/VISTA-Lab-Research-Plan.pdf) · [Architecture](docs/architecture.md) · [Verification log](PROGRESS.md)

How much jitter does smoothing remove, and how far does an estimate lag after a turn? VISTA Lab is an AI-assisted, offline vision project for investigating this question using controlled image sequences. The first milestone tracks a single coloured disc. Later milestones add paired comparisons, planar calibration and an offline hand interface.

## Run the tracking checkpoint

Use Python 3.11. Installation needs a package index or local wheels. The synthetic replay then runs without a camera, GPU or network.

```sh
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip install -e .
python -m vista_lab demo --headless --seed 42
python -m pytest -q
python scripts/verify_clean.py
```

Open the printed replay path in a browser. The clean regression detected all 150 centres with 0.407 px radial RMSE. This measures a generated sequence only.

## Repository

| Directory | Contents |
| --- | --- |
| [configs](configs/) | Benchmark design, split and model settings |
| [docs](docs/) | Software architecture and [future hardware work](docs/hardware-roadmap.md) |
| [examples](examples/) | Annotation format and regression evidence |
| [output/pdf](output/pdf/) | English academic publications |
| [scripts](scripts/) | Rebuild the plan, regression and simulation fixture |
| [src/vista_lab](src/vista_lab/) | Library, command line, web assets and synthetic hand data |
| [tests](tests/) | Automated checks |

To regenerate the plan, run `python scripts/build_plan.py`. The PDF embeds fonts for offline viewing. Bundled Liberation Sans is distributed under the [SIL Open Font License](src/vista_lab/fonts/OFL.txt).

## V2 workbench

Run `python -m vista_lab ui` for an English interface bound to the local computer. Open the printed 127.0.0.1 address if necessary. Use **New run** to select synthetic data, an explicitly chosen local video, or an in-memory camera view. Use **Experiments** to compare coverage and paired error, then inspect a failure by source frame. The hand view includes a small synthetic input. **PDF** saves an English academic report. **Export** saves a ZIP including tables, a chart, the PDF and a standalone HTML replay.

```sh
python -m vista_lab report --run-id latest
python -m vista_lab audit --run-id latest
python -m vista_lab summary
python -m vista_lab analyze --video example.mov --labels examples/annotations.csv
```

Supply your own clip and matching labels for the final command, or omit `--labels` to work without reference positions. See the [data dictionary](docs/data-dictionary.md) for units and missing values.
