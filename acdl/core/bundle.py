"""Reproducibility export bundle generator for ACDL.

Bundles all immutable inputs, verbatim hashed decks, parameters, provenance graphs,
environment fingerprints, execution logs, and replay scripts into an auditable
self-contained package.
"""

import hashlib
import json
import os
import shutil
import zipfile
import stat
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from acdl.core.provenance import ProvenanceGraph, hash_content_sha256, hash_file_sha256
from acdl.core.serialization import atomic_write, safe_identifier, safe_relative_path


def verify_provenance(graph: dict) -> bool:
    """Check standard/legacy reference integrity without asserting authenticity."""
    entities, activities, agents = graph.get("entity", {}), graph.get("activity", {}), graph.get("agent", {})
    if not all(isinstance(group, dict) for group in (entities, activities, agents)):
        raise ValueError("Invalid provenance records")
    requirements = {
        "used": {"prov:entity": entities, "prov:activity": activities},
        "wasGeneratedBy": {"prov:entity": entities, "prov:activity": activities},
        "wasAssociatedWith": {"prov:activity": activities, "prov:agent": agents},
        "wasDerivedFrom": {"prov:generatedEntity": entities, "prov:usedEntity": entities},
    }
    parents = {identifier: [] for identifier in entities}
    for name, fields in requirements.items():
        records = graph.get(name, {})
        if not isinstance(records, dict):
            raise ValueError("Invalid provenance relations")
        for record in records.values():
            for field, group in fields.items():
                if record.get(field) not in group:
                    raise ValueError(f"Dangling {name} provenance reference")
            if name == "wasDerivedFrom":
                parents[record["prov:generatedEntity"]].append(record["prov:usedEntity"])
    visiting, seen = set(), set()
    def visit(identifier):
        if identifier in visiting:
            raise ValueError("Cyclic provenance")
        if identifier in seen:
            return
        visiting.add(identifier)
        for parent in parents[identifier]:
            visit(parent)
        visiting.remove(identifier)
        seen.add(identifier)
    for identifier in parents:
        visit(identifier)
    for activity in activities.values():
        start, end = activity.get("prov:startTime"), activity.get("prov:endTime")
        if start and end:
            if datetime.fromisoformat(end.replace("Z", "+00:00")) < datetime.fromisoformat(start.replace("Z", "+00:00")):
                raise ValueError("Provenance causal chronology invalid")
    if graph.get("acdl_metadata", {}).get("schema_version") == "acdl.provenance/2":
        from prov.model import ProvDocument
        standard = {k: v for k, v in graph.items() if k != "acdl_metadata"}
        ProvDocument.deserialize(content=json.dumps(standard), format="json")
    elif not isinstance(graph.get("bundle"), str):
        raise ValueError("Unknown provenance schema")
    return True


class BundleManifestEntry(BaseModel):
    path: str
    role: str = Field(description="'input_deck', 'provenance', 'results', 'log', 'replay_script'")
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    size_bytes: int = Field(ge=0, le=64 * 1024 * 1024)
    content_type: str
    retention_policy: str = "permanent_archive"


class BundleManifest(BaseModel):
    bundle_id: str
    campaign_id: str
    run_id: str
    created_at_utc: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    generator_version: str = "acdl-0.2.0"
    entries: List[BundleManifestEntry] = Field(default_factory=list)


