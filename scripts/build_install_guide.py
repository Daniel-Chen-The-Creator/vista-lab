"""Build the standalone, linked installation and run guide for the 4.6.0 workbench."""

import csv
from pathlib import Path

from reportlab.pdfbase.pdfmetrics import stringWidth

from vista_lab.publication import BLACK, BLUE, BOLD, LEFT, MONO, RIGHT, SPAN, WHITE, H, Paper

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / "output/pdf/VISTA-Lab-Installation-and-Run-Guide.pdf"
REPO = "https://github.com/Daniel-Chen-The-Creator/vista-lab"
VERSION = "4.6.0"
TAG = f"v{VERSION}"
RAW = f"{REPO}/raw/refs/tags/{TAG}"
SRC = f"{REPO}/archive/refs/tags/{TAG}.zip"
REPLAY = f"{RAW}/examples/VISTA-Lab-Replay.html"
HAND = f"{RAW}/examples/VISTA-Lab-Synthetic-Hand.zip"
BOARD = f"{RAW}/output/pdf/VISTA-Lab-Calibration-Target.pdf"
X = LEFT + 37
WIDTH = RIGHT - X

# Page labels also drive the outline, linked contents and page-number checks.
SECTIONS = [
    ("start", "Installation and Run Guide"),
    ("watch", "Open the offline replay"),
    ("source", "Get the source files"),
    ("python", "Prepare Python 3.11"),
    ("launch", "Install and launch"),
    ("controls", "Run a tracking experiment"),
    ("export", "Compare and export"),
    ("terminal", "Save a run from Terminal"),
    ("hand", "Inspect the hand simulation"),
    ("video", "Use a video or camera"),
    ("plane", "Calibrate a plane"),
    ("verify", "Reproduce the studies"),
    ("offline", "Install without a network"),
    ("help", "Troubleshoot and restart"),
    ("research", "Run five research modes"),
    ("check", "Verify the Mac and stereo rig"),
]
PAGES = {key: i for i, (key, _) in enumerate(SECTIONS, 1)}


def box(x, top, width, height):
    return x, H - top - height, x + width, H - top


class Guide(Paper):
    """Use the journal typeface and margins with commands that copy as plain text."""

    def __init__(self, path):
        super().__init__(
            path,
            "VISTA Lab | Installation and Run Guide",
            "VISTA Lab    /    Installation and Run Guide",
        )
        self.pdf.setSubject("Installing VISTA Lab on macOS and running local tracking experiments")
        self.pdf.setViewerPreference("DisplayDocTitle", "true")

    def begin(self, key):
        self.next_page()
        if PAGES[key] != self.number:
            raise ValueError(f"Unexpected order for {key}")
        title = SECTIONS[self.number - 1][1]
        self.pdf.bookmarkPage(key)
        self.pdf.addOutlineEntry(f"{self.number:02d}   {title}", key)
        self.footer()
        if key != "start":
            self.jump(RIGHT - 102, 764, "Contents", "start", 9.4)

    def heading(self, key, category, intro):
        self.begin(key)
        self.text(LEFT, 40, "VISTA Lab", 12, BOLD)
        self.text(RIGHT, 40, category.upper(), 9.5, BOLD, align="right")
        self.line(LEFT, 54, RIGHT, 54, BLUE, 2.2)
        self.text(LEFT, 106, SECTIONS[self.number - 1][1], 33, BOLD, limit=SPAN)
        self.paragraph(LEFT, 136, intro, size=13.4, leading=18, bottom=156)

    def jump(self, x, y, label, target, size=11.3):
        w = stringWidth(label, BOLD, size)
        self.text(x, y, label, size, BOLD)
        self.line(x, y + 3, x + w, y + 3, BLUE, 2.3)
        rect = box(x - 2, y - size, w + 4, size + 6)
        if target in PAGES:
            self.pdf.linkRect("", target, Rect=rect, relative=0, thickness=0)
        else:
            if not target.startswith("https://"):
                raise ValueError(f"Unknown destination {target}")
            self.pdf.linkURL(target, rect, relative=0, thickness=0)

    def step(self, y, number, title, copy=None):
        self.circle(LEFT + 12, y - 5.5, 12, BLUE)
        self.text(LEFT + 12, y - 1.6, str(number), 11.5, BOLD, align="center")
        self.text(X, y, title, 15, BOLD, limit=WIDTH)
        if copy:
            self.body(y + 21, copy)

    def body(self, y, copy, *, lines=2, x=X, width=WIDTH):
        self.paragraph(x, y, copy, width, 11.7, 16.1, bottom=y + (lines - 1) * 16.1 + 0.2)

    def code(self, top, *lines, x=X, width=WIDTH, size=10.65):
        # One drawn string per shell line, without a prompt or a line-number prefix.
        height = 18 * len(lines) + 16
        self.fill(x, top, width, height, BLACK)
        self.fill(x, top, 3, height, BLUE)
        for i, line in enumerate(lines):
            self.text(x + 13, top + 21 + i * 18, line, size, MONO, limit=width - 24, color=WHITE)

    def note(self, top, label, copy, lines=2):
        self.line(LEFT, top, RIGHT, top, BLUE, 1.8)
        self.text(LEFT, top + 23, label, 11.8, BOLD)
        self.body(top + 23, copy, lines=lines, x=LEFT + 120, width=SPAN - 120)


