"""W3C PROV-aligned provenance tracking and SHA-256 deck hashing for ACDL.

Aligned with W3C PROV concepts:
- Entity (datasets, input decks, parameter sets, structures, results, logs)
- Activity (conformer_optimization, equation_of_state_fit, mm_minimization, etc.)
- Agent (software engine, computational scientist, scheduler)
- Relations: wasGeneratedBy, used, wasAssociatedWith, wasDerivedFrom
"""

import hashlib
import importlib.metadata
import json
import os
import platform
import sys
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


def hash_content_sha256(content: str | bytes) -> str:
    """Computes verbatim SHA-256 hash of text or bytes."""
    if isinstance(content, str):
        content = content.encode("utf-8")
    return hashlib.sha256(content).hexdigest()


def hash_file_sha256(file_path: str | Path) -> str:
    """Computes SHA-256 of a local file."""
    p = Path(file_path)
    if not p.is_file():
        raise FileNotFoundError(f"File not found for hashing: {file_path}")
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def get_environment_fingerprint() -> Dict[str, Any]:
    """Captures runtime environment and dependency versions for provenance."""
    fp = {
        "os": platform.platform(),
        "python_version": sys.version,
        "python_executable": sys.executable,
        "cpu_count": os.cpu_count(),
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "libraries": {}
    }
    for lib in ["numpy", "scipy", "ase", "rdkit", "openmm", "pymatgen", "pydantic", "rich", "typer"]:
        try:
            fp["libraries"][lib] = importlib.metadata.version(lib)
        except importlib.metadata.PackageNotFoundError:
            fp["libraries"][lib] = "not_installed"
    return fp


class PROVEntityType(str, Enum):
    INPUT_DECK = "prov:InputDeck"
    MOLECULAR_STRUCTURE = "prov:MolecularStructure"
    CRYSTAL_STRUCTURE = "prov:CrystalStructure"
    SIMULATION_OUTPUT = "prov:SimulationOutput"
    COMPUTED_PROPERTY = "prov:ComputedProperty"
    ANALYSIS_LOG = "prov:AnalysisLog"
    BENCHMARK_DATASET = "prov:BenchmarkDataset"
    REPORT = "prov:Report"


class PROVActivityType(str, Enum):
    CONFORMER_SEARCH = "prov:ConformerSearch"
    GEOMETRY_OPTIMIZATION = "prov:GeometryOptimization"
    ENERGY_CALCULATION = "prov:EnergyCalculation"
    EQUATION_OF_STATE_FIT = "prov:EquationOfStateFit"
    MD_SIMULATION = "prov:MDSimulation"
    PROPERTY_EXTRACTION = "prov:PropertyExtraction"
    BENCHMARK_EVALUATION = "prov:BenchmarkEvaluation"


class PROVAgent(BaseModel):
    id: str
    name: str
    type: str = "prov:SoftwareAgent"  # or prov:Person
    version: Optional[str] = None
    attributes: Dict[str, Any] = Field(default_factory=dict)


class PROVEntity(BaseModel):
    id: str
    type: PROVEntityType
    label: str
    sha256: Optional[str] = None
    path: Optional[str] = None
    value: Optional[Any] = None
    generated_by: Optional[str] = None  # Activity ID
    derived_from: List[str] = Field(default_factory=list)  # Entity IDs
    attributes: Dict[str, Any] = Field(default_factory=dict)


class PROVActivity(BaseModel):
    id: str
    type: PROVActivityType
    label: str
    started_at_utc: str
    ended_at_utc: Optional[str] = None
    used_entities: List[str] = Field(default_factory=list)  # Entity IDs
    associated_with: Optional[str] = None  # Agent ID
    parameters: Dict[str, Any] = Field(default_factory=dict)


