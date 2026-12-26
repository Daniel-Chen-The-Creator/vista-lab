# Hardware roadmap · future work only

The current scope ends at an offline simulated intent. No serial device, actuator, purchase, controller update or firmware flash is part of this release.

## Establish the physical reference frame

1. Define a fixed hand base frame, an observable reference plane and a bounded reachable region for the particular grasp. Measure this region with a fixture. A fixed hand cannot move to arbitrary targets. Translation would require a separately engineered positioning system.
2. Calibrate camera intrinsics and distortion, then locate surveyed reference points in the hand frame. Validate a planar mapping on held-out points across the useful area. Estimate sensitivity to lens changes, camera mounting drift and target height. Invalidate the mapping on a move or image-mode change.
3. To lift the planar restriction, validate depth sensing or a calibrated multi-view setup against independent spatial measurements. Preserve uncertainty on each axis.

## Establish clocks and independent labels

Use a visible reference pulse recorded on an independent logger to estimate clock offset and drift. Repeat at the beginning and end of each trial. Record the residual alignment error and reject ambiguous matches. Preserve all original timestamps.

Measure fingertip contact with calibrated sensors and independent adjudication. Measure relative object displacement with a second view or an external position reference. Define support removal, slip onset, full loss, an unsuccessful approach and censoring before collection. Keep uncertain labels and disagreements. A software HOLD flag alone cannot establish retention.

## Compare strategies

Freeze a development set and a separate set of unseen objects. Block by object and pose, randomize controller order, and repeat independent trials. Compare contact stop with fixed closure on identical predeclared criteria. Record retention duration, slip, contact loads, near misses, aborted trials and failure reasons. Retain the denominator of every attempted trial. Report paired differences across objects with uncertainty and inspect failures.

## Separate engineering approvals

Obtain project-specific hardware authorization and competent supervision. Verify sensor response, drift, hysteresis and limits on a separate bench. Validate energy isolation, physical emergency stop, restart interlock, watchdogs, stale-data handling, communication loss and fault containment before any powered study. Require an independent review of the test area and the operating procedure. Software demonstration settings provide no evidence of hardware safety.
