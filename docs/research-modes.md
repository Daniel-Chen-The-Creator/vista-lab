# Research modes

Install the [local workbench](../README.md#install-the-workbench) from the current source tree. Run `python -m vista_lab ui` and select **Research modes**. With the default port the address is `http://127.0.0.1:8765/research`. Each view has a working offline example. The stand-alone 4.0 HTML replay is a separate, frozen demonstration.

A completed study has its own directory in `results/research/<study_id>/`. **Study files** lists previous runs. Download an individual PDF or the full ZIP. Each ZIP includes the study manifest, numerical tables, and an English report. The manifest records parameters, source identifiers, package versions and summary metrics. Repeating an analysis creates a new study. Use `python -m vista_lab --home my-data ...` to isolate a project. Protect this directory like other research data.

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

### Compare annotations and initialisation

For a second read, hide overlays and have a different reviewer annotate an independent copy of the clip. Use separate data directories so that no draft is shared. In the first review, select **Compare second CSV** and load the other file. Jump to disputed frames, save the comparison before any adjudication and document the final decision. Agreement describes the two readers. It cannot establish the correctness of either reader. A separate CLI tracker accepts a starting rectangle in original pixels as left, top, width and height. Its initial frame is omitted from scoring.

```sh
python -m vista_lab review --video clip.mp4 --labels labels.csv --second-labels second.csv
python -m vista_lab review --video clip.mp4 --labels labels.csv --box 38 158 44 44
```

The [validation protocol](validation.md) covers independent labels, occlusion flags, clock checkpoints, camera fitting and reference measurements.

### Reproduce the field study

Read the [two-clip study](../output/pdf/VISTA-Lab-Video-Evaluation.pdf) and [aggregate results](../examples/research/video-evaluation.json). The colour setting was developed on ball1. Its failure on ball2 constrains the scope of the result. Neither sequence is a blind generalisation estimate.

Obtain the [VOT2016 manifest](https://data.votchallenge.net/vot2016/main/description.json) under the dataset's terms and save it as `vot2016-main.json`. For ball1 and ball2 resolve `channels.color.url` and `annotations.url` relative to the manifest. Save each pair as `ball1-frames.zip` and `ball1-anno16.zip`, substituting ball2 for the second pair. Keep the four archives and the manifest together outside the repository. The script verifies the dataset checksums, decodes native frames, scores the mean of each polygon's four corners and writes aggregate data only. The motion blur configuration is available in [configs/blur-ball.json](../configs/blur-ball.json).

```sh
python scripts/build_field_study.py --source /path/to/vot2016
python scripts/build_field_study.py
```

The second command rebuilds the PDF offline from the checked-in aggregate results.

## 2. Multi-target tracking

1. Open **Multi-target**. Play through frame 64 of **Crossing example**. Select a track or click its time bar. Use **Next interruption** to examine a missing measurement. Solid rings use current observations. Dashed rings and dotted trails mark extrapolations. Toggle **Predictions** to hide them.
2. For your own recording, select **Colour and shape** and configure one colour band shared by the targets. Use **Open video**. Adjust the maximum simultaneous IDs (1 to 32), maximum gap (0 to 5,000 ms) and detector settings, then choose **Run again**. The local input remains in the browser while the page is open. A colour component tracker works best with distinct markers against a contrasting background.
3. For independent evaluation, expand **Scoring with labels**, select a CSV and run again. Include **all** markers in every reviewed frame. Give each physical marker one stable positive integer ID throughout. Omit unreviewed frames. The optional reference is consumed only after both trackers finish.

```csv
frame_index,target_id,x_px,y_px,visible
0,1,64,91,1
0,2,576,149,1
0,3,74,265,1
26,1,168,103,1
26,2,472,137,1
26,3,,,0
```

4. **Tracks CSV** stores frame, ID, time, state, centre, radius, velocity and elapsed time since measurement. Each frame assigns a component to at most one active ID. Motion fits velocity to eight measured samples and uses a global assignment with speed and size gates, plus dummy matches for gaps. A track that expires cannot reclaim its ID. **Last centre** omits velocity from predicted positions. Capacity drops and unresolved components are counted separately. All rows remain in the ZIP even when the display limits the time bars to 80 IDs.
5. The evaluator maximises the number of one-to-one centre matches within the selected radius and then minimises distance. The next match to a different ID is a switch, including after a gap. MOTA is one minus the sum of misses, extra detections and switches divided by visible target count. IDF1 globally maps identities to maximise gated matches and divides twice that count by total labels plus observations. Above 256 gated identities on either side, the full-sequence optimization is omitted and IDF1 displays N/A. Prediction-only positions never count as observations.

```sh
python -m vista_lab multi --example
python -m vista_lab multi --video markers.mp4 --max-tracks 8 --coast-ms 300
python -m vista_lab multi --video markers.mp4 --labels targets.csv --radius 10
python scripts/build_mode_reports.py --mode multi
```

The [crossing study](../output/pdf/VISTA-Lab-Multi-Target.pdf) tests three rendered markers over 129 frames. Two indistinguishable discs overlap exactly at frame 64. **Reversal** exchanges the reference identities after the collision. Both physical histories generate the same frames. This counterfactual shows why identity metrics depend on the assumed motion. A trajectory crossing alone cannot establish which object emerged on each side. See the [reference values](../examples/research/multi/results.json).

## 3. Synchronized replay

1. In **Sync replay**, start with the 210-frame demonstration. Its first simulated intent at frame 99 (3,300 ms) maps to cycle time zero. The M1 fixture has 150 samples per finger at 20 ms intervals. The default 17 ms gate matches all five fingers on 90 video frames. At frame 98 the cycle has not begun. Use **First match** and **Go to anchor** to check both boundaries.
2. Pause, step or scrub. The left canvas shows the original trajectory. The five bars show simulated commands in parts per thousand. Switch the graph to **Sensor (ADC)** or **Residual (ms)**. Click a point on the graph or a linked contact frame. Inspect the signed offset in the table. An unreported contact has no linked frame. A first HOLD is listed separately. Sensor counts have no calibrated force units.
3. Open **Change sources or mapping**. Select a completed visual recording or use **Add video** for an orange marker. To adjust the detector first, open the video in **Video labels**, then refresh the source list. Expired or unavailable images fall back to a numerical trajectory. Imported recordings and the synthetic fixture keep distinct identifiers. Reopen the source to restore imagery.
4. Select a batch or **Import HandSim ZIP**. Only the permitted summary and trace CSV pair is read. Select M0 or M1, then a cycle. A cycle's local zero is its first timestamp within the chosen batch and mode. The source timestamp stays in the alignment CSV. Each finger has its own ordered sample series.
5. Choose an anchor frame, its local hand time (the offset), a rate and a tolerance. An empty frame selects the first simulated intent or frame zero. With visual time `v` in milliseconds, cycle time is `offset + (v - anchor_time) * rate`. **Derive rate from a second pair** fits the slope using a later frame and its cycle time. The two anchors must advance both clocks. Click **Apply mapping** to save a separate analysis. No event is sent to any hardware.
6. Only times inside a finger's measured interval can match. Among samples within tolerance the nearest wins, with earlier samples preferred on ties. Consecutive frames may select the same sample. The signed residual is sample time minus mapped time. For contact rows it is mapped frame time minus the reported contact time. Timing gaps describe a chosen alignment between independent sources. They cannot establish physical delay or grasp success.
7. Export the ZIP. `vision.csv` contains both timelines, `alignment.csv` contains each frame and finger pair with an explicit match status, `sample_usage.csv` counts the frames assigned to each recorded sample, and `fingers.csv` and `contacts.csv` provide summaries.

```sh
python -m vista_lab sync --example
python -m vista_lab sync --example --mode M0 --cycle 2 --anchor 50 --offset-ms 200
python -m vista_lab sync --example --anchor 99 --second-frame 159 --second-ms 2500
python -m vista_lab sync --run latest --hand examples/VISTA-Lab-Synthetic-Hand.zip --mode M1
python -m vista_lab sync --video clip.mp4 --anchor 0 --tolerance-ms 12
python scripts/build_mode_reports.py --mode sync
```

See the [synchronization study](../output/pdf/VISTA-Lab-Synchronized-Replay.pdf) and [example contact offsets](../examples/research/sync/contacts.csv). The bundled fixture is synthetic. Its source and cycle times are independent of the larger optional HandSim reference.

## 4. Automatic parameter search

1. Choose **Auto-tune**. The bundled benchmark uses five development clips and fifteen separate test clips. Each split includes a turn, brightness change, distractor, short occlusion and small stationary target. The bundled default starts at seed 4100. The grid is exhaustive and deterministic.
2. For local data, prepare independently recorded clips. Use **Video labels** to export one UTF-8 CSV per clip. Keep the detector overlay off and mark at least five visible positions in each file. Add hidden labels to assess false detections. Select **Two local videos**, supply both video and CSV pairs, and record the chosen error cap and Kalman share before running. Use the CLI to give more than one pair per split.
3. Press **Run parameter search**. The program rejects duplicate input digests and identical decoded streams. The development stage estimates a circular mean hue from small patches around visible labels. It tests two fixed profiles and, with reliable hue, four adaptive proposals. Each profile is crossed with three EMA time constants and nine combinations of Kalman measurement and acceleration noise. The original settings are candidate 1.
4. Selection uses only development recordings. Define `E` as mean pixel distance capped at `C` pixels over all visible labels. Missing positions incur the cap. Each recording has loss `0.2 E_raw + 0.8 ((1 - w) E_EMA + w E_Kalman) + 0.25 C F`, where `F` is the fraction of hidden labels producing raw detections, or zero if there are no hidden labels. The defaults are `C = 25` and `w = 0.75`. Minimise the equal-weight average across recordings. The fixed grid order breaks ties.
5. **Development ranking** is filterable by detector profile. **Held-out comparison** evaluates only the frozen winner and the original defaults. Negative relative gain means regression. Coverage counts available positions, including inaccurate positions. Inspect independent errors and coverage together. Reusing the same test recording to steer repeated searches weakens the evidence. Gather a fresh test set after changing the protocol.
6. **Preset JSON** includes detector and filter parameters. Click **Apply to a new demo** or **Analyze another video** and open the new run. **Load preset JSON** selects an earlier configuration for a new run. The original runs and current comparison stay intact. The full ZIP adds detector-only and filter-only JSON, the ranked grid, profile definitions, paired frame errors and per-clip metrics. On the command line use `--preset` for complete settings or `--detector` for only the detector.

```sh
python -m vista_lab tune --example
python -m vista_lab tune --development dev.mp4 dev.csv --held-out test.mp4 test.csv
python -m vista_lab demo --headless --preset examples/research/tune/preset.json
python -m vista_lab analyze --video clip.mp4 --preset examples/research/tune/preset.json
python -m vista_lab review --video clip.mp4 --labels labels.csv --preset examples/research/tune/preset.json
python scripts/build_mode_reports.py --mode tune
python scripts/build_transfer_check.py
```

Read the [parameter study](../output/pdf/VISTA-Lab-Parameter-Search.pdf), [transfer check](../output/pdf/VISTA-Lab-Transfer-Check.pdf) and [full ranking](../examples/research/tune/ranking.csv). In the synthetic comparison, three small stationary targets account for 71.9% of the total reduction. The 74.7% relative reduction in clipped loss is specific to these conditions. In a separate exploratory VOT2016 analysis, the two configurations both reach the 25 px cap on ball2. After obtaining the archives as described in section 1, reproduce the transfer metrics with `python scripts/build_transfer_check.py --source /path/to/vot2016`. The colour profiles in that search were learned from ball1 and differ from the manually specified field-study profile.

## 5. Stereo 3D

1. Select **Stereo 3D** and **Moving marker**. Drag the 3D path or use the arrow keys. Jump to a rejection to inspect its two views. Five right observations are missing and three fail the row check. The remaining 113 of 121 observations enter the depth error calculation.
2. In **Measure a corresponding point**, click the same feature in each image or enter original pixel coordinates. Add an independent known depth in millimetres if available. Press **Measure** to save a separate study. **Textured planes** provides a dense example. Click its map to inspect a pixel. Black areas have no accepted match.
3. Select **Use local data** and choose images, synchronised videos or a CSV. Supply the left view first. **Load camera JSON** accepts a [rectified rig](../configs/stereo-example.json) for corrected views or a `rectification.json` file for raw views. Generate both with the [stereo calibration procedure](validation.md#stereo-calibration-and-reference-depth). Marker images and videos accept an optional independent depth CSV. Confirm the geometry and press **Reconstruct local data**.
4. Image pairs must match the calibrated size. Video pairs must also have equal frame counts and corresponding timestamps. The default 5 ms skew limit checks file timestamps only. The sparse detector expects a unique marker. A CSV needs increasing `frame_index,left_x_px,left_y_px,right_x_px,right_y_px` with optional `time_ms` and `reference_z_mm`. Coordinates start at the upper left.
5. The left camera defines the origin. X increases right, Y down and Z forward. Corrected disparity adds the right minus left principal column to the left minus right pixel column. Z equals horizontal focal length in pixels times baseline in mm divided by corrected disparity. The centre noise estimate omits calibration error. Rejected rows have no depth.
6. Dense matching supports one rectified image pair. Use a search span divisible by 16 in matching-grid pixels. Half and quarter grids expand back to the original image size. The NPZ archive contains `disparity_px`, `z_mm` and `valid`. Unmatched values are undefined. PLY and CSV contain at most 14,000 sampled points.

```sh
python -m vista_lab depth --example
python -m vista_lab depth --texture
python -m vista_lab depth --images left.png right.png --rig rig.json --dense
python -m vista_lab depth --videos left.avi right.avi --rig rig.json
python -m vista_lab depth --points centres.csv --rig rig.json
```

Read the [marker study](../output/pdf/VISTA-Lab-Stereo-Tracking.pdf) and [real scene validation](../output/pdf/VISTA-Lab-Stereo-Validation.pdf). To replicate the real comparison, obtain `im0.png`, `im1.png`, `disp0.pfm` and `calib.txt` from [Middlebury 2014 Adirondack](https://vision.middlebury.edu/stereo/data/scenes2014/datasets/Adirondack-perfect/) and run `python scripts/build_stereo_check.py --source /path/to/Adirondack-perfect`. The [archived results](../examples/research/depth/adirondack.json) include file digests, reference coverage and errors on the shared pixel set.
## Validation tools for video labels

Use **Compare second CSV** in Video labels after marking the first set. Use the same clip and zero-based frame numbers for both reviews. The second file stays separate. Shared hidden labels count for visibility agreement. Only jointly visible frames have a position distance. The first twelve conflicts are clickable. The full review queue and both sets of labels are in the ZIP. Record any adjudication in a new CSV. A second read by software cannot substitute for independent human annotation.

```sh
python -m vista_lab review --video clip.mp4 --labels first.csv --second-labels second.csv
python -m vista_lab review --video clip.mp4 --labels first.csv --box 38 158 44 44
```

The second command initialises a correlation tracker from the first frame. Replace the example box with left, top, width and height in source pixels. Include a contrasting boundary and keep each side at least eight pixels. The box is the only supplied location. Frame zero is excluded. The output includes estimated centres and correlation values even when a later frame has no label. This local tracker can drift during large motions or scale changes. A high correlation alone does not identify an object.