def cover(g):
    g.begin("start")
    g.text(LEFT, 50, "WORKBENCH GUIDE", 10, BOLD)
    g.text(RIGHT, 50, f"macOS    /    Version {VERSION}", 10.5, BOLD, align="right")
    g.line(LEFT, 65, RIGHT, 65, BLACK, 0.7)
    g.text(LEFT - 2, 164, "VISTA Lab", 73, BOLD)
    g.text(LEFT, 209, "Installation & Run Guide", 29, BOLD)
    g.fill(LEFT, 244, SPAN, 173)
    # A terminal and a tracker share one path, drawn as vectors at print resolution.
    g.fill(LEFT + 34, 277, 153, 107, BLACK)
    for offset in (0, 10, 20):
        g.circle(LEFT + 47 + offset, 290, 2.5, WHITE)
    g.path([(LEFT + 55, 317), (LEFT + 69, 329), (LEFT + 55, 341)], BLUE, 3)
    g.line(LEFT + 78, 342, LEFT + 97, 342, WHITE, 3)
    g.line(LEFT + 187, 331, LEFT + 243, 331, BLACK, 1.6)
    g.circle(LEFT + 243, 331, 3.5)
    g.fill(LEFT + 247, 266, 239, 129, WHITE)
    for i in range(10):
        for j in range(5):
            g.circle(LEFT + 267 + 22 * i, 287 + 22 * j, 1.2, BLUE)
    points = [
        (LEFT + 247 + 14 * i, 331 + dy)
        for i, dy in enumerate((0, 1, 6, 15, 23, 27, 27, 23, 16, 7, -4, -16, -26, -33, -37))
    ]
    g.path(points[:10], BLACK, 2)
    for xx, yy in points[1:9]:
        g.circle(xx, yy, 2.3, WHITE, BLACK, 1)
    g.path(points[9:], BLACK, 1.6, (4, 3))
    tx, ty = points[9]
    g.circle(tx, ty, 14, BLUE, BLACK, 1.4)
    g.circle(tx, ty, 5)
    xx, yy = points[-1]
    g.circle(xx, yy, 8, WHITE, BLACK, 1.3)
    g.line(xx - 4, yy, xx + 4, yy)
    g.line(xx, yy - 4, xx, yy + 4)
    g.text(LEFT, 463, "Start here", 21, BOLD)
    g.paragraph(
        LEFT,
        490,
        "Open the replay on page 2 to explore a recorded run. To analyse your own video, "
        "begin on page 3. Pages 15 and 16 cover the five research modes and local checks.",
        size=13.2,
        leading=18,
        bottom=509,
    )
    for i, (key, title) in enumerate(SECTIONS[1:]):
        col, row = divmod(i, 8)
        x = LEFT + 269 * col
        y = 548 + row * 23
        g.line(x, y - 17, x + 251, y - 17, BLUE, 1.05)
        g.text(x, y, f"{i + 2:02d}", 10.4, BOLD)
        g.text(x + 29, y, title, 11.4, limit=221)
        g.pdf.linkRect("", key, Rect=box(x, y - 15, 251, 23), relative=0, thickness=0)
    g.text(LEFT + 269, 709, "Select a section to open it.", 10.2, BOLD)


