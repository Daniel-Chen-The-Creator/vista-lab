# Research modes

Install the [local workbench](../README.md#install-the-workbench) from the current source tree. Run `python -m vista_lab ui` and select **Research modes**. With the default port the address is `http://127.0.0.1:8765/research`. Each view has a working offline example. The stand-alone 4.0 HTML replay is a separate, frozen demonstration.

A completed study has its own directory in `results/research/<study_id>/`. **Study files** lists previous runs. Download an individual PDF or the full ZIP. Each ZIP includes the study manifest, numerical tables, and a two-page English report. The manifest records parameters, source identifiers, package versions and summary metrics. Repeating an analysis creates a new study. Use `python -m vista_lab --home my-data ...` to isolate a project. Protect this directory like other research data.

Browser imports stay on loopback. Use trusted local recordings. The browser accepts up to 128 MiB per file and 3,600 frames per preview with a 128 MiB compressed preview budget. A bounded cache holds temporary JPEG previews in memory. Recent previews may expire, especially across tabs. Reopen a video to reload its imagery. Temporary input files are released after decoding. Numeric results, annotations, hashes and run metadata persist locally. No input videos or identifying filenames are included in research downloads. No mode sends hand commands.

## 1. Video annotation and evaluation

1. Open **Video labels**. Pick **Use practice labels** and **Score labels** to check the installation. The synthetic 120-frame clip contains nine hidden frames and four further low-saturation frames. The 5 px test counts a missing position as a failure.
2. Expand **Colour and shape** before **Open video**. The orange disc profile is the default. OpenCV hue runs from 0 to 179, including wraparound. The motion blur profile replaces the circularity test with contour elongation, solidity and occupancy checks. Reopen the recording to apply changed parameters.
3. Pause and click a centre or enter its coordinates in original image pixels. Pixel (0, 0) is at the upper left. Use the arrow keys, timeline or frame field to navigate. **H** marks a hidden target. **Remove** returns it to unlabelled. **Undo** restores the previous revision in memory. For independent scoring, keep **Show detector centre** off during annotation.
4. **Save draft** stores the labels in SQLite under a SHA-256 digest of the video. A second tab cannot silently replace a newer draft. Export your CSV before reopening a conflict. CSV import replaces the current list and can be undone. Omit frames you have not reviewed. Example UTF-8 input with zero-based indices follows.

```csv
frame_index,x_px,y_px,visible
0,60,180,1
40,,,0
```

5. Choose a radius and **Score labels**. Inspect the worst raw detections by frame. Coverage and hit rate divide by visible labels. RMSE and P95 use available errors for each method. Paired RMSE uses common frames. A hidden response is counted separately. N/A marks an empty denominator. **Export ZIP** includes `labels.csv`, `scores.csv` and `errors.csv`. Scoring reads a fixed run and never fits the labels.
6. To repeat with the command line, use the same detector, labels and tolerance.

```sh
python -m vista_lab review --example
python -m vista_lab review --video clip.mp4 --labels labels.csv --threshold 5
python -m vista_lab review --video clip.mp4 --labels labels.csv --detector configs/blur-ball.json
```

### Reproduce the field study

Read the [two-clip study](../output/pdf/VISTA-Lab-Video-Evaluation.pdf) and [aggregate results](../examples/research/video-evaluation.json). The colour setting was developed on ball1. Its failure on ball2 constrains the scope of the result. Neither sequence is a blind generalisation estimate.

Obtain the [VOT2016 manifest](https://data.votchallenge.net/vot2016/main/description.json) under the dataset's terms and save it as `vot2016-main.json`. For ball1 and ball2 resolve `channels.color.url` and `annotations.url` relative to the manifest. Save each pair as `ball1-frames.zip` and `ball1-anno16.zip`, substituting ball2 for the second pair. Keep the four archives and the manifest together outside the repository. The script verifies the dataset checksums, decodes native frames, scores the mean of each polygon's four corners and writes aggregate data only. The motion blur configuration is available in [configs/blur-ball.json](../configs/blur-ball.json).

```sh
python scripts/build_field_study.py --source /path/to/vot2016
python scripts/build_field_study.py
```

The second command rebuilds the PDF offline from the checked-in aggregate results.
