import hashlib
import json
import time

import httpx
import pytest

from acdl.connectors.base import ConnectorStatus
from acdl.connectors.public_data import PublicDataConnector, SourceError, request_contract


PUBCHEM = {"PropertyTable": {"Properties": [{"CID": 2244, "SMILES": "CC(=O)Oc1ccccc1C(=O)O",
    "InChIKey": "BSYNRYMUTXBXSQ-UHFFFAOYSA-N", "MolecularFormula": "C9H8O4", "MolecularWeight": "180.16"}]}}


def test_live_transport_to_snapshot_to_offline_roundtrip(tmp_path):
    calls = []
    def response(request):
        calls.append(request)
        assert request.url.host == "pubchem.ncbi.nlm.nih.gov"
        assert "authorization" not in request.headers
        return httpx.Response(200, json=PUBCHEM, headers={"etag": "fixture-etag"})
    connector = PublicDataConnector("pubchem", tmp_path, httpx.MockTransport(response))
    snapshot = connector.fetch("2244")
    assert snapshot.status == ConnectorStatus.AVAILABLE_LIVE
    assert snapshot.response_sha256 == hashlib.sha256(snapshot.raw_response.encode()).hexdigest()
    assert snapshot.normalized["formula"] == "C9H8O4"
    assert snapshot.origin == "IMPORTED_EXTERNAL_DATA"
    cached = connector.fetch("2244", offline=True)
    assert cached.status == ConnectorStatus.AVAILABLE_OFFLINE
    assert cached.retrieved_utc == snapshot.retrieved_utc and len(calls) == 1


@pytest.mark.parametrize("provider,identifier", [("pubchem", "https://localhost/private"), ("pubchem", "../1"),
    ("pdb", "1CRN/../secret"), ("arxiv", "2606.12916&url=file:///secret"), ("opentargets", '{target{id}}'), ("unknown", "1")])
def test_query_injection_and_ssrf_identifiers_rejected(provider, identifier):
    with pytest.raises(ValueError):
        request_contract(provider, identifier)


@pytest.mark.parametrize("status,expected", [(429, ConnectorStatus.RATE_LIMITED), (401, ConnectorStatus.AUTH_REQUIRED), (403, ConnectorStatus.AUTH_REQUIRED), (404, ConnectorStatus.FAILED)])
def test_observed_error_states(tmp_path, status, expected):
    connector = PublicDataConnector("pubchem", tmp_path, httpx.MockTransport(lambda request: httpx.Response(status)))
    with pytest.raises(SourceError) as error:
        connector.fetch("2244")
    assert error.value.status == expected
    assert connector.discover_status().status == expected


def test_wrong_identity_incomplete_schema_and_offline_missing(tmp_path):
    connector = PublicDataConnector("pubchem", tmp_path, httpx.MockTransport(lambda request: httpx.Response(200, json={"PropertyTable": {"Properties": []}})))
    with pytest.raises(SourceError):
        connector.fetch("2244")
    with pytest.raises(SourceError, match="No cached"):
        connector.fetch("2244", offline=True)


def test_redirect_to_other_host_is_not_followed(tmp_path):
    calls = []
    def handler(request):
        calls.append(request)
        return httpx.Response(302, headers={"location": "http://127.0.0.1:9999/private"})
    connector = PublicDataConnector("pubchem", tmp_path, httpx.MockTransport(handler))
    with pytest.raises(SourceError):
        connector.fetch("2244")
    assert len(calls) == 1


def test_cached_snapshot_tamper_rejected(tmp_path):
    connector = PublicDataConnector("pubchem", tmp_path, httpx.MockTransport(lambda request: httpx.Response(200, json=PUBCHEM)))
    connector.fetch("2244")
    cache = next(path for path in tmp_path.glob("*.json") if not path.name.endswith("_status.json"))
    content = json.loads(cache.read_text())
    content["raw_response"] = "{}"
    cache.write_text(json.dumps(content))
    with pytest.raises(SourceError, match="integrity"):
        connector.fetch("2244", offline=True)


def test_refresh_preserves_two_provenance_observations_with_identical_response(tmp_path):
    connector = PublicDataConnector("pubchem", tmp_path, httpx.MockTransport(lambda request: httpx.Response(200, json=PUBCHEM)))
    first = connector.fetch("2244")
    time.sleep(0.002)
    second = connector.fetch("2244", refresh=True)
    assert first.response_sha256 == second.response_sha256
    assert first.retrieved_utc != second.retrieved_utc
    assert len(list((tmp_path / "snapshots").glob("*.json"))) == 2
