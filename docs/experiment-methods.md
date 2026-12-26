# Evaluation protocol

## Experimental unit

The primary [protocol](../configs/benchmark.json) was committed before the test benchmark. The development split contains seeds 3, 11 and 29. The test split contains seeds 101, 211, 307, 401 and 503. Each seed defines one entire sequence per scene. Reuse across scenes can correlate results. All three methods see the same accepted detections in a sequence. They cannot obtain positions, visibility or future images from the renderer. Ground truth enters the recorder after the processing step. A prefix-invariance test changes the latter part of a stream and compares earlier outputs.

The seven scenes are constant motion, a reversal, varying brightness, short and long occlusion, a crossing with a similar distractor and a stationary disc. Each contains 151 frames at 30 Hz and 640 × 480 px. The radius is 18 px. The latent centre defines the scoring reference, including while hidden. Independent normal offsets with standard deviation 1.7 px per axis perturb the rendered position before rounding. Brightness and temporary marker removal are separate manipulations. A separate clean regression uses a single flat disc of radius 15 px on black, with no offsets or distractors.

## Detection and association

The detector thresholds OpenCV HSV colour, applies 3 × 3 elliptical opening and closing, then tests area and circularity. The primary position is the contour centroid. If a small touching speck distorts a contour, a distance-transform core is accepted only when area and boundary support agree. A displacement gate, a radius ratio and a quality score constrain temporal association. Quality is a ranking score with no probabilistic interpretation.

For the primary protocol, an absent `association` field selects `instant`, the last accepted displacement. It sometimes tracks the other disc after overlap. The main study retains these cases. The interactive default now uses `trend` to rank competing contours. It fits the coordinate-wise median of pairwise slopes over intervals of at least 90 ms using up to 15 past centres in 700 ms. The median projected position defines the association prior. With too little history the original rule applies.

The [secondary experiment](../configs/association-check.json) was designed after observing the primary failure. It uses eight development seeds and twenty further test seeds, separate from both primary splits. A terminal failure means that at least one of the final ten frames has a missing raw position or error over one target diameter. A sequence remains in the failure count even if it has no matched frames. The two methods produced identical errors in 18 of the 20 test cases. The two remaining cases account for the reduction in mean error. These results do not establish robustness on natural video.

## Estimation

- **Raw** returns only accepted measurements. Velocity is the displacement since the previous accepted detection divided by elapsed seconds. No velocity is assumed for the first detection.
- **EMA** starts at the first measurement. Each update gives the new observation weight `1 - exp(-elapsed_ms / 90)`. Velocity is the difference between successive smoothed locations divided by measurement time. A missing detection briefly holds the last position.
- **Kalman** starts at the first measured position with zero velocity. The state is `[x, y, vx, vy]`. The initial diagonal covariance has position variances `1.8²` and velocity variances `300²`. Measurements observe x and y with independent noise variance `1.8²` per axis. For a step of d seconds, position advances by velocity times d. Covariance advances by `F P Fᵀ + Q` with `F = [[I, dI], [0, I]]` and `Q = 400² G Gᵀ`, where `G = [[0.5 d² I], [d I]]`. Acceleration perturbations are independent across steps. Correction uses the Joseph covariance update. Missing observations skip correction.
- Both filters discard state when more than 350 ms has elapsed since the last detection. Acquisition after expiry starts fresh. Estimated states and raw observations have separate status fields.

## Outcomes

| Measure | Definition and support |
| --- | --- |
| Radial RMSE | Square root of the mean of squared horizontal plus squared vertical error in px. Reported on a method's labelled outputs and on the common intersection of all three methods. |
| Coverage | Number of valid positions including predictions divided by all input frames. |
| Visible miss rate | Visible labelled frames with no detection divided by all labelled visible frames. All methods share the detector. |
| Recovery | Elapsed source time from the first labelled visible frame after a hidden interval to the first new detection. A missing recovery has no delay and contributes to the unrecovered count. Missing labels break continuity. |
| Stationary jitter | Square root of the sum of population variances of x and y around their sequence means on common support. A constant spatial bias can still give zero jitter. |
| Reversal delay | First maximum of estimated x on common frames within 350 ms of the reference maximum, minus the time of that reference maximum. The signed delay has 33.33 ms per-frame resolution in this protocol. |
| Peak error | Largest radial error on the same common frames in that window. |
| Processing | Per-frame detector plus one estimator and its forecasts, timed with a monotonic performance counter. The median and 95th percentile exclude I/O, rendering, database and export. |

For each 100, 250 and 500 ms horizon, compare holding the current estimate with linear extrapolation using its velocity. A scored origin must have a detection and all six forecasts for that horizon. Select the nearest strictly later frame to the requested time, with a 17 ms tolerance and the earlier frame winning a tie. Reject targets beyond the end, and matches without reference centres. The 250 ms target can fall halfway between two samples. No interpolation or look-ahead is used. The error includes sampling mismatch.

## Reproduction and uncertainty

```sh
python -m vista_lab benchmark --config configs/benchmark.json --split development
python -m vista_lab benchmark --config configs/benchmark.json
python -m vista_lab association --split development
python -m vista_lab association --split test
```

A benchmark prints its identifier before the first run. For an interrupted batch, supply the same home, protocol, split and `--resume ID`. Only a prefix of complete matching runs can be reused. Stored scores are checked against a recomputation from observations, references, estimates and forecasts.

The [published tables](../examples/benchmark/) use each sequence as one observation within its scene. In `sequences.csv`, an adjacent `_n` field gives support. In `by-scene.csv`, support is summed and valid sequence values have equal weight. Sample standard deviations use one degree of freedom for the estimated mean. `paired-sequences.csv` subtracts Raw from a filter or its own hold baseline from constant-velocity predictions before aggregation in `paired-summary.csv`. Blank cells denote undefined values. Timing, IDs and environment metadata vary across executions. The [secondary table](../examples/association.csv) uses new seeds and is analysed separately.

## Fixed-plane calibration

```sh
python -m vista_lab calibrate --synthetic
python -m vista_lab calibrate --points examples/control-points.json
python -m vista_lab calibrate --image examples/board.png --setup-id synthetic-board-v1
```

For a physical setup, print [the marker board](../output/pdf/VISTA-Lab-Calibration-Target.pdf) on US Letter landscape at 100% and verify the 50 mm reference with a ruler. Secure it flat. Take a new still with your fixed camera, then replace the example image and assign a new setup ID. Use the same resolution, framing, focus and orientation for every measurement. Pass `--calibration FILE --setup-id ID` to `analyze`. A matching ID is the operator's confirmation of an unchanged installation. The software cannot infer camera movement in arbitrary video. Recalibrate after any change.

The 4 × 4 marker layout uses DICT_4X4_50 with IDs 0 through 15. Coordinates follow the printed board axes in millimetres. Diagonal intersections estimate marker centres under perspective. The twelve outer markers fit a homography. IDs 5, 6, 9 and 10 are excluded for independent checks. Manual input uses rows `[u_px, v_px, X_mm, Y_mm]`, at least four well-distributed fit points and at least one independent check inside their convex hull. Invalid rank, near-collinearity, duplicated controls, very small support, projective horizon crossings and excessive fit RMSE or maximum check error reject the mapping. The default 1 mm limit is configurable.

Only positions inside the supported polygon are mapped to mm. Velocity uses the local Jacobian. Uncalibrated results and errors remain in pixels. A point off the calibrated plane is affected by parallax, including the centre of a ball above a table. No depth, pose or physical reach follows from a single planar mapping. The synthetic warp check measures numerical recovery under a known rendering model. It excludes real lens distortion, fabrication error and camera motion.
