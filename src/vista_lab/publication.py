"""Letter-sized academic publications. Coordinates are points measured from the top."""

import math
from pathlib import Path

from matplotlib import get_data_path
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import letter
from reportlab.pdfbase.pdfmetrics import registerFont, stringWidth
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

BLACK = HexColor("#000000")
WHITE = HexColor("#FFFFFF")
BLUE = HexColor("#B7DFFF")
REGULAR = "LiberationSans"
BOLD = "LiberationSans-Bold"
MONO = "DejaVuSansMono"
_DIR = Path(__file__).parent / "fonts"
registerFont(TTFont(REGULAR, str(_DIR / "LiberationSans-Regular.ttf")))
registerFont(TTFont(BOLD, str(_DIR / "LiberationSans-Bold.ttf")))
registerFont(TTFont(MONO, str(Path(get_data_path()) / "fonts/ttf/DejaVuSansMono.ttf")))
W, H = letter
LEFT, RIGHT = 46, W - 46
SPAN = RIGHT - LEFT


class Paper:
    """A small vector layout system. Fail the build on text or margin overflow."""

    def __init__(self, path: Path, title: str, slug: str):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.pdf = canvas.Canvas(
            str(path), pagesize=letter, pageCompression=1, initialFontName=REGULAR
        )
        self.pdf.setAuthor("VISTA Lab")
        self.pdf.setCreator("VISTA Lab")
        self.pdf.setTitle(title)
        self.pdf.setSubject("Vision-based Intelligent Sensing, Tracking and Analysis")
        self.slug = slug
        self.number = 0

    def text(self, x, y, text, size=11, font=REGULAR, *, color=BLACK, align="left", limit=None):
        text = str(text)
        length = stringWidth(text, font, size)
        if align == "right":
            x -= length
        if align == "center":
            x -= length / 2
        if (
            (limit is not None and length > limit + 0.2)
            or x < 0
            or x + length > W + 0.1
            or y > H - 3
        ):
            raise ValueError(
                f"Text out of bounds on page {self.number} at {x:.1f}, {y:.1f}, width {length:.1f}: {text}"
            )
        self.pdf.setFillColor(color)
        self.pdf.setFont(font, size)
        self.pdf.drawString(x, H - y, text)

    def paragraph(
        self, x, y, text, width=SPAN, size=11, leading=16, font=REGULAR, *, bottom=None, color=BLACK
    ):
        line = ""
        for word in text.split():
            trial = (line + " " + word).strip()
            if line and stringWidth(trial, font, size) > width:
                self.text(x, y, line, size, font, limit=width, color=color)
                y += leading
                line = word
            else:
                line = trial
        if line:
            self.text(x, y, line, size, font, limit=width, color=color)
        if bottom is not None and y > bottom:
            raise ValueError(f"Block extends to {y} beyond {bottom} on page {self.number}: {text}")
        return y

    def line(self, x1, y1, x2, y2, color=BLACK, width=1, dash=()):
        self.pdf.setStrokeColor(color)
        self.pdf.setLineWidth(width)
        self.pdf.setDash(list(dash))
        self.pdf.line(x1, H - y1, x2, H - y2)
        self.pdf.setDash([])

    def fill(self, x, y, w, h, color=BLUE):
        self.pdf.setFillColor(color)
        self.pdf.rect(x, H - y - h, w, h, stroke=0, fill=1)

    def circle(self, x, y, r, fill=BLACK, stroke=None, weight=1):
        if fill:
            self.pdf.setFillColor(fill)
        if stroke:
            self.pdf.setStrokeColor(stroke)
            self.pdf.setLineWidth(weight)
        self.pdf.circle(x, H - y, r, stroke=int(stroke is not None), fill=int(fill is not None))

    def path(self, points, color=BLACK, width=1.5, dash=()):
        if len(points) < 2:
            return
        p = self.pdf.beginPath()
        p.moveTo(points[0][0], H - points[0][1])
        for x, y in points[1:]:
            p.lineTo(x, H - y)
        self.pdf.setLineWidth(width)
        self.pdf.setStrokeColor(color)
        self.pdf.setDash(list(dash))
        self.pdf.drawPath(p)
        self.pdf.setDash([])

    def arrow(self, x1, y1, x2, y2):
        self.line(x1, y1, x2, y2, width=1.3)
        a = math.atan2(y2 - y1, x2 - x1)
        for delta in [-0.53, 0.53]:
            self.line(x2, y2, x2 - 6 * math.cos(a + delta), y2 - 6 * math.sin(a + delta), width=1.3)

    def page(self, section, title, deck):
        self.next_page()
        self.text(LEFT, 40, "VISTA Lab", 12, BOLD)
        self.text(RIGHT, 40, section, 10, BOLD, align="right")
        self.line(LEFT, 54, RIGHT, 54, BLUE, 2)
        self.text(LEFT, 110, title, 33, BOLD, limit=SPAN)
        self.paragraph(LEFT, 144, deck, size=14, leading=19, bottom=185)
        self.footer()

    def next_page(self):
        if self.number:
            self.pdf.showPage()
        self.number += 1

    def footer(self):
        self.line(LEFT, 743, RIGHT, 743, BLACK, 0.55)
        self.text(LEFT, 764, self.slug, 9)
        self.text(RIGHT, 764, f"{self.number:02d}", 10, BOLD, align="right")

    def block(self, y, title, body, bottom, *, x=LEFT, width=SPAN):
        self.text(x, y, title, 15, BOLD, limit=width)
        self.paragraph(x, y + 22, body, width, 11, 15.5, bottom=bottom)

    def table(self, y, headers, rows, widths, *, height=29, size=10, first_left=True):
        if abs(sum(widths) - SPAN) > 0.5:
            raise ValueError("Column widths must add up to the text width")
        self.fill(LEFT, y, SPAN, height)
        for i, row in enumerate([headers, *rows]):
            left = LEFT
            if len(row) != len(widths):
                raise ValueError("Unexpected column count")
            for j, (value, w) in enumerate(zip(row, widths, strict=True)):
                align = "left" if (first_left and j == 0) else "right"
                self.text(
                    left + 8 if align == "left" else left + w - 8,
                    y + (i + 0.5) * height + size * 0.34,
                    value,
                    size,
                    BOLD if i == 0 else REGULAR,
                    align=align,
                    limit=w - 15,
                )
                left += w
            if i:
                self.line(LEFT, y + (i + 1) * height, RIGHT, y + (i + 1) * height, BLACK, 0.36)
        return y + (len(rows) + 1) * height

    def save(self):
        self.pdf.save()