def replay(g):
    g.heading(
        "watch",
        "Quick start",
        "Explore a seven-second synthetic recording in a browser. The saved HTML contains the frames, measurements and controls for this run.",
    )
    g.step(
        196,
        1,
        "Save the replay to your computer",
        "Use the download link below. If your browser shows the source text, save the linked file as VISTA-Lab-Replay.html. Keep the .html extension.",
    )
    g.jump(X, 259, "Download VISTA-Lab-Replay.html", REPLAY)
    g.step(
        306,
        2,
        "Open the saved file",
        "In Finder, open Downloads and double-click the file. Look for Offline replay at the top right. If your browser blocks local HTML, use the workbench on pages 3 to 5.",
    )
    g.step(
        393,
        3,
        "Pause on a missing measurement",
        "Pause playback. Choose Kalman under Estimate. Drag the timeline until the frame counter reads 074 / 209. Use the single-frame buttons for fine control.",
    )
    top = 460
    g.fill(LEFT, top, SPAN, 117)
    g.text(LEFT + 18, top + 24, "White band    /    No detection in frames 71 to 77", 10.5, BOLD)
    g.text(RIGHT - 18, top + 24, "Frames 68 to 102", 10.5, align="right")

    def x(f):
        return LEFT + 24 + (f - 68) * (SPAN - 48) / 34

    g.fill(x(70.5), top + 38, x(77.5) - x(70.5), 24, WHITE)
    g.line(x(68), top + 50, x(102), top + 50, BLACK, 1.3)
    for i in range(68, 103):
        g.line(x(i), top + 47, x(i), top + 53, BLACK, 0.6)
    for frame, status in [(74, "Predicted"), (78, "Reacquired"), (99, "Mock intent")]:
        xx = x(frame)
        g.circle(xx, top + 50, 5, WHITE, BLACK, 1.6)
        g.line(xx, top + 56, xx, top + 66)
        anchor = xx + (-24 if frame == 74 else 24 if frame == 78 else 0)
        g.line(xx, top + 66, anchor, top + 71)
        g.text(anchor, top + 84, str(frame), 12, BOLD, align="center")
        g.text(anchor, top + 101, status, 10.7, align="center")
    g.step(
        614,
        4,
        "Find the return and save the trajectory",
        "Advance to frame 78. The target reappears. At frame 99 the virtual zone records one simulated intent. Click CSV to download 630 data rows for the three estimators.",
    )
    g.note(
        673,
        "Next step",
        "The replay lets you inspect a fixed recording. Install the Python workbench to create runs, import video or export a PDF.",
    )


def source(g):
    g.heading(
        "source",
        "Mac setup",
        "Choose one download method. The ZIP works without Git. The remaining steps use Terminal in the folder that contains the project files.",
    )
    g.step(
        196,
        1,
        "Download and extract the project",
        f"Save the ZIP. Open Downloads in Finder. Double-click the ZIP if needed. Open the extracted vista-lab-{VERSION} folder or the folder containing pyproject.toml.",
    )
    g.jump(X, 258, f"Download the {VERSION} source ZIP", SRC)
    g.jump(X + 241, 258, "View the repository on GitHub", REPO)
    g.step(
        305,
        2,
        "Open Terminal in that folder",
        "Press Command-Space, type Terminal and press Return. Type cd followed by one space. Drag the extracted folder from Finder into Terminal, then press Return.",
    )
    g.step(
        389,
        3,
        "Check the working directory",
        "Run each line separately. Wait for the prompt to return before entering the next line. Use the same window for the installation.",
    )
    g.code(444, "pwd", "ls pyproject.toml requirements.txt")
    g.body(
        519,
        "The first line prints the folder path. The second should list both filenames. If either is missing, find the folder containing both files and repeat step 2.",
    )
    g.line(LEFT, 564, RIGHT, 564, BLUE, 1.8)
    g.text(LEFT, 593, "Alternative for Git users", 16, BOLD)
    g.body(
        615,
        "To clone instead, open Terminal in a parent folder. Run both lines, then complete step 3. The release tag opens a fixed snapshot of the code.",
        x=LEFT,
        width=SPAN,
    )
    g.code(654, f"git clone -b {TAG} {REPO}.git", "cd vista-lab", x=LEFT, width=SPAN, size=10.25)


def python_setup(g):
    g.heading(
        "python",
        "Mac setup",
        "Use CPython 3.11 for this release. A virtual environment keeps the workbench and its dependencies inside the project folder.",
    )
    g.step(194, 1, "Check the interpreter")
    g.code(211, "python3.11 --version")
    g.body(
        267,
        "If Terminal prints Python 3.11 followed by a patch number, skip to step 3. If it reports command not found, install Python before continuing.",
    )
    g.step(
        329,
        2,
        "Install Python if it is missing",
        "Run brew --version. If the command is missing, follow the official Homebrew installer and its printed Next steps. Once brew works, run the two lines below.",
    )
    g.jump(X, 391, "Homebrew installation", "https://brew.sh/")
    g.jump(X + 194, 391, "Python 3.11 formula", "https://formulae.brew.sh/formula/python@3.11")
    g.code(406, "brew install python@3.11", "python3.11 --version")
    g.step(
        496,
        3,
        "Create and activate the environment",
        "Return to the project folder if you opened a new Terminal window. Create .venv once. The second line activates it in this window.",
    )
    g.code(
        552,
        "python3.11 -m venv .venv",
        "source .venv/bin/activate",
        "command -v python",
        "python --version",
    )
    g.body(
        663,
        "The Python path should end in /.venv/bin/python. Check for Python 3.11 again. If you see a different path, repeat the activation line before installing packages.",
    )
    g.jump(X, 714, "Online installation    /    05", "launch")
    g.jump(X + 239, 714, "Offline installation    /    13", "offline")


