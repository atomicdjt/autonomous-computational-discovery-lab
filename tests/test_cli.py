from typer.testing import CliRunner
from acdl.cli import app

runner = CliRunner()


def test_cli_status():
    result = runner.invoke(app, ["status"])
    assert result.exit_code == 0
    assert "ACDL Scientific Platform Status" in result.stdout
    assert "ase_emt" in result.stdout
    assert "PENDING" in result.stdout


def test_cli_smoke():
    result = runner.invoke(app, ["smoke"])
    assert result.exit_code == 0
    assert "Engine Smoke Check Results" in result.stdout
    assert "ase_emt" in result.stdout
    assert "PASS" in result.stdout


def test_cli_materials_run():
    result = runner.invoke(app, ["materials", "run", "--element", "Cu", "--points", "5", "--campaign-id", "test_cli_mat"])
    assert result.exit_code == 0
    assert "Campaign Completed with State: COMPLETED" in result.stdout
    assert "Equilibrium Lattice Constant" in result.stdout


def test_cli_molecular_run():
    result = runner.invoke(app, ["molecular", "run", "--smiles", "CC(=O)Oc1ccccc1C(=O)O", "--name", "Aspirin", "--conformers", "2", "--campaign-id", "test_cli_mol"])
    assert result.exit_code == 0
    assert "Campaign Completed with State: COMPLETED" in result.stdout
    assert "Aspirin" in result.stdout


def test_cli_benchmark_mdforge():
    result = runner.invoke(app, ["benchmark", "mdforge"])
    assert result.exit_code == 0
    assert "Bromantane" in result.stdout
    assert "IMPORTED_LITERATURE_RESULT" in result.stdout


def test_cli_wetlab_status():
    result = runner.invoke(app, ["wetlab", "status"])
    assert result.exit_code == 0
    assert "PENDING" in result.stdout


def test_cli_molecular_openmm():
    result = runner.invoke(app, ["molecular", "openmm", "--steps", "50", "--platform", "Reference"])
    # Energy fell, but 50 iterations do not meet the stated RMS-force tolerance.
    # This is a real inconclusive numerical outcome, not a completed convergence claim.
    assert result.exit_code == 3
    assert "Starting OpenMM Minimization" in result.stdout
    assert "Delta E" in result.stdout
    assert "Converged: False" in result.stdout
    assert "State: inconclusive" in result.stdout


def test_cli_wetlab_ingest():
    result = runner.invoke(
        app,
        [
            "wetlab",
            "ingest",
            "--entity",
            "Bromantane",
            "--host",
            "Cucurbit[7]uril (CB[7])",
            "--property",
            "binding_free_energy",
            "--value",
            "-17.6",
            "--units",
            "kcal/mol",
            "--replicates",
            "3",
            "--controls",
            "--protocol",
            "Competition NMR, submitter claim only",
            "--raw-hash",
            "1" * 64,
            "--prospective-hash",
            "2" * 64,
        ],
    )
    assert result.exit_code == 0
    assert "Reviewing unverified assay metadata" in result.stdout
    assert "PENDING" in result.stdout


def test_cli_materials_blocked_unsupported_element():
    result = runner.invoke(app, ["materials", "run", "--element", "Fe"])
    assert result.exit_code == 2
    assert "Campaign BLOCKED" in result.stdout


def test_cli_molecular_blocked_invalid_smiles():
    result = runner.invoke(app, ["molecular", "run", "--smiles", "INVALID_SMILES"])
    assert result.exit_code == 2
    assert "Campaign BLOCKED" in result.stdout


def test_cli_bundle_verify():
    import glob
    # Use existing bundle created by earlier test or run
    bundles = glob.glob("bundles/*.zip")
    if bundles:
        result = runner.invoke(app, ["bundle", "verify", bundles[0]])
        assert result.exit_code == 0
        assert "BUNDLE VERIFICATION PASSED" in result.stdout