class ProvenanceGraph(BaseModel):
    """Typed provenance graph with a PROV-JSON export checked by the prov library."""

    graph_id: str
    campaign_id: str
    run_id: str
    created_at_utc: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    environment: Dict[str, Any] = Field(default_factory=get_environment_fingerprint)
    agents: Dict[str, PROVAgent] = Field(default_factory=dict)
    activities: Dict[str, PROVActivity] = Field(default_factory=dict)
    entities: Dict[str, PROVEntity] = Field(default_factory=dict)

    def add_agent(self, agent_id: str, name: str, version: Optional[str] = None, agent_type: str = "prov:SoftwareAgent", **attrs: Any) -> PROVAgent:
        agent = PROVAgent(id=agent_id, name=name, version=version, type=agent_type, attributes=attrs)
        self.agents[agent_id] = agent
        return agent

    def add_activity(
        self,
        activity_id: str,
        activity_type: PROVActivityType,
        label: str,
        started_at_utc: str,
        ended_at_utc: Optional[str] = None,
        used_entities: Optional[List[str]] = None,
        associated_agent_id: Optional[str] = None,
        parameters: Optional[Dict[str, Any]] = None,
    ) -> PROVActivity:
        act = PROVActivity(
            id=activity_id,
            type=activity_type,
            label=label,
            started_at_utc=started_at_utc,
            ended_at_utc=ended_at_utc,
            used_entities=used_entities or [],
            associated_with=associated_agent_id,
            parameters=parameters or {},
        )
        self.activities[activity_id] = act
        return act

    def add_entity(
        self,
        entity_id: str,
        entity_type: PROVEntityType,
        label: str,
        sha256: Optional[str] = None,
        path: Optional[str] = None,
        value: Optional[Any] = None,
        generated_by_activity_id: Optional[str] = None,
        derived_from_entity_ids: Optional[List[str]] = None,
        **attrs: Any,
    ) -> PROVEntity:
        ent = PROVEntity(
            id=entity_id,
            type=entity_type,
            label=label,
            sha256=sha256,
            path=path,
            value=value,
            generated_by=generated_by_activity_id,
            derived_from=derived_from_entity_ids or [],
            attributes=attrs,
        )
        self.entities[entity_id] = ent
        return ent

    def to_w3c_prov_dict(self) -> Dict[str, Any]:
        """Serialize standard qualified PROV records; retain ACDL metadata separately."""
        from prov.model import ProvDocument

        self.validate_references()
        doc = ProvDocument()
        doc.add_namespace("acdl", "https://acdl.local/ns/provenance#")
        for agent in self.agents.values():
            attrs = {"prov:type": agent.type, "acdl:name": agent.name}
            if agent.version:
                attrs["acdl:version"] = agent.version
            if agent.attributes:
                attrs["acdl:attributes_json"] = json.dumps(agent.attributes, sort_keys=True, allow_nan=False)
            doc.agent(f"acdl:{agent.id}", attrs)
        for entity in self.entities.values():
            attrs = {"prov:type": f"acdl:{entity.type.value.split(':')[-1]}", "prov:label": entity.label}
            for key in ("sha256", "path"):
                if getattr(entity, key) is not None:
                    attrs[f"acdl:{key}"] = getattr(entity, key)
            if entity.value is not None:
                attrs["acdl:value_json"] = json.dumps(entity.value, sort_keys=True, allow_nan=False)
            doc.entity(f"acdl:{entity.id}", attrs)
        for activity in self.activities.values():
            doc.activity(f"acdl:{activity.id}", startTime=activity.started_at_utc,
                endTime=activity.ended_at_utc, other_attributes={"prov:type": f"acdl:{activity.type.value.split(':')[-1]}",
                    "prov:label": activity.label, "acdl:parameters_json": json.dumps(activity.parameters, sort_keys=True, allow_nan=False)})
            for used in activity.used_entities:
                doc.used(f"acdl:{activity.id}", f"acdl:{used}")
            if activity.associated_with:
                doc.wasAssociatedWith(f"acdl:{activity.id}", f"acdl:{activity.associated_with}")
        for entity in self.entities.values():
            if entity.generated_by:
                doc.wasGeneratedBy(f"acdl:{entity.id}", f"acdl:{entity.generated_by}")
            for parent in entity.derived_from:
                doc.wasDerivedFrom(f"acdl:{entity.id}", f"acdl:{parent}")
        exported = json.loads(doc.serialize(format="json"))
        exported["acdl_metadata"] = {"schema_version": "acdl.provenance/2", "graph_id": self.graph_id,
            "campaign_id": self.campaign_id, "run_id": self.run_id, "environment": self.environment,
            "verification_scope": "PROV-JSON parser compatibility and referential/chronological checks; no external authenticity attestation"}
        return exported

    def validate_references(self) -> None:
        for activity in self.activities.values():
            if activity.associated_with and activity.associated_with not in self.agents:
                raise ValueError(f"Unknown provenance agent {activity.associated_with}")
            if set(activity.used_entities) - self.entities.keys():
                raise ValueError(f"Unknown used entities in activity {activity.id}")
            if activity.ended_at_utc and datetime.fromisoformat(activity.ended_at_utc.replace('Z', '+00:00')) < datetime.fromisoformat(activity.started_at_utc.replace('Z', '+00:00')):
                raise ValueError("Activity ends before it starts")
        visiting, seen = set(), set()
        def visit(identifier):
            if identifier in visiting:
                raise ValueError("Cyclic provenance derivation")
            if identifier in seen:
                return
            visiting.add(identifier)
            entity = self.entities[identifier]
            if entity.generated_by and entity.generated_by not in self.activities:
                raise ValueError(f"Unknown generating activity {entity.generated_by}")
            for parent in entity.derived_from:
                if parent not in self.entities:
                    raise ValueError(f"Unknown provenance parent {parent}")
                visit(parent)
            visiting.remove(identifier)
            seen.add(identifier)
        for identifier in self.entities:
            visit(identifier)

    def to_legacy_prov_dict(self) -> Dict[str, Any]:
        """Historical aligned representation retained for explicit legacy export only."""
        prov_json: Dict[str, Any] = {
            "prefix": {
                "prov": "http://www.w3.org/ns/prov#",
                "acdl": "http://acdl.local/ns/provenance#",
                "xsd": "http://www.w3.org/2001/XMLSchema#"
            },
            "bundle": self.graph_id,
            "environment": self.environment,
            "entity": {},
            "activity": {},
            "agent": {},
            "wasGeneratedBy": {},
            "used": {},
            "wasAssociatedWith": {},
            "wasDerivedFrom": {},
        }

        for ag_id, ag in self.agents.items():
            prov_json["agent"][ag_id] = {
                "prov:type": ag.type,
                "acdl:name": ag.name,
                "acdl:version": ag.version,
                **ag.attributes,
            }

        for act_id, act in self.activities.items():
            prov_json["activity"][act_id] = {
                "prov:type": act.type.value,
                "prov:startTime": act.started_at_utc,
                "prov:endTime": act.ended_at_utc,
                "acdl:label": act.label,
                "acdl:parameters": act.parameters,
            }
            if act.associated_with:
                prov_json["wasAssociatedWith"][f"assoc_{act_id}_{act.associated_with}"] = {
                    "prov:activity": act_id,
                    "prov:agent": act.associated_with,
                }
            for u_ent in act.used_entities:
                prov_json["used"][f"used_{act_id}_{u_ent}"] = {
                    "prov:activity": act_id,
                    "prov:entity": u_ent,
                }

        for ent_id, ent in self.entities.items():
            prov_json["entity"][ent_id] = {
                "prov:type": ent.type.value,
                "acdl:label": ent.label,
                "acdl:sha256": ent.sha256,
                "acdl:path": ent.path,
                "acdl:value": ent.value,
                **ent.attributes,
            }
            if ent.generated_by:
                prov_json["wasGeneratedBy"][f"gen_{ent_id}_{ent.generated_by}"] = {
                    "prov:entity": ent_id,
                    "prov:activity": ent.generated_by,
                }
            for parent_ent in ent.derived_from:
                prov_json["wasDerivedFrom"][f"der_{ent_id}_{parent_ent}"] = {
                    "prov:generatedEntity": ent_id,
                    "prov:usedEntity": parent_ent,
                }

        return prov_json