def launch(g):
    g.heading(
        "launch",
        "First launch",
        "Use this page with an internet connection for the initial installation. After setup, the workbench and synthetic experiments run locally.",
    )
    g.step(
        193,
        1,
        "Install the dependencies and application",
        "From the project folder, keep the virtual environment active. The first command installs the pinned packages. The second connects the application to this folder.",
    )
    g.code(247, "python -m pip install -r requirements.txt", "python -m pip install -e .")
    g.body(
        320,
        "Include the final dot. It tells pip to use the current directory. Keep that directory in place after installation.",
    )
    g.step(383, 2, "Verify the installation")
    g.code(400, "python -m pip check", "python -m vista_lab --version")
    g.body(
        474,
        f"Expect 'No broken requirements found.' followed by version {VERSION}. If a check fails, use the fixes on page 14 before starting the server.",
    )
    g.step(536, 3, "Start the local workbench")
    g.code(554, "python -m vista_lab ui")
    g.body(
        609,
        "Leave Terminal running. A browser tab opens after the first run is ready. If needed, type http://127.0.0.1:8765 into the address bar on this computer.",
    )
    g.note(
        663,
        "Success",
        "Look for Local session and the Live / Replay tab. Keep the window open for pages 6 and 7. To return to the prompt, press Control-C in Terminal.",
        lines=3,
    )


def rows(filename):
    with (ROOT / "examples/demo" / filename).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def frame_diagram(g, top):
    """Plot the saved centre history, forecast and virtual zone in one pixel scale."""
    data = [
        r
        for r in rows("tracks.csv")
        if r["algorithm"] == "kalman" and 72 <= int(r["frame_index"]) <= 117
    ]
    end = data[-1]
    future = next(
        r
        for r in rows("predictions.csv")
        if r["frame_index"] == "117"
        and r["algorithm"] == "kalman"
        and r["horizon_ms"] == "250"
        and r["method"] == "cv"
    )
    g.fill(LEFT, top, SPAN, 33)
    g.text(LEFT + 15, top + 21, "Occlusion and turn    /    Seed 42", 11, BOLD)
    g.text(RIGHT - 14, top + 21, "117 / 209", 10.7, MONO, align="right")
    g.fill(LEFT, top + 33, 281, 148, BLACK)

    def xy(row):
        return LEFT + 12 + 0.45 * float(row["x_px"]), top + 108 + 0.45 * (float(row["y_px"]) - 240)

    zone = [
        (LEFT + 12 + x * 0.45, top + 108 + (y - 240) * 0.45)
        for x, y in [(380, 170), (510, 170), (510, 330), (380, 330), (380, 170)]
    ]
    g.path(zone, WHITE, 0.9, (4, 3))
    g.text(LEFT + 182, top + 68, "Virtual zone", 9.5, BOLD, color=WHITE)
    g.path([xy(r) for r in data], BLUE, 2)
    g.path([xy(end), xy(future)], WHITE, 1, (2, 2))
    g.circle(*xy(end), 6, BLUE, WHITE, 1.2)
    g.circle(*xy(future), 3.5, None, WHITE, 1.2)
    g.text(LEFT + 14, top + 52, "Kalman", 10, BOLD, color=WHITE)
    g.text(LEFT + 14, top + 162, "3.900 s", 10, MONO, color=WHITE)
    g.text(LEFT + 301, top + 58, "Target 01", 13, BOLD)
    g.text(RIGHT - 12, top + 58, "Observed", 11.5, BOLD, align="right")
    for i, (label, value) in enumerate(
        [
            ("X position", f"{float(end['x_px']):.1f} px"),
            ("Y position", f"{float(end['y_px']):.1f} px"),
            ("Position error", f"{float(end['error_px']):.2f} px"),
            ("Prediction", "250 ms"),
        ]
    ):
        y = top + 86 + i * 27
        g.line(LEFT + 301, y - 17, RIGHT, y - 17, BLUE, 1)
        g.text(LEFT + 301, y, label, 11.5)
        g.text(RIGHT - 12, y, value, 11.5, BOLD, align="right")
    g.line(LEFT, top + 181, RIGHT, top + 181, BLACK, 0.55)


def controls(g):
    g.heading(
        "controls",
        "Live / Replay",
        "Start with the built-in experiment. Each new run gets a unique identifier so you can change a setting and return to an earlier result.",
    )
    g.step(
        191,
        1,
        "Create a reference run",
        "Click New run, then Reset settings. Use Synthetic sequence, Occlusion and turn and Seed 42. Click Run experiment and wait for playback.",
    )
    frame_diagram(g, 256)
    g.text(
        LEFT, 455, "Frame detail from the bundled run. The open circle marks the forecast.", 10.2
    )
    g.step(
        495,
        2,
        "Read the current estimate",
        "Pause, choose Kalman under Estimate and set Prediction to 250 ms. Drag to frame 117. Compare the position and error above with the values in Target 01.",
    )
    g.step(
        578,
        3,
        "Separate observations from predictions",
        "Move to frame 74. Select Raw to see Missing, then Kalman to see Predicted. Turn Forecast off and on to isolate the future position.",
    )
    g.note(
        656,
        "Try a change",
        "Switch to 500 ms and observe the forecast. The saved measurements stay fixed. Use the experiment selector to return to any previous run.",
        lines=3,
    )


