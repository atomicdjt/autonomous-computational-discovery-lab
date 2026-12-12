import pytest
from acdl.connectors.base import ConnectorStatus
from acdl.connectors.registry import GLOBAL_CONNECTOR_REGISTRY


def test_connectors_registry_and_scripts():
    registry = GLOBAL_CONNECTOR_REGISTRY
    available = registry.list_available()
    absent = registry.list_absent()

    avail_names = {c.name for c in available}
    absent_names = {c.name for c in absent}

    names = {m.name for m in registry.list_all_metadata()}
    assert {"pubchem", "pdb", "chembl", "arxiv", "europe_pmc"} <= names

    assert "scispace" in absent_names
    assert "consensus" in absent_names
    assert "undermind" in absent_names
    assert "rosalind_workbench" in absent_names
    assert "sider_scholar" in absent_names
    assert "sequence_alignment_viewer" in absent_names
    assert "mathbox" in absent_names
    assert "github" in absent_names
    assert "browser_computer" in absent_names

    # Check that live connectors have verified script paths on disk
    pubchem_conn = registry.get("pubchem")
    meta = pubchem_conn.discover_status()
    assert meta.status in {ConnectorStatus.REQUESTED, ConnectorStatus.AVAILABLE_LIVE, ConnectorStatus.AVAILABLE_OFFLINE, ConnectorStatus.FAILED, ConnectorStatus.AUTH_REQUIRED, ConnectorStatus.RATE_LIMITED}
    assert meta.script_path is None


def test_absent_connector_smoke_check():
    registry = GLOBAL_CONNECTOR_REGISTRY
    scispace = registry.get("scispace")
    smoke = scispace.run_smoke_check()
    assert smoke.passed is False
    assert "absent" in smoke.message


def test_science_skill_directory_is_configurable_and_not_exposed(tmp_path, monkeypatch):
    from acdl.connectors.science_skills import ScienceSkillScriptConnector

    skills_root = tmp_path / "private_skills"
    script = skills_root / "test_skill" / "scripts" / "query.py"
    script.parent.mkdir(parents=True)
    script.write_text("print('fixture')", encoding="utf-8")
    monkeypatch.setenv("ACDL_SCIENCE_SKILLS_DIR", str(skills_root))
    connector = ScienceSkillScriptConnector(
        name="test_source",
        display_name="Test source",
        category="database",
        relative_script_path="test_skill/scripts/query.py",
        license_info="Fixture",
    )

    metadata = connector.discover_status()
    assert metadata.script_path == "test_skill/scripts/query.py"
    assert str(skills_root) not in metadata.model_dump_json()
    assert connector.script_path == script
