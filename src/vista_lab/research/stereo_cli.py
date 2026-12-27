"""Options shared across sparse and dense stereo image analysis."""

from pathlib import Path

from .dense import DenseOptions
from .geometry import Gates, Rig
from .rectify import Rectification
from .stereo import run_depth
from .stereo_calibration import Board, calibration_study


def stereo_command(sub):
    p = sub.add_parser("depth", help="Reconstruct 3D positions or dense rectified stereo depth")
    choice = p.add_mutually_exclusive_group(required=True)
    choice.add_argument("--example", action="store_true", help="Known synthetic motion")
    choice.add_argument(
        "--texture", action="store_true", help="Dense reconstruction of three textured surfaces"
    )
    choice.add_argument("--images", nargs=2, metavar=("LEFT", "RIGHT"), type=Path)
    choice.add_argument("--videos", nargs=2, metavar=("LEFT", "RIGHT"), type=Path)
    choice.add_argument(
        "--points", type=Path, help="Calibrated corresponding image coordinates as CSV"
    )
    choice.add_argument(
        "--calibrate", type=Path, metavar="DIRECTORY", help="Fit leftNN and rightNN board images"
    )
    p.add_argument("--columns", type=int, default=9, help="Inner checkerboard columns")
    p.add_argument("--rows", type=int, default=6, help="Inner checkerboard rows")
    p.add_argument("--square-mm", type=float, help="Measured square edge in millimetres")
    p.add_argument(
        "--hold-out", type=int, default=2, help="Reserve final pairs in suffix order for validation"
    )
    geometry = p.add_mutually_exclusive_group()
    geometry.add_argument(
        "--rig", type=Path, help="Projection geometry for already rectified views"
    )
    geometry.add_argument(
        "--rectification", type=Path, help="Rectification JSON for raw stereo images or videos"
    )
    p.add_argument("--detector", type=Path)
    p.add_argument(
        "--reference-depth",
        type=Path,
        help="CSV of independent measured axial depths for marker inputs",
    )
    p.add_argument("--epipolar-px", type=float, default=1.5)
    p.add_argument("--min-disparity-px", type=float, default=1.0)
    p.add_argument("--centre-sd-px", type=float, default=0.5)
    p.add_argument("--max-skew-ms", type=float, default=5.0)
    p.add_argument(
        "--dense", action="store_true", help="Use semi-global stereo matching on an image pair"
    )
    p.add_argument(
        "--disparities", type=int, default=128, help="Span on the matching grid, multiple of 16"
    )
    p.add_argument(
        "--min-px", type=int, default=0, help="Start of disparity search on the matching grid"
    )
    p.add_argument("--block", type=int, default=5)
    p.add_argument(
        "--scale",
        type=int,
        choices=(1, 2, 4),
        default=1,
        help="Image reduction factor for dense matching",
    )
    p.add_argument(
        "--lr-error-px", type=float, default=1.0, help="Round-trip tolerance in original pixels"
    )


def compute_depth(args, detector):
    if args.reference_depth and (args.dense or not (args.images or args.videos)):
        raise ValueError("Use --reference-depth with marker images or videos only.")
    if args.calibrate:
        if args.rig or args.rectification or args.dense or args.detector or not args.square_mm:
            raise ValueError(
                "Use --calibrate DIRECTORY with the measured --square-mm and no input rig or detector."
            )
        return calibration_study(
            args.calibrate, Board(args.columns, args.rows, args.square_mm, args.hold_out)
        )
    if args.square_mm is not None or (args.columns, args.rows, args.hold_out) != (9, 6, 2):
        raise ValueError("Board geometry and hold-out count require --calibrate.")
    if args.rectification and not (args.images or args.videos):
        raise ValueError("Rectification requires raw paired images or videos.")
    if args.dense and not (args.images or args.texture):
        raise ValueError("Dense matching requires --images LEFT RIGHT or --texture.")
    if args.detector and (args.dense or args.points or args.texture):
        raise ValueError("Detector parameters apply only to marker tracking.")
    kind = next(k for k in ("example", "texture", "videos", "images", "points") if getattr(args, k))
    files = args.videos or args.images or ([args.points] if args.points else [])
    return run_depth(
        "dense" if kind == "images" and args.dense else kind,
        files,
        rig=Rig.read(args.rig) if args.rig else None,
        rectifier=Rectification.read(args.rectification) if args.rectification else None,
        references=args.reference_depth,
        gates=Gates(args.epipolar_px, args.min_disparity_px, args.centre_sd_px, args.max_skew_ms),
        detector=detector,
        options=DenseOptions(
            args.disparities, args.min_px, args.block, args.scale, args.lr_error_px
        ),
    )