def export(g):
    g.heading(
        "export",
        "Experiments",
        "Open Experiments with the seed 42 demonstration selected. Each estimator uses the same detections. The number of usable frames can differ.",
    )
    g.step(
        192,
        1,
        "Compare the Paired (px) column",
        "Root mean square error (RMSE) measures distance from the reference centre. Lower is better. Paired scores use only the 203 frames shared by all three methods.",
    )
    values = {(r["algorithm"], r["metric"]): r for r in rows("metrics.csv")}
    measured = []
    for key, label in [("raw", "Raw"), ("ema", "EMA"), ("kalman", "Kalman")]:
        rmse = values[key, "rmse_px"]
        measured.append(
            (
                label,
                rmse["n"],
                f"{float(rmse['value']):.3f}",
                f"{float(values[key, 'common_rmse_px']['value']):.3f}",
                f"{100 * float(values[key, 'coverage']['value']):.1f}%",
            )
        )
    g.table(
        254,
        ["Method", "Frames", "RMSE (px)", "Paired (px)", "Coverage"],
        measured,
        [111, 83, 109, 111, 106],
        height=30,
        size=11,
    )
    g.body(
        401,
        "Raw has seven gaps. Exponential smoothing (EMA) and Kalman fill those gaps. Full coverage alone cannot establish accuracy.",
        x=LEFT,
        width=SPAN,
    )
    g.step(
        473,
        2,
        "Review a large error",
        "Under Failure review, click a frame number. The replay opens there. Step back and forward to inspect the error. Use Experiments to return to the comparison.",
    )
    g.step(
        558,
        3,
        "Download the evidence",
        "Click PDF for the English report or Export for the complete ZIP. Open your browser's Downloads list and reveal the file in Finder. Double-click the ZIP to extract it.",
    )
    g.note(
        638,
        "Check the ZIP",
        "For a synthetic run, open report.pdf, replay.html and tracks.csv. The CSV has one row per estimator per frame. The selected demo gives 210 x 3 = 630 data rows.",
        lines=4,
    )


def terminal(g):
    g.heading(
        "terminal",
        "Command line",
        "The command line saves the report and tables directly in the project. Press Control-C in the server window first, or open a new Terminal and reactivate .venv.",
    )
    g.step(194, 1, "Run the demo without opening a browser")
    g.code(212, "python -m vista_lab demo --headless --seed 42")
    g.body(
        268,
        "Copy the 32-character run_id printed above the file paths. Each repetition receives its own ID. The local database is results/vista.sqlite3.",
    )
    g.step(331, 2, "Check the recording and rebuild the report")
    g.code(
        347,
        "python -m vista_lab audit --run-id latest",
        "python -m vista_lab report --run-id latest",
    )
    g.body(
        422,
        "Expect 210 frames, seven missing centres and consistent set to true. A new experiment changes latest. To reopen a specific run, replace latest with its full ID.",
    )
    g.step(
        486,
        3,
        "Find the files in Finder",
        "Open results, then runs, then the directory named with your run ID. The printed paths identify this exact folder. Keep its files together.",
    )
    for i, (name, detail) in enumerate(
        [
            ("report.pdf", "Read the methods, results and limitations."),
            ("replay.html", "Review a synthetic run without the server."),
            ("tracks.csv", "Inspect positions, timestamps and missing values."),
            ("metrics.csv", "Check scores, units and sample counts."),
            ("config.json", "Recover the settings used to generate the run."),
        ]
    ):
        y = 566 + i * 31
        g.line(X, y - 16, RIGHT, y - 16, BLUE, 1.2)
        g.text(X, y, name, 10.7, MONO)
        g.text(X + 143, y, detail, 11.4, limit=WIDTH - 143)


