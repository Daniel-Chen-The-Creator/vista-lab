"""A short, evidence-based presentation and five questions for an oral review."""

from pathlib import Path

from vista_lab.publication import BLUE, BOLD, LEFT, RIGHT, SPAN, Paper

DEST = Path(__file__).resolve().parents[1] / "output/pdf/VISTA-Lab-Demonstration.pdf"

TALK = [
    (
        "00–12 s",
        "Research question",
        "How much positional jitter can smoothing remove, and how much delay does it introduce when a moving target reverses direction? VISTA Lab tests this with synthetic images.",
    ),
    (
        "12–27 s",
        "Replay the occlusion",
        "The orange marks are measured centres. At frame 74 the ball is hidden. The Kalman estimate continues without a new measurement. At frame 78 the detector reacquires the ball.",
    ),
    (
        "27–43 s",
        "Compare the estimators",
        "All three estimators receive the same detections. On the 203 common frames of this run, radial RMSE was 2.345 pixels for raw detection, 7.958 for exponential smoothing and 1.668 for Kalman.",
    ),
    (
        "43–60 s",
        "Explain the trade-off",
        "Across five stationary sequences, exponential smoothing cut jitter by 59 percent and Kalman by 37 percent. At a reversal, their mean peak delays were 40 and 13 milliseconds, respectively.",
    ),
    (
        "60–74 s",
        "Inspect a failure",
        "The primary tracker sometimes followed the other disc after a crossing. A separate motion-history test corrected two of twenty cases. The other eighteen were unchanged.",
    ),
    (
        "74–90 s",
        "Demonstrate the interface",
        "Five consecutive observations produced one simulated intent at frame 99. The hand data use a separate clock. The software was developed with AI assistance. This demonstration makes no claim about physical grasping.",
    ),
]

QUESTIONS = [
    (
        "Why compare jitter and RMSE separately?",
        "Jitter measures scatter about the estimated mean. A constant offset produces low jitter but a large reference error. Radial RMSE includes bias and variation. Common frames make method comparisons fair, while coverage reveals when a method is silent.",
    ),
    (
        "How does the estimator handle missing data?",
        "The Kalman model advances position using velocity and actual elapsed time. Its uncertainty grows without a measurement. EMA holds its last position. After 350 ms without a detection, both discard the previous state. Reacquisition starts a new estimate after expiry.",
    ),
    (
        "How is a forecast scored without looking ahead?",
        "Issue the forecast from the current state. Later, match the nearest future frame within 17 ms of the requested time. Exclude unmatched and out-of-range targets. Compare against holding the current estimate using identical origins. Summarize by whole sequence.",
    ),
    (
        "What does a homography establish?",
        "Four or more well-distributed point pairs can define a plane mapping. Validate it on separate points. The synthetic check tests the algorithm, while camera movement, lens distortion and off-plane targets require new checks. A single plane cannot recover depth.",
    ),
    (
        "Why does a mock intent say nothing about retention?",
        "The gate verifies a sequence of image measurements. A simulated contact flag comes from another clock and model. Physical retention requires independent contact and slip measurements, time alignment and a defined observation interval after external support is removed.",
    ),
]


def build(path=DEST):
    p = Paper(
        path,
        "VISTA Lab | Demonstration and oral review",
        "VISTA Lab    /    Demonstration and oral review",
    )
    p.page(
        "01   Spoken outline",
        "A 90-second demonstration",
        "Use the seed 42 replay, the paired study and the separate hand simulation. The suggested timing includes transitions between views.",
    )
    for i, (time, title, text) in enumerate(TALK):
        top = 211 + 86 * i
        p.line(LEFT, top - 20, RIGHT, top - 20, BLUE, 1.25)
        p.text(LEFT, top, time, 11, BOLD)
        p.text(LEFT + 85, top, title, 13, BOLD)
        p.paragraph(LEFT + 85, top + 19, text, SPAN - 85, size=10.8, leading=14, bottom=top + 53)
    p.page(
        "02   Oral review",
        "Five technical questions",
        "Explain the reasoning in your own words. Be prepared to identify which evidence is synthetic and which measurements still require personal verification.",
    )
    for i, (question, response) in enumerate(QUESTIONS):
        y = 211 + 105 * i
        p.fill(LEFT, y - 16, 27, 23, BLUE)
        p.text(LEFT + 13.5, y, f"{i + 1:02d}", 10.5, BOLD, align="center")
        p.text(LEFT + 42, y, question, 13, BOLD, limit=SPAN - 42)
        p.paragraph(LEFT + 42, y + 22, response, SPAN - 42, 11, 15, bottom=y + 72)
    p.save()


if __name__ == "__main__":
    build()
    print(DEST)
