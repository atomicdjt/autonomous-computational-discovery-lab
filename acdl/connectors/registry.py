"""Central connector registry for literature, databases, and scientific tools."""

from typing import Dict, List, Optional
from acdl.connectors.base import BaseDataConnector, ConnectorMetadata, ConnectorStatus
from acdl.connectors.science_skills import RequestedAbsentConnector, ScienceSkillScriptConnector
from acdl.connectors.public_data import DESTINATIONS, PublicDataConnector


class ConnectorRegistry:
    """Registry managing all data and literature source integrations."""

    def __init__(self):
        self._connectors: Dict[str, BaseDataConnector] = {}
        self._register_default_connectors()
        for name in DESTINATIONS:
            self.register(PublicDataConnector(name))

    def _register_default_connectors(self) -> None:
        # Live script connectors present in science skills plugin
        self.register(
            ScienceSkillScriptConnector(
                name="pubchem",
                display_name="PubChem Compound & BioAssay Database",
                category="database",
                relative_script_path="pubchem_database/scripts/pubchem_api.py",
                license_info="Public Domain (NIH/NLM)",
                citation="Kim S, et al. PubChem 2023 update. Nucleic Acids Res. 2023.",
                permitted_operations=["resolve", "properties", "synonyms", "safety", "similarity", "substructure", "assays"],
            )
        )
        self.register(
            ScienceSkillScriptConnector(
                name="pdb",
                display_name="Protein Data Bank (RCSB PDB)",
                category="database",
                relative_script_path="pdb_database/scripts/fetch_pdb_metadata.py",
                license_info="CC0 1.0 Universal",
                citation="Berman HM, et al. The Protein Data Bank. Nucleic Acids Res. 2000.",
                permitted_operations=["fetch_metadata", "download_coordinates", "search_pdb"],
            )
        )
        self.register(
            ScienceSkillScriptConnector(
                name="chembl",
                display_name="ChEMBL Bioactivity Database",
                category="database",
                relative_script_path="chembl_database/scripts/chembl_api.py",
                license_info="CC-BY-SA 3.0 (EMBL-EBI)",
                citation="Davies M, et al. ChEMBL web services: streamlining access to drug discovery data and utilities. Nucleic Acids Res. 2015.",
                permitted_operations=["target_search", "molecule_search", "activity_lookup", "mechanism_query"],
            )
        )
        self.register(
            ScienceSkillScriptConnector(
                name="arxiv",
                display_name="arXiv Scientific Preprints",
                category="literature",
                relative_script_path="literature_search_arxiv/scripts/search_arxiv.py",
                license_info="arXiv Open Access Policy",
                citation="Cornell University arXiv Repository",
                permitted_operations=["search", "metadata", "download_pdf"],
            )
        )
        self.register(
            ScienceSkillScriptConnector(
                name="europe_pmc",
                display_name="Europe PMC Biomedical Literature",
                category="literature",
                relative_script_path="literature_search_europepmc/scripts/europepmc_api.py",
                license_info="Open Access / EMBL-EBI",
                citation="Europe PMC Consortium. Nucleic Acids Res. 2021.",
                permitted_operations=["search", "fulltext_fetch", "citation_graph"],
            )
        )
        self.register(
            ScienceSkillScriptConnector(
                name="biorxiv",
                display_name="bioRxiv & medRxiv Biology Preprints",
                category="literature",
                relative_script_path="literature_search_biorxiv/scripts/search_by_doi.py",
                license_info="Cold Spring Harbor Laboratory Press",
                citation="bioRxiv preprint server for biology",
                permitted_operations=["doi_lookup", "date_search"],
            )
        )
        self.register(
            ScienceSkillScriptConnector(
                name="clinvar",
                display_name="ClinVar Genomic Variation & Disease",
                category="database",
                relative_script_path="clinvar_database/scripts/clinvar_api.py",
                license_info="Public Domain (NCBI)",
                citation="Landrum MJ, et al. ClinVar: improvements to accessing data. Nucleic Acids Res. 2020.",
                permitted_operations=["variant_search", "pathogenicity_lookup"],
            )
        )
        self.register(
            ScienceSkillScriptConnector(
                name="dbsnp",
                display_name="dbSNP Short Genetic Variations",
                category="database",
                relative_script_path="dbsnp_database/scripts/dbsnp_cli.py",
                license_info="Public Domain (NCBI)",
                citation="Sherry ST, et al. dbSNP: the NCBI database of genetic variation. Nucleic Acids Res. 2001.",
                permitted_operations=["rsid_lookup", "genomic_mapping"],
            )
        )
        self.register(
            ScienceSkillScriptConnector(
                name="openfda",
                display_name="openFDA Drug & Adverse Events API",
                category="database",
                relative_script_path="openfda_database/scripts/openfda_query.py",
                license_info="CC0 1.0 (US FDA)",
                citation="Kass-Hout TA, et al. OpenFDA: an innovative open-source API for regulatory science. JAMIA 2016.",
                permitted_operations=["adverse_events", "label_search", "recalls"],
            )
        )
        self.register(
            ScienceSkillScriptConnector(
                name="opentargets",
                display_name="Open Targets Therapeutic Target Platform",
                category="database",
                relative_script_path="opentargets_database/scripts/query_opentargets.py",
                license_info="CC-BY-4.0",
                citation="Ochoa D, et al. The Open Targets Platform. Nucleic Acids Res. 2021.",
                permitted_operations=["target_disease_association", "tractability_query"],
            )
        )

        # Requested absent literature & bio tools (honest reporting)
        self.register(
            RequestedAbsentConnector(
                name="scispace",
                display_name="SciSpace Literature AI",
                category="literature",
                setup_guidance="Obtain SciSpace API partner credentials at https://scispace.com and configure SCISPACE_API_KEY.",
            )
        )
        self.register(
            RequestedAbsentConnector(
                name="consensus",
                display_name="Consensus Academic Search",
                category="literature",
                setup_guidance="Obtain Consensus search API key from https://consensus.app.",
            )
        )
        self.register(
            RequestedAbsentConnector(
                name="undermind",
                display_name="Undermind Literature Engine",
                category="literature",
                setup_guidance="Contact Undermind for enterprise discovery API access.",
            )
        )
        self.register(
            RequestedAbsentConnector(
                name="alphaxiv",
                display_name="alphaXiv Discussion Layer",
                category="literature",
                setup_guidance="alphaXiv public forum connector not currently configured.",
            )
        )
        self.register(
            RequestedAbsentConnector(
                name="scite",
                display_name="scite.ai Smart Citations",
                category="literature",
                setup_guidance="Export SCITE_API_KEY from https://scite.ai into environment.",
            )
        )
        self.register(
            RequestedAbsentConnector(
                name="rosalind_workbench",
                display_name="Rosalind Workbench Bio-Sequence Viewer",
                category="sequence_tool",
                setup_guidance="Rosalind Workbench is not enabled in this deployment.",
            )
        )
        self.register(
            RequestedAbsentConnector(
                name="sider_scholar",
                display_name="Sider Scholar Literature Assistant",
                category="literature",
                setup_guidance="Obtain Sider Scholar API credentials at https://sider.ai and set SIDER_API_KEY.",
                citation="Sider AI Research Platform",
            )
        )
        self.register(
            RequestedAbsentConnector(
                name="sequence_alignment_viewer",
                display_name="Biological Sequence & Alignment Viewer",
                category="sequence_tool",
                setup_guidance="Biological Sequence & Alignment Viewer is not enabled in this deployment.",
                citation="Multiple Sequence Alignment Utilities",
            )
        )
        self.register(
            RequestedAbsentConnector(
                name="mathbox",
                display_name="Mathbox and Precise Special Functions",
                category="mathematics",
                setup_guidance="Configure Mathbox CAS runtime or symbolic compute library.",
                citation="Mathbox Reproducible Numerical & Special Functions",
            )
        )
        self.register(
            RequestedAbsentConnector(
                name="github",
                display_name="GitHub Scientific Repositories & Releases",
                category="code_repository",
                setup_guidance="Configure GITHUB_TOKEN environment variable for authenticated repository queries.",
                citation="GitHub REST & GraphQL API",
            )
        )
        self.register(
            RequestedAbsentConnector(
                name="browser_computer",
                display_name="Browser and Operating System Interface",
                category="system_interface",
                setup_guidance="Authorized OS interface tools for automated visual inspection.",
                citation="ACDL System Interface Runtime",
            )
        )

    def register(self, connector: BaseDataConnector) -> None:
        self._connectors[connector.name] = connector

    def get(self, name: str) -> BaseDataConnector:
        if name not in self._connectors:
            raise KeyError(f"Connector '{name}' is not registered.")
        return self._connectors[name]

    def list_all_metadata(self) -> List[ConnectorMetadata]:
        return [c.discover_status() for c in self._connectors.values()]

    def list_available(self) -> List[ConnectorMetadata]:
        return [m for m in self.list_all_metadata() if m.status in {ConnectorStatus.AVAILABLE_LIVE, ConnectorStatus.AVAILABLE_OFFLINE}]

    def list_absent(self) -> List[ConnectorMetadata]:
        return [m for m in self.list_all_metadata() if m.status == ConnectorStatus.ABSENT]


GLOBAL_CONNECTOR_REGISTRY = ConnectorRegistry()
