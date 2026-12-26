"""Bind the six English papers with PDF bookmarks, retaining their original pagination."""

from pathlib import Path

from pypdf import PdfReader, PdfWriter

ROOT = Path(__file__).resolve().parents[1] / "output/pdf"
SECTIONS = [
    ("Research-Plan", "Research plan and experimental protocol"),
    ("Tracking-Study", "Jitter, delay and motion prediction"),
    ("Association-Study", "Identity after a crossing"),
    ("Experiment", "Single-target tracking experiment"),
    ("Hand-Simulation", "From visual tracking to simulated intent"),
    ("Demonstration", "Demonstration and oral review"),
]


def collect():
    writer = PdfWriter()
    for filename, label in SECTIONS:
        part = PdfReader(ROOT / f"VISTA-Lab-{filename}.pdf")
        writer.append(part, outline_item=label)
    writer.add_metadata(
        {
            "/Title": "VISTA Lab | Research collection",
            "/Author": "VISTA Lab",
            "/Creator": "VISTA Lab",
            "/Subject": "Vision-based Intelligent Sensing, Tracking and Analysis",
        }
    )
    writer.page_mode = "/UseOutlines"
    dest = ROOT / "VISTA-Lab-Research-Collection.pdf"
    writer.write(dest)
    return dest


if __name__ == "__main__":
    print(collect())