def hand(g):
    g.heading(
        "hand",
        "Hand simulation",
        "Restart the workbench if needed (page 14). The video and hand use independent clocks. The simulation sends no commands to hardware.",
    )
    g.step(
        192,
        1,
        "Import a practice recording",
        "With the seed 42 demo selected, open Hand simulation and click Import ZIP. Choose VISTA-Lab-Synthetic-Hand.zip in examples. Leave this ZIP compressed.",
    )
    g.jump(X, 253, "Download the synthetic hand ZIP", HAND)
    g.body(
        286,
        "Check for 20 summaries and 3,000 samples. Importing the same data again reuses the batch. The built-in example is also available without importing a file.",
    )
    g.step(
        355,
        2,
        "Check one finger",
        "Select Cycle 2 and Thumb. Click the underlined M1 contact time to jump to 720 ms. M0 uses fixed closure. M1 stops each finger at simulated contact.",
    )
    g.step(
        454,
        3,
        "Return to the visual recording",
        "Under Visual intents, click View intent. The replay returns to frame 99. The target has met the entry conditions for five consecutive frames.",
    )
    g.fill(LEFT, 511, SPAN, 67)
    for i, (frame, label) in enumerate(
        [("95", "Entry starts"), ("99", "One mock intent"), ("136", "Exit confirmed")]
    ):
        cx = LEFT + SPAN * (i + 0.5) / 3
        g.text(cx, 539, frame, 18, BOLD, align="center")
        g.text(cx, 562, label, 11.4, align="center")
        if i < 2:
            bx = LEFT + SPAN * (i + 1) / 3
            g.arrow(bx - 12, 538, bx + 12, 538)
    g.step(621, 4, "Stop the server with Control-C and check the logs")
    g.code(
        637,
        "python -m vista_lab hand-demo --mock",
        "python -m vista_lab validate-events examples/hand-events.jsonl",
    )
    g.body(
        711,
        "Both the new run and the sample log should show 210 events and one intent at frame 99.",
    )


def video(g):
    g.heading(
        "video",
        "Optional inputs",
        "Start the workbench (page 14). Use an orange disc against a contrasting background. Analyse only authorised footage and keep private files out of Git.",
    )
    g.step(
        191,
        1,
        "Choose a local video",
        "Click New run and select Local video under Source. Choose the file. The browser accepts up to 128 MiB and 3,600 frames. For longer recordings, use Terminal below.",
    )
    g.step(
        276,
        2,
        "Add reference positions if available",
        "Start at frame 0. Measure x right and y down from the top left. Attach a matching CSV if you have one. With or without labels, click Run experiment.",
    )
    g.fill(X, 335, WIDTH, 73)
    for i, s in enumerate(["frame_index,x_px,y_px,visible", "0,180,240,1", "1,185,240,1", "2,,,0"]):
        g.text(X + 12, 353 + 15 * i, s, 10.2, MONO)
    g.text(X + 249, 360, "Example annotation", 11.2, BOLD)
    g.body(379, "Without labels, position error is unavailable.", x=X + 249, width=218)
    g.step(
        452,
        3,
        "Run a larger file in Terminal",
        "In the project, create a data folder for clip.mp4. Run the first line for video alone or the second with data/labels.csv. Replace these filenames with yours.",
    )
    g.code(
        507,
        "python -m vista_lab analyze --video data/clip.mp4",
        "python -m vista_lab analyze --video data/clip.mp4 --labels data/labels.csv",
        size=10.1,
    )
    g.step(
        601,
        4,
        "Try a live camera only if you choose",
        "Click New run, select Camera and start with index 0. Click Start camera to request access. Reset track clears the history. Stop camera releases the device.",
    )
    g.note(
        665,
        "Privacy",
        "Live images stay in memory. Video imports use a temporary copy. Previews expire, while numerical tracks remain in the database. Treat those exports as sensitive.",
        lines=3,
    )


def plane(g):
    g.heading(
        "plane",
        "Optional measurements",
        "Planar calibration converts image coordinates to millimetres on one fixed surface. For ordinary pixel tracking, skip this page.",
    )
    g.step(190, 1, "Check the software first")
    g.code(205, "python -m vista_lab calibrate --synthetic")
    g.body(
        262,
        "The reference run used 12 markers to fit the mapping and four independent markers to check it. Its 0.0727 mm RMSE applies only to the rendered board.",
    )
    g.step(
        326,
        2,
        "Print and measure the board",
        "Print the US Letter sheet in landscape at 100% scale. Disable Fit to page. Verify the 50 mm line with a ruler, then mount the board flat on the measurement surface.",
    )
    g.jump(X, 388, "Download the calibration target", BOARD)
    g.step(
        437,
        3,
        "Capture a reference image",
        "Create a data folder if needed. Show all 16 markers in data/board.png. Keep the camera, resolution, focus and zoom fixed when you record data/clip.mp4.",
    )
    g.step(
        519,
        4,
        "Apply the mapping to your video",
        "Use A as the setup ID for this example. The first line saves the mapping in data/a.json. Run the second line only if calibration succeeds.",
    )
    g.code(
        573,
        "python -m vista_lab calibrate --image data/board.png --setup-id A --out data/a.json",
        "python -m vista_lab analyze --video data/clip.mp4 --setup-id A --calibration data/a.json",
        x=LEFT,
        width=SPAN,
        size=9.25,
    )
    g.note(
        654,
        "Check the scale",
        "Inspect x_mm and y_mm in tracks.csv. Out-of-plane motion causes parallax. Values outside the calibrated region are blank. After any camera or crop change, recalibrate with a new setup ID.",
        lines=4,
    )


