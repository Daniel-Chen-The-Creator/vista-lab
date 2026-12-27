"""Regression checks for the public evidence and its link to report values."""

import json
import shlex
from pathlib import Path

import pandas as pd
from pypdf import PdfReader
from pypdf.generic import ContentStream

from vista_lab import __version__
from vista_lab.cli import parser
from vista_lab.db import Store
from vista_lab.hand.evaluation import challenge_gate, evaluate_batch
from vista_lab.hand.files import read_pair
from vista_lab.hand.importer import import_pair
from vista_lab.hand.validation import EXPECTED, validate_file

ROOT = Path(__file__).resolve().parents[1]
PDF = ROOT / "output/pdf"
EXAMPLES = ROOT / "examples"


def test_pdf_identity_and_palette():
    required = {
        "Research-Plan": 9,
        "Video-Evaluation": 2,
        "Multi-Target": 2,
        "Synchronized-Replay": 2,
        "Parameter-Search": 2,
        "Transfer-Check": 2,
        "Stereo-Tracking": 2,
        "Stereo-Validation": 2,
        "Outstanding-Work": 4,
        "Field-Validation": 9,
        "Tracking-Study": 9,
        "Association-Study": 2,
        "Calibration-Target": 1,
        "Stereo-Target": 1,
        "Hand-Simulation": 5,
        "Experiment": 4,
        "Demonstration": 2,
        "Research-Collection": 31,
        "Installation-and-Run-Guide": 16,
    }
    for art, count in required.items():
        pdf = PdfReader(PDF / ("VISTA-Lab-" + art + ".pdf"))
        assert len(pdf.pages) == count and pdf.metadata.author == "VISTA Lab"
        for page in pdf.pages:
            content = page.extract_text()
            assert "VISTA Lab" in content
            assert set(c for c in content if ord(c) > 127) <= set("ΔᵢΣ√²–")
            assert not any(
                bad in content
                for bad in ["/workspace/", "localhost", "VISTA-DEV-001", "�", "undefined", "NaN"]
            )
            for values, cmd in ContentStream(page.get_contents(), pdf).operations:
                if cmd in (b"rg", b"RG"):
                    assert tuple(round(float(v) * 255) for v in values) in {
                        (0, 0, 0),
                        (255, 255, 255),
                        (183, 223, 255),
                    }
                assert cmd not in (b"k", b"K", b"g", b"G")
            for font in page["/Resources"]["/Font"].get_object().values():
                assert "/FontFile2" in font.get_object()["/FontDescriptor"]


def test_hand_data_cross_check(tmp_path):
    published = json.loads((EXAMPLES / "hand-study.json").read_text())
    assert challenge_gate() == published["trials"]
    assert [r["intents"] for r in published["trials"]] == [1] + [0] * 8
    assert published["vision"] == validate_file(EXAMPLES / "hand-events.jsonl")
    contract = json.loads((ROOT / "src/vista_lab/hand/event.schema.json").read_text())
    assert EXPECTED == set(contract["required"]) == set(contract["properties"])
    with Store(tmp_path / "hand.db") as store:
        batch = import_pair(store, read_pair())
        assert evaluate_batch(store, batch["batch_id"]) == published["fixture"]
    data = published["public"]
    report = PdfReader(PDF / "VISTA-Lab-Hand-Simulation.pdf")
    assert f"{data['trace_rows']:,}" in report.pages[3].extract_text()
    assert f"{data['audit']['max_hold_difference']:.4f}" in report.pages[3].extract_text()
    assert (
        f"{data['modes']['M1']['cycle_means']['held_permille']['mean']:.2f}"
        in report.pages[2].extract_text()
    )


def test_frozen_study_tables_and_paper():
    root = EXAMPLES / "benchmark"
    config = json.loads((ROOT / "configs/benchmark.json").read_text())
    assert config == json.loads((root / "protocol.json").read_text())
    manifest = json.loads((root / "manifest.json").read_text())
    assert manifest["complete"] and manifest["config"] == config and len(manifest["runs"]) == 35
    sequences = pd.read_csv(root / "sequences.csv")
    assert len(sequences) == 105
    assert set(sequences.run_id) == {r["run_id"] for r in manifest["runs"]}
    by_scene = pd.read_csv(root / "by-scene.csv")
    paper = PdfReader(PDF / "VISTA-Lab-Tracking-Study.pdf")
    for row in by_scene.query("metric=='common_rmse_px'").itertuples():
        assert row.valid_sequences == 5
        assert f"{row.mean:.2f} ({row.sd:.2f})" in paper.pages[2].extract_text()
    pairs = pd.read_csv(EXAMPLES / "association.csv")
    followup = PdfReader(PDF / "VISTA-Lab-Association-Study.pdf")
    assert len(pairs) == 20
    assert f"{pairs.delta_px.mean():.3f}" in followup.pages[0].extract_text()


