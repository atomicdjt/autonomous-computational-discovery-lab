"""Bounded, read-only public-source retrieval with exact IDs and snapshots.

Only fixed official destinations are allowed. Connectivity status records an
observed fetch, not the existence of a script or a successful --help command.
"""
import hashlib
import json
import re
import threading
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlencode, urlparse

import httpx
from pydantic import BaseModel, Field

from acdl.connectors.base import BaseDataConnector, ConnectorMetadata, ConnectorStatus
from acdl.core.evidence import ValidationCheckResult
from acdl.core.serialization import atomic_write, canonical_json, digest_json, read_json
from acdl.core.storage import utc_now


DESTINATIONS = {
    "pubchem": "https://pubchem.ncbi.nlm.nih.gov",
    "chembl": "https://www.ebi.ac.uk",
    "pdb": "https://data.rcsb.org",
    "arxiv": "https://export.arxiv.org",
    "europe_pmc": "https://www.ebi.ac.uk",
    "biorxiv": "https://api.biorxiv.org",
    "clinvar": "https://eutils.ncbi.nlm.nih.gov",
    "dbsnp": "https://api.ncbi.nlm.nih.gov",
    "openfda": "https://api.fda.gov",
    "opentargets": "https://api.platform.opentargets.org",
}

LICENSE_NOTES = {
    "pubchem": "NIH public database; contributor data terms may vary",
    "chembl": "ChEMBL database CC BY-SA 3.0; preserve attribution and check separate terms for some commercial derived properties (chembl.gitbook.io/chembl-interface-documentation/frequently-asked-questions/general-questions)",
    "pdb": "RCSB PDB data CC0",
    "arxiv": "Metadata public; each article retains its individual license",
    "europe_pmc": "Metadata access; article full-text licenses vary",
    "biorxiv": "Metadata access; each preprint retains its individual license",
    "clinvar": "NCBI public database; submitter assertions are not independently authenticated",
    "dbsnp": "NCBI public database; variant identity is not clinical interpretation",
    "openfda": "US FDA public data; reports are not causal clinical conclusions",
    "opentargets": "Open Targets Platform data CC0 1.0; target metadata only here; inspect integrated source terms and cite the Platform (platform-docs.opentargets.org/licence)",
}

_PACE_LOCK = threading.Lock()
_LAST_REQUEST_BY_HOST: dict[str, float] = {}


def _pace_public_request(host: str) -> None:
    """Limit real requests from this process to one per host every 0.4 s."""
    with _PACE_LOCK:
        remaining = 0.4 - (time.monotonic() - _LAST_REQUEST_BY_HOST.get(host, -1e9))
        if remaining > 0:
            time.sleep(remaining)
        _LAST_REQUEST_BY_HOST[host] = time.monotonic()


class SourceError(RuntimeError):
    def __init__(self, status: ConnectorStatus, message: str):
        super().__init__(message)
        self.status = status


class SourceSnapshot(BaseModel):
    schema_version: str = "acdl.source/1"
    provider: str
    external_id: str
    request_url: str
    source_url: str
    retrieved_utc: str
    status: ConnectorStatus
    response_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    raw_response: str
    normalized: dict[str, Any]
    license_note: str
    endpoint_version: str
    response_etag: str | None = None
    origin: str = "IMPORTED_EXTERNAL_DATA"


