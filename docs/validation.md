# Field validation protocol

## Locked comparisons, 27 December 2026

The following decisions precede scoring the new evaluation sequences. These are exploratory case studies. Repeated samples within a sequence do not count as independent experiments. Input images, recordings and original annotation archives stay outside Git. Numerical summaries and digests identify each replication. The primary outcomes include negative results.

1. **Single target.** Use the 4.5.0 preset selected on VOT2016 ball1 and archived in `examples/research/tune/transfer.json`. Keep the original detector, estimator grid, 25 px cap and 0.75 Kalman share. Compare unchanged defaults with this preset on VOT2019 ball3 and VOT2016 sphere, plus VOT2016 dinosaur as an out-of-domain control. Use every annotated frame. Report the per-clip difference in capped loss and raw coverage. Evaluate a separate user-initialised template tracker if available. For that comparison provide a box at frame zero only, omit that frame from every method and compare 5 px hits with misses in the denominator. Separate this supervised initialisation from transfer without a box. Take a second set of point readings from raw views at twelve evenly spaced indices per ball clip without detector overlays or reference coordinates. Describe the reviewer and the label definition.
2. **Multiple targets.** Use MOTChallenge 3D-ZeF20 raw paired-view videos and the separate labels archive. Develop the pixel detector on sequences 01 and 02 only. Hold out 03 and 04 in full. Use one view consistently, with the native preview resolution, and compare the standard motion tracker with its last-centre control on the same detections. Score all annotated boxes by centre using a 30 px gate on the half-size view. Also count identity retention across contiguous occlusion flags on the same target. Require observations on each side, record missing boundaries separately and never infer identity from a prediction.
3. **Independent clocks.** Use KITTI 2011-09-26 drive 0001, synchronised left camera and laser scan timestamps. Fit only the first and last paired events and check every interior timestamp. Report signed errors, absolute median, P95 and maximum. Perform a separate offline hand-cycle check with independent event rows. Simulated values cannot measure physical actuation delay.
4. **Depth.** Use the same drive's rectified monochrome stereo pairs, supplied projection matrices, Velodyne scans and tracklets. Compute full-resolution symmetric SGBM with search [0, 128), 5 px blocks and 1 px consistency. Project positive in-frame laser points into the left image, retaining the nearest return per pixel. Compare depth for all returns and separately inside the labelled 3D boxes, including the tram trajectory. Report coverage and signed and absolute errors by range and frame, including large errors. Camera and laser measurements are independent modalities with different sampling times. Also fit the OpenCV stereo chessboard images on pairs 01 to 09, reserving 11 to 14 to assess rectification and relative scale in board units.
5. **Platform.** Run the packaged workbench, example analyses, offline report generation and automated tests. Report the actual OS and architecture. A hosted Mac test, if available, covers software only. Camera opening is opt-in and must be checked on the intended device.

These criteria define the evaluation procedure. There is no universal pass threshold for these external data. Keep the original experiment results available for comparison.
## Reproduction

Use a local data directory outside Git. The [manifest](../configs/field-sources.json) lists public source URLs, file names, digests and sizes. Observe each dataset's terms. The application and unit tests remain offline. To retrieve missing source files for the complete research replication on a networked computer, run `python scripts/field_sources.py --source ../field-data --download`. For files obtained separately, omit `--download` to verify all inputs. Existing files are checked and never replaced. The scripts below use only local files.

```sh
python scripts/validate_tracking.py --source ../field-data
```

The single-target benchmark uses the centre of each published quadrilateral, treating every annotated frame as evaluable. The optional tracker receives only its first bounding rectangle. All other positions enter scoring after the trajectory is fixed. The [second readings](../examples/validation/second-readings.json) were made by an AI reviewer from unmarked source frames with a coordinate grid. All disagreements are retained, including the 35.2 px difference at ball3 frame 31. They describe the two centre definitions and reviewer uncertainty. The published quadrilaterals remain the scoring reference.
## Occlusion study

```sh
python scripts/validate_occlusion.py --source ../field-data --development
python scripts/validate_occlusion.py --source ../field-data
```

The benchmark uses the raw MP4 previews from [MOTChallenge 3D-ZeF20](https://motchallenge.net/data/3D-ZeF20/) and its separate training labels. The top camera is the right half of the preview. A fixed tank crop from (315, 28) to (1030, 700), end exclusive, removes reflected borders. Detections are restored to the 1352 x 760 top view. Each reference is the midpoint of an annotated top-view box, divided by two for the preview. Overlapping boxes remain in the detection denominator. The 30 px radius is in preview pixels. This is a 2D diagnostic. It does not reproduce the benchmark's 3D leaderboard.

Development included a comparison of four saturation and area choices and two gap lifetimes on all of 02 and the first 1,600 frames of 01. A 1,350 ms lifetime improved some IDF1 values but increased identity switches. The fixed 400 ms lifetime, minimum saturation 40 and 130 square pixel area threshold were kept. Both trackers use identical observations. Test labels are read after tracking. In **Multi-target**, choose **Elongated object** for this shape and add the optional `occluded` flag to a label CSV. Mark a partial overlap as `visible=1,occluded=1` when its centre is known. Hidden rows also count as interruptions.

Each consecutive run of occlusion flags for a target is one episode. The measured matches on the two adjacent clear frames determine identity retention. The tool separates changed IDs, unavailable measurements and unlabelled boundaries. No predicted-only position earns retention. See `interruptions.csv` in each applicable study ZIP.
## Timing checks

```sh
python scripts/validate_clock.py --source ../field-data
python -m vista_lab sync --example --mode M1 --cycle 1 --anchor 99 --second-frame 186 --second-ms 2900 --checkpoints examples/validation/synthetic-events.csv
```

In **Sync replay**, select **Change sources or mapping**, set the example anchors above, select **Independent event CSV** and apply the mapping. Provide `frame_index,mode,cycle,finger,cycle_ms`. Use absolute zero-based video indices and local milliseconds in the selected cycle. Never reuse an anchor frame. Use distinct observations in increasing time for each finger. An event on a repaired timestamp is rejected. The CSV cannot establish whether two events were independently observed. Preserve the original signals and state how the labels were obtained.

The sample pairs five fixture confirmations with constructed video frame indices. It illustrates rounding at 30 fps. Only the KITTI comparison uses recorded sensor timestamps. Its first and last events are fitted after subtracting the first timestamp from each sensor series. All 106 interior events are evaluated exactly once. The signed error is predicted local time minus recorded local time. Scan times refer to the scan timestamp. Individual laser points have different exposure times. None of these quantities measures hand actuation latency.