def verify(g):
    g.heading(
        "verify",
        "Reproducibility",
        "Run each command in the project folder with .venv active. Wait for it to finish before starting the next. Use the default results folder throughout.",
    )
    g.step(192, 1, "Run the software checks")
    g.code(208, "python scripts/verify_clean.py", "python -m pytest -q -rs")
    g.body(
        282,
        "Expect 150 detections and about 0.407 px RMSE. Optional tests can skip when the browser or external simulation files are unavailable. Investigate any failure.",
    )
    g.step(346, 2, "Rebuild the three experiments")
    g.code(
        362,
        "python -m vista_lab repeat --config examples/demo/config.json",
        "python -m vista_lab benchmark --config configs/benchmark.json",
        "python -m vista_lab association",
    )
    g.body(
        454,
        "Keep the benchmark ID printed before the first case. Wait for 35/35. The separate association study tests target crossings on 20 new sequences.",
    )
    g.step(517, 3, "Check all nine tables")
    g.code(534, "python scripts/check_results.py")
    g.body(
        589,
        "Expect nine verified tables and an intent at frame 99. Timings and run IDs vary. Read benchmark.pdf in results/benchmarks/ID/ using your batch ID.",
    )
    g.note(
        648,
        "Resume a run",
        "If interrupted, keep the database and batch folder. Replace ID below with the 32-character benchmark ID, then repeat the later commands.",
    )
    g.code(698, "python -m vista_lab benchmark --resume ID", x=LEFT, width=SPAN)


def offline(g):
    g.heading(
        "offline",
        "Offline setup",
        "Use CPython 3.11 on macOS 13 or later. With the supplied offline bundle, skip step 1 and use its two folders directly. Otherwise prepare files on a matching Mac.",
    )
    g.step(
        192,
        1,
        "Prepare the packages on a connected Mac",
        "Open Terminal in the project folder from page 3. The two commands download the dependencies and the installer tools into a sibling folder called vista-wheels.",
    )
    g.code(
        249,
        "python3.11 -m pip download -d ../vista-wheels --only-binary=:all: -r requirements.txt",
        "python3.11 -m pip download -d ../vista-wheels setuptools==84.2.1 wheel==0.48.0",
        x=LEFT,
        width=SPAN,
        size=9.6,
    )
    g.step(
        341,
        2,
        "Copy the source ZIP and the package folder",
        "Extract the project beside vista-wheels. Enter the source folder. Follow page 4, steps 1 and 3. For the supplied bundle, verify all 23 files before installing.",
    )
    g.fill(X, 398, WIDTH, 79)
    g.text(X + 14, 421, "Same parent folder", 11.5, BOLD)
    g.line(X + 20, 431, X + 20, 464)
    for i, (item, desc) in enumerate(
        [
            ("vista-lab/", "Source files and your new .venv"),
            ("vista-wheels/", "Downloaded package files"),
        ]
    ):
        y = 444 + 20 * i
        g.line(X + 20, y - 4, X + 35, y - 4)
        g.text(X + 43, y, item, 10.8, MONO)
        g.text(X + 218, y, desc, 11)
    g.step(508, 3, "Check the supplied bundle and install locally")
    g.code(
        522,
        "python scripts/verify_mac_cache.py",
        "python -m pip install --no-index -f ../vista-wheels -r requirements.txt",
        "python -m pip install --no-index -f ../vista-wheels -e .",
        "python -m pip check",
        "python -m vista_lab --version",
        "python -m vista_lab ui",
    )
    g.body(
        666,
        f"Expect version {VERSION}. For your own downloads the checksum step is optional. If a bundle check fails, stop and check the CPU type and Python version before continuing.",
    )
    g.jump(X, 716, "Open the first experiment    /    06", "controls")


def help_page(g):
    g.heading(
        "help",
        "Daily use",
        "For later sessions, open Terminal in the project folder as shown on page 3. Activate the existing environment and start the workbench.",
    )
    g.code(181, "source .venv/bin/activate", "python -m vista_lab ui", x=LEFT, width=SPAN)
    g.body(
        257,
        "To stop, click Stop camera if needed, then press Control-C in Terminal. Closing the browser alone leaves the server running. Type deactivate to leave the environment.",
        x=LEFT,
        width=SPAN,
    )
    issues = [
        (
            "Missing project files",
            "Run pwd and repeat the folder check on page 3. If .venv is missing, create it in the correct folder on page 4.",
        ),
        (
            "No module named vista_lab",
            "Activate .venv, verify the Python path and repeat both install commands on page 5. Use page 13 offline.",
        ),
        (
            "Camera unavailable",
            "On macOS, check System Settings, Privacy & Security, Camera. Allow the app running Python only if intended. Close other camera apps and try again.",
        ),
        (
            "Target disappears",
            "Open New run, then Colour and motion thresholds. Check the hue range and area floor. Use Reset settings to restore the orange target defaults.",
        ),
        (
            "Address already in use",
            "Use the command below. Enter http://127.0.0.1:8766 in the browser on this computer. Keep Terminal open.",
        ),
    ]
    for (title, copy), y in zip(issues, [313, 373, 435, 510, 586], strict=True):
        g.line(LEFT, y - 17, RIGHT, y - 17, BLUE, 1.25)
        g.text(LEFT, y, title, 11.5, BOLD, limit=162)
        g.body(y, copy, lines=3, x=LEFT + 173, width=SPAN - 173)
    g.code(636, "python -m vista_lab ui --port 8766 --no-browser", x=LEFT, width=SPAN)
    g.paragraph(
        LEFT,
        699,
        "Tests on Linux and an Apple silicon Mac covered the five examples and local exports. "
        "Confirm camera permissions, browser behaviour and physical calibration on your own equipment.",
        width=SPAN,
        size=10.8,
        leading=15,
        bottom=720,
    )