def request_contract(provider: str, identifier: str) -> tuple[str, str, dict | None, str]:
    """Return exact allowlisted request, rejecting user URLs and arbitrary queries."""
    identifier = identifier.strip()
    if provider in {"pubchem", "clinvar", "dbsnp", "europe_pmc"}:
        if not re.fullmatch(r"[1-9][0-9]{0,11}", identifier):
            raise ValueError(f"{provider} requires a positive numeric CID/UID/rs number/PMID")
    elif provider == "chembl":
        identifier = identifier.upper()
        if not re.fullmatch(r"CHEMBL[1-9][0-9]{0,10}", identifier):
            raise ValueError("ChEMBL molecule ID required")
    elif provider == "pdb":
        identifier = identifier.upper()
        if not re.fullmatch(r"[1-9][A-Z0-9]{3}", identifier):
            raise ValueError("Four-character PDB ID required")
    elif provider == "arxiv":
        if not re.fullmatch(r"[0-9]{4}\.[0-9]{4,5}(?:v[1-9][0-9]*)?", identifier):
            raise ValueError("Modern arXiv identifier required")
    elif provider == "biorxiv":
        if not re.fullmatch(r"10\.1101/[A-Za-z0-9.\-]{1,100}", identifier):
            raise ValueError("bioRxiv DOI required")
    elif provider == "openfda":
        if not re.fullmatch(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", identifier):
            raise ValueError("openFDA drug-label UUID required")
    elif provider == "opentargets":
        if not re.fullmatch(r"ENSG[0-9]{11}", identifier):
            raise ValueError("Ensembl ENSG target ID required")
    else:
        raise ValueError("Unsupported public provider")
    base = DESTINATIONS[provider]
    bodies = None
    if provider == "pubchem":
        path = f"/rest/pug/compound/cid/{identifier}/property/IsomericSMILES,InChI,InChIKey,MolecularFormula,MolecularWeight/JSON"
    elif provider == "chembl":
        path = f"/chembl/api/data/molecule/{identifier}.json"
    elif provider == "pdb":
        path = f"/rest/v1/core/entry/{identifier}"
    elif provider == "arxiv":
        path = "/api/query?" + urlencode({"id_list": identifier, "max_results": 1})
    elif provider == "europe_pmc":
        path = "/europepmc/webservices/rest/search?" + urlencode({"query": f"EXT_ID:{identifier} AND SRC:MED", "format": "json", "resultType": "core", "pageSize": 1})
    elif provider == "biorxiv":
        path = f"/details/biorxiv/{quote(identifier, safe='/')}"
    elif provider == "clinvar":
        path = "/entrez/eutils/esummary.fcgi?" + urlencode({"db": "clinvar", "id": identifier, "retmode": "json"})
    elif provider == "dbsnp":
        path = f"/variation/v0/beta/refsnp/{identifier}"
    elif provider == "openfda":
        path = "/drug/label.json?" + urlencode({"search": f'id:"{identifier}"', "limit": 1})
    else:
        path = "/api/v4/graphql"
        bodies = {"query": "query Target($id: String!) { target(ensemblId: $id) { id approvedSymbol approvedName } }", "variables": {"id": identifier}}
    return "POST" if bodies else "GET", base + path, bodies, identifier


def normalize(provider: str, identifier: str, raw: bytes) -> dict:
    if provider == "arxiv":
        if b"<!DOCTYPE" in raw or b"<!ENTITY" in raw:
            raise ValueError("XML entities/DTDs are prohibited")
        root = ET.fromstring(raw)
        namespace = {"a": "http://www.w3.org/2005/Atom"}
        entries = root.findall("a:entry", namespace)
        if len(entries) != 1:
            raise ValueError("arXiv did not return exactly one record")
        entry = entries[0]
        text = lambda tag: (entry.findtext(f"a:{tag}", default="", namespaces=namespace)).strip()
        if not text("id").rsplit("/", 1)[-1].startswith(identifier.split("v")[0]):
            raise ValueError("arXiv identity mismatch")
        return {"id": text("id"), "title": " ".join(text("title").split()), "abstract": " ".join(text("summary").split()),
            "published": text("published"), "updated": text("updated"), "publication_status": "preprint",
            "authors": [a.findtext("a:name", namespaces=namespace) for a in entry.findall("a:author", namespace)]}
    data = json.loads(raw)
    if provider == "pubchem":
        records = data["PropertyTable"]["Properties"]
        if len(records) != 1 or str(records[0]["CID"]) != identifier:
            raise ValueError("PubChem CID identity mismatch/ambiguity")
        record = records[0]
        smiles = record.get("SMILES") or record.get("IsomericSMILES") or record.get("CanonicalSMILES")
        if not isinstance(smiles, str) or not smiles or not record.get("InChIKey"):
            raise ValueError("PubChem structure/identity schema incomplete")
        return {"id": identifier, "smiles": smiles, "inchikey": record["InChIKey"], "inchi": record.get("InChI"),
            "formula": record["MolecularFormula"], "molecular_weight": float(record["MolecularWeight"])}
    if provider == "chembl":
        if data.get("molecule_chembl_id") != identifier:
            raise ValueError("ChEMBL identity mismatch")
        structure = data.get("molecule_structures") or {}
        if not structure.get("canonical_smiles"):
            raise ValueError("ChEMBL molecule has no canonical structure")
        return {"id": identifier, "name": data.get("pref_name"), "smiles": structure["canonical_smiles"], "inchikey": structure.get("standard_inchi_key")}
    if provider == "pdb":
        if data.get("rcsb_id") != identifier:
            raise ValueError("PDB identity mismatch")
        return {"id": identifier, "title": data.get("struct", {}).get("title"), "experimental_methods": data.get("exptl", []),
            "scope": "Entry metadata only; coordinates, assembly and missing atoms require separate preparation"}
    if provider == "europe_pmc":
        records = data["resultList"]["result"]
        if len(records) != 1 or records[0].get("id") != identifier:
            raise ValueError("Europe PMC PMID identity mismatch")
        record = records[0]
        return {"id": identifier, "title": record.get("title"), "doi": record.get("doi"), "abstract": record.get("abstractText"),
            "publication_types": record.get("pubTypeList", {}).get("pubType", []), "publication_status": "Source-indexed publication; peer review/retraction not independently verified"}
    if provider == "biorxiv":
        records = data.get("collection", [])
        if not records or any(record.get("doi") != identifier for record in records):
            raise ValueError("bioRxiv DOI identity mismatch")
        record = max(records, key=lambda r: int(r.get("version", 0)))
        return {"id": identifier, "title": record.get("title"), "abstract": record.get("abstract"), "version": record.get("version"), "publication_status": "preprint", "license": record.get("license")}
    if provider == "clinvar":
        if identifier not in data.get("result", {}).get("uids", []):
            raise ValueError("ClinVar UID missing")
        return {"id": identifier, "record": data["result"][identifier], "scope": "Submitted ClinVar assertions; not a clinical recommendation"}
    if provider == "dbsnp":
        if str(data.get("refsnp_id")) != identifier:
            raise ValueError("dbSNP rs identity mismatch")
        return {"id": "rs" + identifier, "last_update": data.get("last_update_date"), "scope": "Variant record identity; no pathogenicity inference"}
    if provider == "openfda":
        records = data.get("results", [])
        if len(records) != 1 or records[0].get("id", "").lower() != identifier.lower():
            raise ValueError("openFDA label identity mismatch")
        return {"id": identifier, "effective_time": records[0].get("effective_time"), "openfda": records[0].get("openfda", {})}
    record = data.get("data", {}).get("target")
    if data.get("errors") or not record or record.get("id") != identifier:
        raise ValueError("Open Targets target record incomplete")
    return record


class PublicDataConnector(BaseDataConnector):
    def __init__(self, name: str, cache_dir: Path | None = None, transport=None):
        if name not in DESTINATIONS:
            raise ValueError("Unsupported provider")
        super().__init__(name, name.replace("_", " ").title(), "literature" if name in {"arxiv", "europe_pmc", "biorxiv"} else "database", LICENSE_NOTES[name])
        self.cache_dir = Path(cache_dir) if cache_dir else Path.cwd() / ".acdl" / "sources"
        self.transport = transport

    def discover_status(self) -> ConnectorMetadata:
        observation = read_json(self.cache_dir / f"{self.name}_status.json") if (self.cache_dir / f"{self.name}_status.json").exists() else {}
        return ConnectorMetadata(name=self.name, display_name=self.display_name, category=self.category,
            status=ConnectorStatus(observation.get("status", "requested")), version="acdl.public-source/1",
            auth_state="Public access; no credentials sent", license=self.license_info,
            permitted_operations=["fetch_exact_id", "offline_cached_snapshot"], smoke_check_passed=observation.get("status") == "AVAILABLE_LIVE",
            details=observation.get("message", "Implemented endpoint; live connectivity has not been probed"),
            setup_guidance="Fetch an exact supported ID. Offline mode requires a cached snapshot.")

    def fetch(self, identifier: str, *, offline: bool = False, refresh: bool = False) -> SourceSnapshot:
        method, url, body, identifier = request_contract(self.name, identifier)
        if urlparse(url).scheme != "https" or urlparse(url).hostname != urlparse(DESTINATIONS[self.name]).hostname:
            raise ValueError("Destination outside allowlist")
        key = digest_json({"provider": self.name, "identifier": identifier, "url": url, "body": body})
        cache = self.cache_dir / f"{key}.json"
        if offline or (cache.exists() and not refresh):
            if not cache.exists():
                raise SourceError(ConnectorStatus.NOT_INSTALLED, "No cached source snapshot for offline execution")
            snapshot = SourceSnapshot.model_validate(read_json(cache, 4 * 1024 * 1024))
            if snapshot.provider != self.name or snapshot.external_id != identifier or snapshot.request_url != url or hashlib.sha256(snapshot.raw_response.encode("utf-8")).hexdigest() != snapshot.response_sha256:
                raise SourceError(ConnectorStatus.FAILED, "Cached source snapshot integrity/identity mismatch")
            snapshot.normalized = normalize(self.name, identifier, snapshot.raw_response.encode("utf-8"))
            snapshot.status = ConnectorStatus.AVAILABLE_OFFLINE
            return snapshot
        last_error = None
        with httpx.Client(timeout=httpx.Timeout(10), follow_redirects=False, transport=self.transport,
            headers={"User-Agent": "ACDL/0.2 read-only scientific source retrieval", "Accept": "application/json, application/atom+xml"}) as client:
            for attempt in range(3):
                try:
                    if self.transport is None:
                        _pace_public_request(urlparse(url).hostname or "")
                    with client.stream(method, url, json=body) as response:
                        if response.status_code in {401, 403}:
                            raise SourceError(ConnectorStatus.AUTH_REQUIRED, f"Public source rejected access (HTTP {response.status_code}); no credentials sent")
                        if response.status_code == 429:
                            raise SourceError(ConnectorStatus.RATE_LIMITED, "Source rate limited (HTTP 429); retry later")
                        if response.status_code >= 500 and attempt < 2:
                            time.sleep(0.3 * 2 ** attempt)
                            continue
                        response.raise_for_status()
                        raw = bytearray()
                        for chunk in response.iter_bytes():
                            raw.extend(chunk)
                            if len(raw) > 2 * 1024 * 1024:
                                raise SourceError(ConnectorStatus.FAILED, "Source response exceeds 2 MiB")
                        content = bytes(raw)
                        normalized = normalize(self.name, identifier, content)
                        snapshot = SourceSnapshot(provider=self.name, external_id=identifier, request_url=url,
                            source_url=f"https://pubchem.ncbi.nlm.nih.gov/compound/{identifier}" if self.name == "pubchem" else f"https://arxiv.org/abs/{identifier}" if self.name == "arxiv" else url,
                            retrieved_utc=utc_now(), status=ConnectorStatus.AVAILABLE_LIVE,
                            response_sha256=hashlib.sha256(content).hexdigest(), raw_response=content.decode("utf-8"),
                            normalized=normalized, license_note=self.license_info, endpoint_version="Official endpoint as requested; release is not inferred from retrieval date",
                            response_etag=response.headers.get("etag"))
                        # Immutable snapshots include retrieval metadata; identical source bytes
                        # fetched twice at different times are separate provenance records.
                        atomic_write(self.cache_dir / "snapshots" / f"{digest_json(snapshot.model_dump(mode='json'))}.json", snapshot.model_dump_json())
                        atomic_write(cache, snapshot.model_dump_json(), overwrite=True)
                        self._record_status(ConnectorStatus.AVAILABLE_LIVE, f"Exact ID {identifier} fetched at {snapshot.retrieved_utc}")
                        return snapshot
                except (httpx.TimeoutException, httpx.NetworkError) as exc:
                    last_error = SourceError(ConnectorStatus.FAILED, f"Bounded request failed: {type(exc).__name__}")
                    if attempt < 2:
                        time.sleep(0.3 * 2 ** attempt)
                except SourceError as exc:
                    last_error = exc
                    break
                except (ValueError, KeyError, TypeError, httpx.HTTPStatusError) as exc:
                    last_error = SourceError(ConnectorStatus.FAILED, f"Source request/schema failure: {type(exc).__name__}: {exc}")
                    break
        self._record_status(last_error.status, str(last_error))
        raise last_error

    def _record_status(self, status, message):
        atomic_write(self.cache_dir / f"{self.name}_status.json", canonical_json({"status": status.value, "message": message, "observed_utc": utc_now()}), overwrite=True)

    def run_smoke_check(self) -> ValidationCheckResult:
        metadata = self.discover_status()
        return ValidationCheckResult(check_name=f"{self.name}_observed_connectivity", passed=metadata.status == ConnectorStatus.AVAILABLE_LIVE,
            observed_value=metadata.status.value, scope="Last observed exact-ID fetch; this call does not contact the network", message=metadata.details or "Unprobed")


def source_molecular_request(workspace: Path, provider: str, identifier: str, *, campaign_id: str, project_id: str = "local", name: str = "Source molecule", offline: bool = False, question: str = "", conformers: int = 5):
    from rdkit import Chem
    from acdl.domain import JobRequest, MethodKind
    if provider not in {"pubchem", "chembl"}:
        raise ValueError("Molecular input resolution supports PubChem CID or ChEMBL molecule ID")
    source = PublicDataConnector(provider, Path(workspace) / ".acdl" / "sources").fetch(identifier, offline=offline)
    record = source.normalized
    mol = Chem.MolFromSmiles(record["smiles"])
    if mol is None or (record.get("inchikey") and Chem.MolToInchiKey(mol) != record["inchikey"]):
        raise ValueError("Source structure and InChIKey disagree; do not compute until identity is resolved")
    return JobRequest(campaign_id=campaign_id, project_id=project_id, kind=MethodKind.MOLECULAR,
        question=question or f"Which MMFF94 conformers and descriptors follow from {provider}:{identifier}?",
        parameters={"smiles": record["smiles"], "name": name, "num_conformers": conformers, "random_seed": 42},
        source_records=[source.model_dump(mode="json")])
