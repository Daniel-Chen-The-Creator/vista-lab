"""Common vector typography and axes for the five experiment reports."""

from ..publication import BLACK, BLUE, BOLD, LEFT, RIGHT, SPAN, WHITE, Paper


def fmt(n, d=2):
    return "N/A" if n is None else f"{n:.{d}f}"


def percent(v):
    return "N/A" if v is None else f"{v:.1%}"


class ResearchPaper(Paper):
    def __init__(self, path, subject):
        super().__init__(path, f"VISTA Lab | {subject}", f"VISTA Lab    /    {subject}")

    def page(self, section, title, deck):
        super().page(section, title, deck)
        key = f"section-{self.number}"
        self.pdf.bookmarkPage(key)
        self.pdf.addOutlineEntry(title, key)

    def measures(self, items, top=196):
        width = SPAN / len(items)
        self.fill(LEFT, top, SPAN, 71)
        for i, (label, value) in enumerate(items):
            x = LEFT + i * width + 13
            self.text(x, top + 22, label, 10, BOLD, limit=width - 18)
            self.text(x, top + 53, value, 21, BOLD, limit=width - 17)
            if i:
                self.line(x - 13, top + 12, x - 13, top + 59, WHITE, 1.5)

    def plot(self, top, title, xlabel, series, *, height=116, limits=None):
        """Plot named (x, y) pairs with gaps. Missing estimates never become zeros."""
        left = LEFT + 40
        w = SPAN - 42
        self.text(LEFT, top, title, 13, BOLD, limit=SPAN)
        y0 = top + 25
        allpts = [(x, y) for _, pts in series for x, y in pts]
        low, high = limits or (min(x for x, _ in allpts), max(x for x, _ in allpts))
        numbers = [float(y) for _, y in allpts if y is not None and low <= _ <= high]
        ymin = min([0, *numbers])
        ymax = max([0, *numbers])
        if ymax <= ymin:
            ymax = ymin + 1

        def axis(v):
            return f"{v:.3g}" if abs(v) < 10 else f"{v:.0f}"

        def point(x, y):
            return left + w * (x - low) / max(high - low, 1e-9), y0 + height * (ymax - y) / (
                ymax - ymin
            )

        for i in range(3):
            y = ymin + (ymax - ymin) * i / 2
            yy = point(low, y)[1]
            self.line(left, yy, RIGHT, yy, BLUE, 1.2)
            self.text(left - 7, yy + 3, axis(y), 9, align="right")
        for i in range(5):
            x = low + (high - low) * i / 4
            if i and high == low:
                continue
            self.text(
                point(x, ymin)[0],
                y0 + height + 15,
                axis(x),
                9,
                align="right" if i == 4 else "center",
            )
        styles = [(BLACK, 1.55, ()), (BLACK, 1.1, (5, 3)), (BLACK, 1.3, (1.5, 2.5))]
        for i, (label, pts) in enumerate(series):
            color, weight, dash = styles[i % 3]
            segment = []

            def draw(segment, ink=color, thick=weight, pattern=dash):
                if len(segment) == 1:
                    self.circle(*segment[0], 1.8, ink)
                elif segment:
                    self.path(segment, ink, thick, pattern)

            for x, y in pts:
                if y is None or x < low or x > high:
                    draw(segment)
                    segment = []
                else:
                    segment.append(point(x, y))
            draw(segment)
            xx = LEFT + i * 113
            y = y0 + height + 36
            self.line(xx, y - 3, xx + 20, y - 3, color, weight, dash)
            self.text(xx + 26, y, label, 9.5, BOLD, limit=86)
        self.text(RIGHT, y0 + height + 36, xlabel, 9.5, align="right", limit=158)
        if not numbers:
            self.text(
                left + w / 2,
                y0 + height * 0.42,
                "No comparable observations",
                11,
                BOLD,
                align="center",
            )

    def notes(self, entries, top=193, step=101, *, size=11.5):
        for i, (heading, text) in enumerate(entries):
            pos = top + i * step
            self.line(LEFT, pos, RIGHT, pos, BLUE, 1.35)
            self.text(LEFT, pos + 24, heading, 14, BOLD, limit=SPAN)
            self.paragraph(LEFT, pos + 45, text, SPAN, size, 15.5, bottom=min(pos + step - 8, 728))

    def finish(self):
        self.save()
