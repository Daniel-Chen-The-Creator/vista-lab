"""Mac installation inputs are verifiable without running foreign binaries."""

import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

import pytest
from packaging.requirements import Requirement
from packaging.tags import compatible_tags, cpython_tags, mac_platforms
from packaging.utils import canonicalize_name, parse_wheel_filename

ROOT = Path(__file__).resolve().parents[1]


def test_pinned_wheels_cover_targets():
    inventory = json.loads((ROOT / "configs/macos-wheels.json").read_text())
    declared = [
        Requirement(r)
        for r in (ROOT / "requirements.txt").read_text().splitlines()
        if r and not r.lstrip().startswith("#")
    ]
    expected = [*declared, Requirement("setuptools==84.2.1"), Requirement("wheel==0.48.0")]
    assert set(inventory["wheels"]) == {"arm64", "x86_64"}
    for arch, wheels in inventory["wheels"].items():
        platforms = list(mac_platforms((13, 0), arch))
        tags = set(cpython_tags((3, 11), abis=["cp311"], platforms=platforms)) | set(
            compatible_tags((3, 11), interpreter="cp311", platforms=platforms)
        )
        versions = {}
        for name, info in wheels.items():
            dist, ver, _, allowed = parse_wheel_filename(name)
            assert tags & allowed
            assert info["bytes"] > 0 and len(bytes.fromhex(info["sha256"])) == 32
            versions[dist] = ver
        assert len(wheels) == len(versions) == len(expected)
        assert all(versions[canonicalize_name(req.name)] in req.specifier for req in expected)


def test_cache_verification_rejects_mixed_and_modified_content(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    from verify_mac_cache import verify

    path = tmp_path / "a.whl"
    with ZipFile(path, "w") as archive:
        archive.writestr("tiny.py", b"ok")
    content = path.read_bytes()
    data = {
        "wheels": {
            "arm64": {
                "a.whl": {"bytes": len(content), "sha256": hashlib.sha256(content).hexdigest()}
            }
        }
    }
    assert verify(tmp_path, "arm64", data) == 1
    path.write_bytes(content[:-1] + b"x")
    with pytest.raises(ValueError, match="Checksum"):
        verify(tmp_path, "arm64", data)
    path.write_bytes(content[:-1])
    with pytest.raises(ValueError, match="size"):
        verify(tmp_path, "arm64", data)
    (tmp_path / "extra.whl").touch()
    with pytest.raises(ValueError, match="Unexpected"):
        verify(tmp_path, "arm64", data)
