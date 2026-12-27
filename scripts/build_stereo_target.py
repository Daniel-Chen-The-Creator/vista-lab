"""Vector stereo chessboard, with an independent 50 mm print check."""

from pathlib import Path

from reportlab.lib.pagesizes import landscape, letter
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

from vista_lab.publication import BLACK, BLUE, BOLD, REGULAR, WHITE

OUT = Path(__file__).resolve().parents[1] / "output/pdf/VISTA-Lab-Stereo-Target.pdf"


def build(path=OUT):
    path.parent.mkdir(parents=True, exist_ok=True)
    w, h = landscape(letter)
    doc = canvas.Canvas(str(path), pagesize=(w, h), initialFontName=REGULAR, invariant=True)
    doc.setAuthor("VISTA Lab")
    doc.setCreator("VISTA Lab")
    doc.setTitle("VISTA Lab | Stereo calibration target")
    doc.setSubject("Ten by seven squares with a nominal edge length of twenty millimetres")
    doc.setFillColor(WHITE)
    doc.rect(0, 0, w, h, fill=1, stroke=0)
    pitch = 20 * mm
    start_x = (w - 10 * pitch) / 2
    start_y = (h - 7 * pitch) / 2
    doc.setFillColor(BLUE)
    doc.roundRect(46, h - 60, 97, 30, 15, stroke=0, fill=1)
    doc.setFillColor(BLACK)
    doc.setFont(BOLD, 14)
    doc.drawCentredString(94.5, h - 50, "VISTA Lab")
    doc.setFont(BOLD, 19)
    doc.drawString(160, h - 51, "Stereo calibration")
    doc.setFont(REGULAR, 12)
    doc.drawRightString(w - 46, h - 50, "9 x 6 inner corners     /     20 mm nominal pitch")
    for row in range(7):
        for col in range(10):
            if (row + col) % 2 == 0:
                doc.rect(
                    start_x + col * pitch, start_y + row * pitch, pitch, pitch, fill=1, stroke=0
                )
    doc.setFont(BOLD, 11)
    doc.drawString(46, 53, "Print at 100% on a flat sheet. Disable automatic scaling.")
    doc.setFont(REGULAR, 10.5)
    doc.drawString(
        46, 36, "Check both axes with a ruler. Use the measured square size in millimetres."
    )
    doc.setStrokeColor(BLACK)
    doc.setLineWidth(0.9)
    doc.line(w - 46 - 50 * mm, 45, w - 46, 45)
    for k in range(6):
        x = w - 46 - k * 10 * mm
        tick = 6 if k in (0, 5) else 3
        doc.line(x, 45 - tick, x, 45 + tick)
    doc.setFont(BOLD, 11)
    doc.drawRightString(w - 60 - 50 * mm, 41, "50 mm")
    doc.showPage()
    doc.save()


if __name__ == "__main__":
    build()
