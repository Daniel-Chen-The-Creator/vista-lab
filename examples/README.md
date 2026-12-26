# Example data

- `clean-regression.json` contains the measured output of `python scripts/verify_clean.py`. The sequence is a software fixture.
- `annotations.csv` illustrates a zero-based annotation index. A hidden centre can be left empty. This illustrative file does not label the clean regression.
- [Synthetic hand data](../src/vista_lab/hand/data/) provides five fingers, two cycles per mode and 3,000 trace rows. Rebuild with `python scripts/generate_fixture.py`. The values are invented for parser and chart checks and are labelled `synthetic_fixture`. They do not come from physical hardware.
