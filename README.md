# VISTA Lab

**Vision-based Intelligent Sensing, Tracking and Analysis**

[Research plan and experimental protocol (PDF)](output/pdf/VISTA-Lab-Research-Plan.pdf) · [Architecture](docs/architecture.md) · [Verification log](PROGRESS.md)

How much jitter does smoothing remove, and how far does an estimate lag after a turn? VISTA Lab is an AI-assisted, offline vision project for investigating this question using controlled image sequences. The application follows one coloured disc, compares three estimators and supports a validated planar mapping.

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

## Paired tracking experiments

[Tracking study (PDF)](output/pdf/VISTA-Lab-Tracking-Study.pdf) · [Association follow-up (PDF)](output/pdf/VISTA-Lab-Association-Study.pdf) · [Protocol and calibration](docs/experiment-methods.md) · [Results](examples/benchmark/)

```sh
python -m vista_lab benchmark --config configs/benchmark.json
python -m vista_lab association
python -m vista_lab calibrate --synthetic
```

The original protocol retains the crossing failure. New interactive runs use a motion-history rule evaluated on separate sequences. Both studies use synthetic images. The [calibration target](output/pdf/VISTA-Lab-Calibration-Target.pdf) is designed for printing at 100% scale.

## Offline simulation

[Standalone replay](examples/VISTA-Lab-Replay.html) · [Experiment report](output/pdf/VISTA-Lab-Experiment.pdf) · [Hand study](output/pdf/VISTA-Lab-Hand-Simulation.pdf) · [Hand interface](docs/hand-interface.md)

Download the HTML before opening it. The replay includes the complete synthetic demo, seekable failures and a separate hand simulation view. The following commands run an offline mock intent and validate the reference event stream.

```sh
python -m vista_lab hand-demo --mock
python -m vista_lab validate-events examples/hand-events.jsonl
python -m vista_lab hand-import --fixture
```
