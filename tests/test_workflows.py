from pathlib import Path
import tempfile
import pytest

from acdl.core.state_machine import WorkflowState
from acdl.workflows.materials_campaign import MaterialsCampaignConfig, MaterialsCampaignRunner
from acdl.workflows.molecular_campaign import MolecularCampaignConfig, MolecularCampaignRunner


def test_materials_campaign_end_to_end():
    with tempfile.TemporaryDirectory() as tmp_dir:
        config = MaterialsCampaignConfig(
            campaign_id="test_mat_01",
            element="Cu",
            crystal_structure="fcc",
            lattice_guess=3.6,
            strain_range=0.03,
            points=5,
            workspace_dir=Path(tmp_dir),
        )
        runner = MaterialsCampaignRunner(config)
        res = runner.run()

        assert res.state == WorkflowState.COMPLETED
        assert res.eos_result is not None
        assert 3.55 <= res.eos_result.equilibrium_lattice_constant_ang <= 3.65
        assert res.bundle_path is not None
        assert Path(res.bundle_path).is_file()
        assert len(res.properties) == 3


def test_molecular_campaign_end_to_end():
    with tempfile.TemporaryDirectory() as tmp_dir:
        config = MolecularCampaignConfig(
            campaign_id="test_mol_01",
            smiles="CC(=O)Oc1ccccc1C(=O)O",
            name="Aspirin",
            num_conformers=3,
            random_seed=42,
            workspace_dir=Path(tmp_dir),
        )
        runner = MolecularCampaignRunner(config)
        res = runner.run()

        assert res.state == WorkflowState.COMPLETED
        assert res.molecular_result is not None
        assert res.molecular_result.canonical_smiles == "CC(=O)Oc1ccccc1C(=O)O"
        assert res.bundle_path is not None
        assert Path(res.bundle_path).is_file()
        assert len(res.properties) == 3


def test_materials_campaign_blocked_on_unsupported_element():
    with tempfile.TemporaryDirectory() as tmp_dir:
        config = MaterialsCampaignConfig(
            campaign_id="test_mat_fe",
            element="Fe",  # Unsupported in ASE EMT
            crystal_structure="fcc",
            workspace_dir=Path(tmp_dir),
        )
        runner = MaterialsCampaignRunner(config)
        res = runner.run()

        # Must cleanly block without unhandled exception crashing runner
        assert res.state == WorkflowState.BLOCKED
        assert res.blocker_message is not None
        assert "applicability domain" in res.blocker_message.lower()


def test_molecular_campaign_blocked_on_invalid_smiles():
    with tempfile.TemporaryDirectory() as tmp_dir:
        config = MolecularCampaignConfig(
            campaign_id="test_mol_invalid",
            smiles="INVALID_SMILES_STRING",
            name="BadMol",
            workspace_dir=Path(tmp_dir),
        )
        runner = MolecularCampaignRunner(config)
        res = runner.run()

        # Must cleanly block without crashing
        assert res.state == WorkflowState.BLOCKED
        assert res.blocker_message is not None
        assert "could not be parsed" in res.blocker_message.lower()


def test_molecular_campaign_inconclusive_on_unparameterized_metal():
    with tempfile.TemporaryDirectory() as tmp_dir:
        config = MolecularCampaignConfig(
            campaign_id="test_mol_cisplatin",
            smiles="N.N.Cl[Pt]Cl",
            name="Cisplatin",
            num_conformers=2,
            workspace_dir=Path(tmp_dir),
        )
        runner = MolecularCampaignRunner(config)
        res = runner.run()

        # Due to MMFF94 coverage and steric clashes in Pt complex, state must be INCONCLUSIVE
        assert res.state == WorkflowState.INCONCLUSIVE
        assert res.molecular_result is not None
        assert len(res.properties) == 2
        assert all(p.name != "lowest_optimized_mmff94_potential_energy" for p in res.properties)
