import json
import stat
import zipfile

import pytest

from acdl.core.bundle import ReproducibilityBundle
from acdl.core.provenance import ProvenanceGraph


def archive(tmp_path):
    bundle = ReproducibilityBundle("safe", "run", tmp_path)
    bundle.add_content("1", "result.json", "results")
    return bundle.finalize(ProvenanceGraph(graph_id="g", campaign_id="safe", run_id="run"), "REM Typed replay only")


@pytest.mark.parametrize("name", ["../outside.txt", "/absolute.txt", "C:/escape.txt", "safe/../../escape", "unexpected.txt"])
def test_hostile_and_unmanifested_paths_rejected(tmp_path, name):
    original = archive(tmp_path)
    with zipfile.ZipFile(original, "a") as handle:
        handle.writestr(name, "malicious")
    assert not ReproducibilityBundle.verify_bundle_archive(original)[0]
    assert not (tmp_path.parent / "outside.txt").exists()


def test_duplicate_and_symlink_members_rejected(tmp_path):
    original = archive(tmp_path)
    with zipfile.ZipFile(original, "a") as handle:
        info = zipfile.ZipInfo("link")
        info.create_system = 3
        info.external_attr = (stat.S_IFLNK | 0o777) << 16
        handle.writestr(info, "/etc/passwd")
    assert not ReproducibilityBundle.verify_bundle_archive(original)[0]
    duplicate = archive(tmp_path / "duplicate")
    with zipfile.ZipFile(duplicate, "a") as handle:
        with pytest.warns(UserWarning, match="Duplicate name"):
            handle.writestr("result.json", "second value")
    assert not ReproducibilityBundle.verify_bundle_archive(duplicate)[0]


def test_missing_truncated_bomb_and_manifest_size_mismatch(tmp_path):
    original = archive(tmp_path)
    with zipfile.ZipFile(original) as incoming:
        records = [(info, incoming.read(info.filename)) for info in incoming.infolist()]
    missing = tmp_path / "missing.zip"
    wrong_size = tmp_path / "wrong_size.zip"
    with zipfile.ZipFile(missing, "w") as outgoing, zipfile.ZipFile(wrong_size, "w") as sizes:
        for info, content in records:
            if info.filename != "result.json":
                outgoing.writestr(info, content)
            if info.filename == "manifest.json":
                manifest = json.loads(content)
                manifest["entries"][0]["size_bytes"] += 1
                content = json.dumps(manifest).encode()
            sizes.writestr(info, content)
    assert not ReproducibilityBundle.verify_bundle_archive(missing)[0]
    assert not ReproducibilityBundle.verify_bundle_archive(wrong_size)[0]
    truncated = tmp_path / "truncated.zip"
    truncated.write_bytes(original.read_bytes()[:40])
    assert not ReproducibilityBundle.verify_bundle_archive(truncated)[0]
    bomb = tmp_path / "bomb.zip"
    with zipfile.ZipFile(bomb, "w", zipfile.ZIP_DEFLATED) as handle:
        handle.writestr("bomb", b"0" * 2_000_000)
    assert not ReproducibilityBundle.verify_bundle_archive(bomb)[0]


def test_bundle_creation_no_overwrite_and_unsafe_write_rejected(tmp_path):
    bundle = ReproducibilityBundle("campaign", "run", tmp_path)
    with pytest.raises(ValueError):
        bundle.add_content("bad", "../escape", "bad")
    with pytest.raises(FileExistsError):
        ReproducibilityBundle("campaign", "run", tmp_path)
    with pytest.raises(ValueError):
        ReproducibilityBundle("../../escape", "run", tmp_path)
