# Example data

- `clean-regression.json` contains the measured output of `python scripts/verify_clean.py`. The sequence is a software fixture.
- `annotations.csv` illustrates a zero-based annotation index. A hidden centre can be left empty. This illustrative file does not label the clean regression.
- [Synthetic hand data](../src/vista_lab/hand/data/) provides five fingers, two cycles per mode and 3,000 trace rows. Choose the [example ZIP](VISTA-Lab-Synthetic-Hand.zip) in **Hand simulation → Import ZIP** on the local server, or run `python -m vista_lab hand-import --input examples/VISTA-Lab-Synthetic-Hand.zip`. Rebuild the CSVs and ZIP with `python scripts/generate_fixture.py`. The values are invented for parser and chart checks and are labelled `synthetic_fixture`. They do not come from physical hardware.

## Reproducible runs

[Replay](VISTA-Lab-Replay.html) is self-contained. Download it before opening. It contains synthetic images, compact numerical tracks and an independent fixture. The [demo](demo/) directory supplies its full precision data. Run `python -m vista_lab repeat --config examples/demo/config.json` to perform a new analysis. The [hand event stream](hand-events.jsonl) belongs to that demo. The included [simulation study data](hand-study.json) contain simulated aggregates and provenance only.

[Benchmark tables](benchmark/) accompany the primary study. [Association results](association.csv) are a separate post-hoc comparison. The [board image](board.png) and [synthetic calibration](synthetic-calibration.json) belong together. [Manual points](control-points.json) define a different illustrative plane. Never apply either of these mappings to a real camera.