def research(g):
    g.heading(
        "research",
        "Research modes",
        "Start the workbench on page 5. Choose Research modes and open any example. To repeat from Terminal, stop the server with Control-C and run the matching line.",
    )
    g.step(194, 1, "Inspect each example")
    g.table(
        211,
        ["View", "First action", "Result to inspect"],
        [
            ("Video labels", "Use practice labels", "Score labels at 5 px"),
            ("Multi-target", "Select one trajectory", "IDs before and after overlap"),
            ("Sync replay", "Select a finger", "Contact time and clock offset"),
            ("Auto-tune", "Inspect individual recordings", "Loss on held-out clips"),
            ("Stereo 3D", "Open Moving marker", "113 accepted pairs out of 121"),
        ],
        [132, 170, 218],
        height=26,
        size=10.3,
    )
    g.step(407, 2, "Reproduce the examples without a browser")
    g.code(
        425,
        *(
            f"python -m vista_lab {cmd} --example"
            for cmd in ("review", "multi", "sync", "tune", "depth")
        ),
    )
    g.step(
        570,
        3,
        "Check the saved evidence",
        "Open the new study folder in results/research. Read report.pdf, then compare the summary in study.json with the CSV tables. Keep each study ID with its data.",
    )
    g.note(
        638,
        "Local data",
        "Use a new recording for a final test. Hide detector overlays during annotation and keep both reviewers' original labels. The data guide explains the import formats.",
        lines=3,
    )
    g.jump(
        LEFT, 716, "Data formats and worked examples", f"{REPO}/blob/{TAG}/docs/research-modes.md"
    )
    g.jump(
        LEFT + 269, 716, "Read the field study", f"{RAW}/output/pdf/VISTA-Lab-Field-Validation.pdf"
    )


def check(g):
    g.heading(
        "check",
        "Local verification",
        "Run step 1 after installation. Steps 2 to 4 need your own equipment. Keep local recordings, calibration images and measurements on the experiment computer.",
    )
    g.step(191, 1, "Check the installation without a camera")
    g.code(209, "python scripts/check_platform.py --output results/check.json")
    g.body(
        264,
        "Verify the operating system, architecture and Python version. Expect five studies, loopback set to true and camera status 'not requested'. Use a new filename for a repeat.",
        lines=3,
    )
    g.step(
        333,
        2,
        "Check camera access only if intended",
        "Close other camera apps. Replace 0 with your device index. Allow access only if you recognise the request. The check reads one frame in memory and releases the camera.",
    )
    g.code(392, "python scripts/check_platform.py --camera-index 0")
    g.body(
        446,
        "Look for 'read and released' and the image dimensions. Record the camera model separately. For access problems, see page 14.",
    )
    g.step(
        510,
        3,
        "Prepare independent stereo poses",
        "Print the stereo target at actual size. Measure its pitch. Save at least ten paired images in a board folder as left01.png, right01.png and so on. Vary position and tilt.",
    )
    g.jump(X, 572, "Print the stereo chessboard", f"{RAW}/output/pdf/VISTA-Lab-Stereo-Target.pdf")
    g.jump(X + 241, 572, "Follow the camera procedure", f"{REPO}/blob/{TAG}/docs/validation.md")
    g.step(620, 4, "Use the measured pitch in millimetres")
    g.code(
        635, "python -m vista_lab depth --calibrate board --square-mm 20 --hold-out 2", size=10.2
    )
    g.body(
        690,
        "Replace 20 with your measurement. The last two pairs check the fit. Read report.pdf. Use rectification.json for raw views only after verifying the baseline.",
        lines=3,
    )


def build(path=DEST):
    g = Guide(path)
    for section in (
        cover,
        replay,
        source,
        python_setup,
        launch,
        controls,
        export,
        terminal,
        hand,
        video,
        plane,
        verify,
        offline,
        help_page,
        research,
        check,
    ):
        section(g)
    g.save()


if __name__ == "__main__":
    build()
    print(DEST)
