# VISTA Lab
Vision-based Intelligent Sensing, Tracking and Analysis

An AI-assisted, offline computer-vision project. Starting checkpoint for VISTA-DEV-001.
Use Python 3.11 in a fresh virtual environment.

```sh
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip install -e .
python -m pytest -q
python -c "from pathlib import Path; from vista_lab.quick import quick; quick(Path('results/demo'),42)"
```

Open results/demo/replay.html for the synthetic replay. No camera, network or hand is required after installation.