def test_installation_guide_links_and_commands():
    """Keep the standalone guide usable after future document and CLI edits."""
    manual = PdfReader(PDF / "VISTA-Lab-Installation-and-Run-Guide.pdf")
    count = len(manual.pages)
    assert [manual.get_destination_page_number(k) for k in manual.outline] == list(range(count))
    destinations = []
    external = set()
    commands = set()
    cli = parser()
    prefix = "python -m vista_lab "
    for page_idx, page in enumerate(manual.pages):
        for entry in page.get("/Annots", []):
            link = entry.get_object()
            assert link["/Subtype"] == "/Link"
            if "/Dest" in link:
                target = manual.get_page_number(link["/Dest"][0].get_object())
                destinations.append((page_idx, target))
            else:
                assert link["/A"]["/S"] == "/URI"
                uri = link["/A"]["/URI"]
                assert uri.startswith("https://")
                external.add(uri)
        for line in page.extract_text().splitlines():
            if line.startswith(prefix) and line != prefix + "--version":
                # Parse only. No shell, camera, server or network call is needed.
                args = cli.parse_args(shlex.split(line.removeprefix(prefix)))
                commands.add(args.task)
    assert {target for source, target in destinations if source == 0} == set(range(1, count))
    assert all((source, 0) in destinations for source in range(1, count))
    assert {u.rsplit("/", 1)[-1] for u in external} >= {
        f"v{__version__}.zip",
        "VISTA-Lab-Stereo-Target.pdf",
        "VISTA-Lab-Field-Validation.pdf",
        "VISTA-Lab-Replay.html",
        "VISTA-Lab-Synthetic-Hand.zip",
        "VISTA-Lab-Calibration-Target.pdf",
    }
    assert {
        "ui",
        "demo",
        "audit",
        "report",
        "analyze",
        "calibrate",
        "benchmark",
        "association",
        "repeat",
        "validate-events",
        "hand-demo",
        "review",
        "multi",
        "sync",
        "tune",
        "depth",
    } <= commands
    assert "study.json" in manual.pages[14].extract_text()
    assert __version__ in manual.pages[0].extract_text()


def test_field_links_measures_and_source_tables():
    root = EXAMPLES / "validation"
    paper = PdfReader(PDF / "VISTA-Lab-Field-Validation.pdf")
    assert [paper.get_destination_page_number(dest) for dest in paper.outline] == list(range(9))
    pages = [p.extract_text() for p in paper.pages]
    links = [link.get_object()["/A"]["/URI"] for p in paper.pages for link in p.get("/Annots", [])]
    assert len(links) == 15
    for link in links:
        assert link.startswith("https://")
        if "/vista-lab/blob/" in link:
            relative = link.split("/vista-lab/blob/")[1].split("/", 1)[1]
            assert (ROOT / relative).is_file()

    def read(key):
        return json.loads((root / f"{key}.json").read_text())

    clips = read("tracking")["clips"]
    assert f"{sum(c['frames'] for c in clips):,}" in pages[0]
    for clip in clips:
        assert f"{clip['change_px']:+.4f}" in pages[1]
        assert f"{clip['hits_after_initialisation']['initialised']['hit_rate']:.1%}" in pages[2]
    for clip in read("occlusion")["clips"]:
        for key in ("motion", "last"):
            assert f"{clip[key]['idf1']:.2%}" in pages[3]
    assert f"{read('clock')['camera_to_scan']['p95_abs_ms']:.3f}" in pages[4]
    assert f"{read('rig')['summary']['median_after_px']:.3f} px" in pages[5]
    groups = read("range")["summary"]
    assert f"{groups['all']['reference']:,}" in pages[6]
    assert f"{groups['speed_under_5']['p95_abs_m']:.3f}" in pages[7]
    assert "No actuator was operated" in pages[8]
    platforms = read("platforms")
    mac = platforms["mac_offline_run"]
    assert mac["url"] in links
    for key in ("application_tests", "browser_tests"):
        assert str(mac[key]["passed"]) in pages[8]
    assert mac["check"]["camera"] == {"status": "not requested"}
    assert mac["check"]["studies"] == platforms["installed_tests"]["linux"]["studies"]
    assert (
        platforms["installed_tests"]["linux"]["studies"]
        == platforms["installed_tests"]["hosted_mac"]["studies"]
    )
