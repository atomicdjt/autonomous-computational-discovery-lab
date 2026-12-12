import json
from pathlib import Path
import tempfile
import zipfile

from acdl.core.bundle import ReproducibilityBundle
from acdl.core.provenance import (
    PROVActivityType,
    PROVEntityType,
    ProvenanceGraph,
    get_environment_fingerprint,
    hash_content_sha256,
)


def test_hash_content_sha256():
    h1 = hash_content_sha256("test_content")
    assert len(h1) == 64
    h2 = hash_content_sha256("test_content")
    assert h1 == h2


def test_environment_fingerprint():
    fp = get_environment_fingerprint()
    assert "os" in fp
    assert "python_version" in fp
    assert "ase" in fp["libraries"]
    assert "rdkit" in fp["libraries"]


def test_provenance_graph_w3c_export():
    prov = ProvenanceGraph(graph_id="graph_01", campaign_id="camp_01", run_id="run_01")
    ag = prov.add_agent("agent_ase", name="ASE EMT", version="3.29.0")
    ent = prov.add_entity("deck_01", PROVEntityType.INPUT_DECK, label="Input Deck", sha256="abc123")
    act = prov.add_activity(
        "act_01",
        PROVActivityType.EQUATION_OF_STATE_FIT,
        label="EOS Fit",
        started_at_utc="2026-10-14T10:00:00Z",
        used_entities=[ent.id],
        associated_agent_id=ag.id,
    )

    prov_dict = prov.to_w3c_prov_dict()
    assert "prefix" in prov_dict
    assert "entity" in prov_dict
    assert "activity" in prov_dict
    assert "agent" in prov_dict
    assert "used" in prov_dict
    assert "wasAssociatedWith" in prov_dict
    assert "acdl:agent_ase" in prov_dict["agent"]
    assert "acdl:deck_01" in prov_dict["entity"]
    assert "acdl:act_01" in prov_dict["activity"]


def test_reproducibility_bundle_assembly_and_manifest():
    with tempfile.TemporaryDirectory() as tmp_dir:
        base_dir = Path(tmp_dir)
        bundle = ReproducibilityBundle(campaign_id="camp_01", run_id="run_01", base_dir=base_dir)

        # Add input deck and result
        entry1 = bundle.add_content("x = 1\ny = 2\n", "decks/calc.py", role="input_deck")
        assert len(entry1.sha256) == 64
        assert entry1.role == "input_deck"

        # Finalize with prov graph
        prov = ProvenanceGraph(graph_id="graph_01", campaign_id="camp_01", run_id="run_01")
        prov.add_agent("agent_test", name="TestAgent")
        zip_path = bundle.finalize(prov, replay_command="acdl replay")

        assert zip_path.is_file()
        assert zip_path.suffix == ".zip"

        # Inspect zip contents
        with zipfile.ZipFile(zip_path, "r") as zf:
            names = zf.namelist()
            assert any("manifest.json" in n for n in names)
            assert any("w3c_prov.json" in n for n in names)
            assert any("decks/calc.py" in n for n in names)
            assert any("replay.bat" in n for n in names)

        # Verify bundle cryptographically
        valid, report = ReproducibilityBundle.verify_bundle_archive(zip_path)
        assert valid is True
        assert report["manifest_verified"] is True
        assert report["prov_verified"] is True
        assert report["replay_verified"] is True
        assert len(report["corrupted_files"]) == 0


def test_verify_bundle_detects_tampered_archive():
    with tempfile.TemporaryDirectory() as tmp_dir:
        base_dir = Path(tmp_dir)
        bundle = ReproducibilityBundle(campaign_id="camp_tamper", run_id="run_01", base_dir=base_dir)
        bundle.add_content("original_content = True\n", "decks/calc.py", role="input_deck")
        prov = ProvenanceGraph(graph_id="graph_02", campaign_id="camp_tamper", run_id="run_01")
        zip_path = bundle.finalize(prov, replay_command="acdl replay")

        # Now deliberately tamper with a file inside the zip
        tampered_zip = base_dir / "tampered.zip"
        with zipfile.ZipFile(zip_path, "r") as zf_in, zipfile.ZipFile(tampered_zip, "w") as zf_out:
            for item in zf_in.infolist():
                content = zf_in.read(item.filename)
                if "calc.py" in item.filename:
                    content = b"tampered_content = False\n"  # Alter content
                zf_out.writestr(item, content)

        # Verification must reject the tampered bundle!
        valid, report = ReproducibilityBundle.verify_bundle_archive(tampered_zip)
        assert valid is False
        assert any("calc.py" in f for f in report["corrupted_files"])
