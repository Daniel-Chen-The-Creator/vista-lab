# VISTA Lab

**Vision-based Intelligent Sensing, Tracking and Analysis**

[Installation & Run Guide (PDF)](output/pdf/VISTA-Lab-Installation-and-Run-Guide.pdf) · [Research plan](output/pdf/VISTA-Lab-Research-Plan.pdf) · [Research collection](output/pdf/VISTA-Lab-Research-Collection.pdf) · [Download the offline replay](https://github.com/Daniel-Chen-The-Creator/vista-lab/raw/refs/heads/main/examples/VISTA-Lab-Replay.html) · [中文快速上手](docs/quickstart-zh.md)

VISTA Lab tracks coloured markers, scores labelled recordings, compares motion estimators, aligns visual data with simulated hand traces and reconstructs depth from calibrated stereo pairs. The workbench runs locally with no camera, GPU, simulator or internet connection required after installation.

![The VISTA Lab workbench at frame 117 of the seed 42 experiment, with the virtual region and a 250 ms forecast.](docs/images/workbench.png)

## Research modes

**4.6.0** · [Field validation (English PDF)](output/pdf/VISTA-Lab-Field-Validation.pdf) · [Protocol and source data](docs/validation.md) · [Numerical results](examples/validation/) · [Stereo chessboard](output/pdf/VISTA-Lab-Stereo-Target.pdf)

The workbench now compares two annotations, scores interruptions in identity tracking, checks held-out time events, fits stereo cameras and rectifies raw recordings. The [4.5.0 report](output/pdf/VISTA-Lab-Outstanding-Work.pdf) preserves the earlier questions. On the new recordings the frozen preset produced zero hits within 5 px after the first frame. The motion model retained 46 of 68 real occlusions. KITTI depth error reached a median of 0.177 m with 83.3% coverage. These are scene-specific observations.

Install version 4.6.0 and select **Research modes** in the workbench. See the [step-by-step mode guide](docs/research-modes.md) for data formats, scoring rules, examples and reproducibility.

| Mode | Example command | English report |
| --- | --- | --- |
| Video annotation and evaluation | `python -m vista_lab review --example` | [Motion blur on two real recordings](output/pdf/VISTA-Lab-Video-Evaluation.pdf) |
| Multi-target tracking | `python -m vista_lab multi --example` | [Identity at a crossing](output/pdf/VISTA-Lab-Multi-Target.pdf) |
| Synchronized replay | `python -m vista_lab sync --example` | [Visual and simulation clocks](output/pdf/VISTA-Lab-Synchronized-Replay.pdf) |
| Automatic parameter search | `python -m vista_lab tune --example` | [Held-out comparison](output/pdf/VISTA-Lab-Parameter-Search.pdf) |
| Stereo depth and 3D tracking | `python -m vista_lab depth --example` | [Stereo reconstruction](output/pdf/VISTA-Lab-Stereo-Tracking.pdf) |

Additional checks cover [parameter transfer across videos](output/pdf/VISTA-Lab-Transfer-Check.pdf) and [stereo depth on a real scene](output/pdf/VISTA-Lab-Stereo-Validation.pdf).

## Start in a browser

For a demonstration with no installation, download [VISTA-Lab-Replay.html](examples/VISTA-Lab-Replay.html) and open the saved file in a browser. The file contains the synthetic frames, estimator data and a five-finger simulation fixture. It supports seeking, comparisons and a trajectory CSV download. Use the Python workbench below to record new experiments, import data and export PDF reports.

## Install the workbench

The [illustrated installation and run guide](output/pdf/VISTA-Lab-Installation-and-Run-Guide.pdf) covers the Mac setup step by step. Open page 2 for the stand-alone replay, page 3 for a new installation or page 14 for restart instructions and troubleshooting.

Use CPython 3.11. The supplied Mac wheels require macOS 13 or later. On macOS, open Terminal in the unpacked project directory. If using Git, first run `git clone https://github.com/Daniel-Chen-The-Creator/vista-lab.git` and `cd vista-lab`.

```sh
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip install -e .
python -m pip check
python -m vista_lab ui
```

Open the printed `http://127.0.0.1:8765` address if needed. The default source is synthetic. Press Ctrl-C in Terminal to stop. On subsequent launches, run `source .venv/bin/activate` and `python -m vista_lab ui`. Use `ui --port 8766 --no-browser` for a different local port. The service only listens on loopback.

**Verified environment.** Linux x86-64, CPython 3.11.18, NumPy 2.2.6, OpenCV 4.12.0.88, pandas 2.3.3, Matplotlib 3.10.8, ReportLab 4.4.9 and pytest 9.0.2. Both sets of 23 macOS wheels were downloaded, matched to CPython 3.11 and checked for file integrity. After installation, `python scripts/check_platform.py` checks the five studies, the PDF and CSV outputs and the loopback service without opening a camera. A [hosted Apple silicon Mac](https://github.com/Daniel-Chen-The-Creator/vista-lab/actions/runs/52134406755) running macOS 26.7.3 and CPython 3.11.9 installed from local wheels and passed the five examples, 173 application tests and 11 browser tests. Linux passed 187 tests including the external simulation reference. An Intel Mac, physical camera access and the intended rig still require local verification. See [offline installation and validation](docs/reproduction.md) for a wheel cache, optional browser checks and release tests.

## A first experiment

1. In **Live / Replay**, pause and drag to frame 74. No centre is detected. Kalman continues with a prediction. Frame 78 is the first reacquisition. Switch **Estimate** or **Prediction** to compare the trajectories and horizons.
2. In **Experiments**, compare common-frame errors with each method's coverage. Select a failure to return to that source frame. **PDF** saves the English report. **Export** includes full-precision CSVs, a figure, a configuration snapshot, events and the replay.
3. In **Hand simulation**, inspect a cycle, change fingers and select an underlined contact time. **View intent** returns to frame 99 in the visual recording. The hand recording uses a separate clock. To try **Import ZIP**, select the [synthetic hand archive](examples/VISTA-Lab-Synthetic-Hand.zip) without extracting it.
4. Choose **New run** for a synthetic scene, an explicitly selected local video or a live camera. Adjust colour thresholds and candidate ranking. The camera starts only on an explicit request. **Reset track** keeps the camera clock while clearing target history. **Stop camera** releases the device.

## Reproducible commands

```sh
python -m vista_lab demo --headless --seed 42
python -m vista_lab ui
python -m vista_lab benchmark --config configs/benchmark.json
python -m vista_lab report --run-id latest
python -m vista_lab hand-demo --mock
python -m pytest -q
```

Stop the interactive server before continuing in the same terminal. By default, each new run creates a unique ID in `results/vista.sqlite3`. The command `report` recomputes the selected run and writes its files to `results/runs/ID/`. After a benchmark, `latest` selects its final sequence. Use an explicit saved ID to select an earlier run. The benchmark itself creates a separate study PDF, checkpoint and four tables in `results/benchmarks/ID/`. Put `--home DIRECTORY` **before** the command or set `VISTA_HOME` to change the experiment directory.

| Task | Command after `python -m vista_lab` |
| --- | --- |
| Repeat the published demo | `repeat --config examples/demo/config.json` |
| Check missing observations and record structure | `audit --run-id latest` |
| Group complete runs by scene, algorithm and metric | `summary` |
| Run the development split | `benchmark --config configs/benchmark.json --split development` |
| Revisit the crossing problem on new seeds | `association` |
| Check an automatically detected marker board | `calibrate --synthetic` |
| Import video with optional manual labels | `analyze --video clip.mov --labels labels.csv` |
| Validate the published simulated intents | `validate-events examples/hand-events.jsonl` |
| Exercise the read-only simulation importer | `hand-import --fixture` |

To verify the [published numerical results](docs/reproduction.md), run the demo and benchmark above, then run `python -m vista_lab association` and `python scripts/check_results.py`. The check compares the scientific tables and simulated intent frames while excluding run IDs and machine-dependent timings.

For video use a real local file and its own [annotation format](examples/annotations.csv), or omit `--labels`. Unlabelled videos have no reference error. The colour detector is designed for a contrasting disc. It cannot establish general object identity, depth or grasp success.

## Measured results

The frozen test set contains **35 synthetic sequences and 5,285 frames**, comprising five seeds in each of seven scenes. Values are means over whole sequences. Jitter measures scatter about a stationary sequence mean. Reversal delay measures the shift in the time of peak horizontal position.

| Method | Stationary jitter (px) | Mean reversal delay (ms) | Turn RMSE on common frames (px) |
| --- | ---: | ---: | ---: |
| Raw detection | 2.49 | 0.0 | 2.53 |
| Exponential moving average | 1.03 | 40.0 | 13.10 |
| Constant-velocity Kalman | 1.57 | 13.3 | 1.99 |

Exponential smoothing reduced mean stationary jitter by 58.6% and had the largest reversal error. Kalman reduced jitter by 37.1%. In the primary crossing scene the detector sometimes followed the wrong disc. Those failures remain in the main study. A separate follow-up tested a motion-history ranking on 20 new sequences. Two terminal failures were corrected and 18 results were unchanged. The original protocol retains the last-displacement rule. New interactive runs default to the follow-up rule.

The independent clean regression detected all 150 centres with 0.407 px radial RMSE. Four withheld marker centres in a rendered planar test gave 0.0727 mm RMSE. Both are software checks. Real-world accuracy requires new data.

## Publications and evidence

| Document | Contents |
| --- | --- |
| [Installation & Run Guide · 16 pages](output/pdf/VISTA-Lab-Installation-and-Run-Guide.pdf) | Standalone manual for version 4.6.0 with linked contents, offline setup and worked examples |
| [Field validation · 9 pages](output/pdf/VISTA-Lab-Field-Validation.pdf) | Separate recordings, timing measurements, camera fit and independent laser depth |
| [Stereo chessboard](output/pdf/VISTA-Lab-Stereo-Target.pdf) | 9 by 6 inner corners, 20 mm nominal pitch and a 50 mm scale check |
| [Research collection · 31 pages](output/pdf/VISTA-Lab-Research-Collection.pdf) | Six bookmarked English documents |
| [Research plan](output/pdf/VISTA-Lab-Research-Plan.pdf) | Hypotheses, architecture and original experimental design |
| [Tracking study](output/pdf/VISTA-Lab-Tracking-Study.pdf) | Paired errors, uncertainty, recovery, prediction and failures, with [tables](examples/benchmark/) |
| [Association follow-up](output/pdf/VISTA-Lab-Association-Study.pdf) | Independent seed list and [individual paired results](examples/association.csv) |
| [Individual experiment](output/pdf/VISTA-Lab-Experiment.pdf) | The seed 42 replay with its [numerical exports](examples/demo/) |
| [Hand simulation](output/pdf/VISTA-Lab-Hand-Simulation.pdf) | State transitions, controlled negative cases and [simulator evidence](examples/hand-study.json) |
| [Demonstration and oral review](output/pdf/VISTA-Lab-Demonstration.pdf) | A 90-second English outline and five technical questions |
| [Calibration target](output/pdf/VISTA-Lab-Calibration-Target.pdf) | Separate US Letter landscape sheet with a 50 mm scale check |

## Engineering documentation

- [Architecture](docs/architecture.md) · [Experiment protocol and plane calibration](docs/experiment-methods.md) · [Data dictionary](docs/data-dictionary.md)
- [Hand interface](docs/hand-interface.md) · [Event schema](src/vista_lab/hand/event.schema.json) · [Future hardware work](docs/hardware-roadmap.md)
- [Examples](examples/) · [Configurations](configs/) · [Source](src/vista_lab/) · [Scripts](scripts/) · [Tests](tests/) · [Verification log](PROGRESS.md)

### Privacy and scope

The local video importer uses a temporary file. The workbench keeps up to the first 600 image previews of each of the two most recent browser imports in memory. Private video exports contain numerical tracks only. The live camera uses a bounded memory buffer with no recording. Keep original videos, local databases and personal metadata out of version control. Numerical tracks and configuration files may still be sensitive.

The mock adapter has no connection to hardware. Two public simulator CSVs and independent generated fixtures were examined. The separately named HandSim ZIP was unavailable. V5 is a [design document](docs/hardware-roadmap.md) only.

The implementation, tests and documents were developed with AI assistance. Before presenting the work, reproduce the checks yourself, explain the assumptions and disclose the assistance according to the applicable course policy. No physical trials are claimed. Bundled Liberation Sans is distributed under the [SIL Open Font License](src/vista_lab/fonts/OFL.txt).