class ReproducibilityBundle:
    """Manages creation, packing, and validation of ACDL reproducibility bundles."""

    def __init__(self, campaign_id: str, run_id: str, base_dir: Path):
        self.campaign_id = safe_identifier(campaign_id)
        self.run_id = safe_identifier(run_id)
        self.bundle_id = f"bundle_{campaign_id}_{run_id}"
        self.bundle_dir = base_dir / "bundles" / self.bundle_id
        self.bundle_dir.mkdir(parents=True, exist_ok=False)
        self.manifest = BundleManifest(bundle_id=self.bundle_id, campaign_id=campaign_id, run_id=run_id)

    def add_file(self, source_path: Path, relative_dest: str, role: str, content_type: str = "application/octet-stream") -> BundleManifestEntry:
        if source_path.is_symlink() or source_path.stat().st_size > 64 * 1024 * 1024:
            raise ValueError("Artifact must be a regular bounded file")
        return self.add_content(source_path.read_bytes(), relative_dest, role, content_type)

    def add_content(self, content: str | bytes, relative_dest: str, role: str, content_type: str = "text/plain") -> BundleManifestEntry:
        relative_dest = safe_relative_path(relative_dest)
        if relative_dest == "manifest.json" or any(e.path.casefold() == relative_dest.casefold() for e in self.manifest.entries):
            raise ValueError("Duplicate or reserved bundle member")
        data = content.encode("utf-8") if isinstance(content, str) else content
        if len(data) > 64 * 1024 * 1024:
            raise ValueError("Artifact exceeds 64 MiB")
        dest_path = self.bundle_dir / relative_dest
        atomic_write(dest_path, data)

        sha256 = hash_file_sha256(dest_path)
        size = dest_path.stat().st_size
        entry = BundleManifestEntry(
            path=relative_dest,
            role=role,
            sha256=sha256,
            size_bytes=size,
            content_type=content_type,
        )
        self.manifest.entries.append(entry)
        return entry

    def finalize(self, prov_graph: ProvenanceGraph, replay_command: str) -> Path:
        """Finalizes the bundle with manifest, W3C PROV, replay script, and creates a zip archive."""
        # Write W3C PROV JSON
        prov_dict = prov_graph.to_w3c_prov_dict()
        prov_content = json.dumps(prov_dict, indent=2)
        self.add_content(prov_content, "provenance/w3c_prov.json", role="provenance", content_type="application/json")

        # Write Replay Script
        replay_script = (
            f"@echo off\nREM ACDL replay guide for campaign {self.campaign_id} (run {self.run_id})\n"
            f"REM Generated at {datetime.now(timezone.utc).isoformat()}\n"
            f"echo [ACDL REPLAY] Review REPLAY.md before replaying campaign {self.campaign_id}.\n"
            f"{replay_command}\n"
        )
        self.add_content(replay_script, "replay.bat", role="replay_script", content_type="text/x-bat")

        # Write Manifest
        self.manifest.entries.sort(key=lambda entry: entry.path)
        manifest_content = self.manifest.model_dump_json(indent=2)
        manifest_file = self.bundle_dir / "manifest.json"
        atomic_write(manifest_file, manifest_content)

        # Create zip archive
        zip_path = self.bundle_dir.with_suffix(".zip")
        temporary_zip = zip_path.with_name(f".{zip_path.name}.{uuid.uuid4().hex}.tmp")
        try:
            with zipfile.ZipFile(temporary_zip, "x", zipfile.ZIP_DEFLATED) as zf:
                for file_p in sorted(self.bundle_dir.rglob("*")):
                    if file_p.is_file():
                        zf.write(file_p, arcname=file_p.relative_to(self.bundle_dir).as_posix())
            with temporary_zip.open("r+b") as handle:
                os.fsync(handle.fileno())
            os.link(temporary_zip, zip_path)
        finally:
            temporary_zip.unlink(missing_ok=True)

        return zip_path

    @staticmethod
    def verify_bundle_archive(zip_path: str | Path) -> tuple[bool, Dict[str, Any]]:
        """Cryptographically verifies a reproducibility zip bundle against its embedded manifest.json.

        Section 8 & 12: Audits every declared deck, result, provenance, and replay file.
        Returns:
            (all_valid, audit_report_dict)
        """
        zp = Path(zip_path)
        if not zp.is_file():
            return False, {"error": f"Bundle file not found: {zip_path}", "files_checked": 0, "corrupted_files": []}

        results: Dict[str, Any] = {
            "bundle_file": str(zp),
            "files_checked": 0,
            "manifest_verified": False,
            "prov_verified": False,
            "replay_verified": False,
            "corrupted_files": [],
            "messages": [],
        }

        try:
            with zipfile.ZipFile(zp, "r") as zf:
                infos = zf.infolist()
                if len(infos) > 1024 or sum(i.file_size for i in infos) > 128 * 1024 * 1024:
                    raise ValueError("Archive exceeds member/expanded-size budget")
                namelist = []
                normalized = {}
                for info in infos:
                    safe = safe_relative_path(info.filename)
                    key = safe.casefold()
                    if key in normalized:
                        raise ValueError("Duplicate or case-colliding archive names")
                    normalized[key] = info.filename
                    if stat.S_ISLNK(info.external_attr >> 16) or info.flag_bits & 1:
                        raise ValueError("Symlink/encrypted archive member rejected")
                    if info.file_size > 64 * 1024 * 1024 or info.file_size / max(info.compress_size, 1) > 1000:
                        raise ValueError("Archive member exceeds expansion limit")
                    namelist.append(safe)
                if "manifest.json" not in namelist:
                    results["messages"].append("Missing manifest.json inside archive.")
                    return False, results

                if zf.getinfo(normalized["manifest.json"]).file_size > 2 * 1024 * 1024:
                    raise ValueError("Manifest exceeds size budget")
                manifest_bytes = zf.read(normalized["manifest.json"])
                manifest_data = json.loads(manifest_bytes.decode("utf-8"))
                manifest = BundleManifest.model_validate(manifest_data)
                paths = [safe_relative_path(entry.path) for entry in manifest.entries]
                if len(set(p.casefold() for p in paths)) != len(paths) or "manifest.json" in paths:
                    raise ValueError("Duplicate/reserved manifest path")
                if set(paths) != set(namelist) - {"manifest.json"}:
                    raise ValueError("Archive membership differs from manifest (missing or unexpected files)")
                results["manifest_verified"] = True

                for entry in manifest.entries:
                    # Windows paths in zip can be normalized with forward slashes
                    entry_path = safe_relative_path(entry.path)
                    match_name = normalized.get(entry_path.casefold())

                    if not match_name:
                        results["corrupted_files"].append(entry.path)
                        results["messages"].append(f"Missing file declared in manifest: {entry.path}")
                        continue

                    data = zf.read(match_name)
                    calc_sha = hashlib.sha256(data).hexdigest()
                    if calc_sha != entry.sha256 or len(data) != entry.size_bytes:
                        results["corrupted_files"].append(entry.path)
                        results["messages"].append(f"Hash mismatch for {entry.path}: expected {entry.sha256}, got {calc_sha}")
                    else:
                        results["files_checked"] += 1

                # Check W3C PROV and replay
                prov_entry = any(n.replace("\\", "/") == "provenance/w3c_prov.json" for n in namelist)
                if prov_entry:
                    prov_match = normalized["provenance/w3c_prov.json"]
                    prov_json = json.loads(zf.read(prov_match).decode("utf-8"))
                    results["prov_verified"] = verify_provenance(prov_json)
                    if isinstance(prov_json.get("bundle"), str):
                        results["messages"].append("Legacy aligned provenance checked for references; historical claim labels are not revalidated.")

                replay_entry = any(n.replace("\\", "/") == "replay.bat" for n in namelist)
                results["replay_verified"] = replay_entry
                results["verification_scope"] = "Archive integrity, membership and provenance structure; no external authenticity or scientific-validation attestation"

                all_ok = (
                    results["manifest_verified"]
                    and len(results["corrupted_files"]) == 0
                    and results["files_checked"] == len(manifest.entries)
                    and results["prov_verified"]
                    and results["replay_verified"]
                )
                if all_ok:
                    results["messages"].append(f"All {results['files_checked']} entries verified against SHA-256 manifest.")
                return all_ok, results
        except Exception as e:
            results["error"] = str(e)
            results["messages"].append(f"Archive parsing exception: {str(e)}")
            return False, results
