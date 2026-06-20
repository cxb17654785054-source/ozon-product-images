from pathlib import Path

from app.config import settings
from app.services.ozon_read_only_probe import probe_ozon_read_only_connectivity


class SequenceClient:
    results = []
    calls = []

    async def get_seller_info(self) -> dict:
        self.__class__.calls.append(settings.ozon_api_transport)
        result = self.__class__.results.pop(0)
        if isinstance(result, Exception):
            raise result
        return result


def factory() -> SequenceClient:
    return SequenceClient()


async def test_read_only_probe_requires_five_of_five_successes(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(settings, "ozon_api_key", "secret-key")
    monkeypatch.setattr(settings, "ozon_client_id", "client-id")
    SequenceClient.calls = []
    SequenceClient.results = [
        {"result": {"company": {"id": 1}}},
        {"result": {"company": {"id": 1}}},
        {"result": {"company": {"id": 1}}},
        {"result": {"company": {"id": 1}}},
        {"result": {"company": {"id": 1}}},
        {"result": {"company": {"id": 1}}},
    ]

    report = await probe_ozon_read_only_connectivity(
        "LP-7-20260603121221",
        tmp_path,
        attempts=5,
        transport_order=("powershell",),
        client_factory=factory,
    )

    assert report["stable"] is True
    assert report["selected_transport"] == "powershell"
    assert report["transport_reports"][0]["success_count"] == 5
    assert report["transport_reports"][0]["failure_count"] == 0
    assert report["ozon_write_performed"] is False
    assert report["stock_write_performed"] is False
    assert report["warehouse_write_performed"] is False
    assert report["secret_leak_detected"] is False
    assert (tmp_path / "read_only_connectivity_gate_report.json").exists()


async def test_read_only_probe_blocks_any_tls_or_network_failure(tmp_path: Path):
    SequenceClient.calls = []
    SequenceClient.results = [
        {"result": {"company": {"id": 1}}},
        {"error": "Network error", "details": "TLS handshake failed"},
        {"result": {"company": {"id": 1}}},
        {"result": {"company": {"id": 1}}},
        {"result": {"company": {"id": 1}}},
        {"result": {"company": {"id": 1}}},
    ]

    report = await probe_ozon_read_only_connectivity(
        "LP-7-20260603121221",
        tmp_path,
        attempts=5,
        transport_order=("powershell",),
        client_factory=factory,
    )

    assert report["stable"] is False
    assert report["selected_transport"] is None
    assert report["blocker"] == "read_only_transport_unstable"
    assert report["transport_reports"][0]["success_count"] == 4
    assert report["transport_reports"][0]["failure_count"] == 1
    assert report["transport_reports"][0]["attempts"][1]["error_type"] == "tls"


async def test_read_only_probe_falls_back_from_powershell_to_curl(tmp_path: Path):
    SequenceClient.calls = []
    SequenceClient.results = [
        {"error": "Network error", "details": "TLS handshake failed"},
        {"error": "Network error", "details": "TLS handshake failed"},
        {"result": {"company": {"id": 1}}},
        {"result": {"company": {"id": 1}}},
        {"result": {"company": {"id": 1}}},
        {"result": {"company": {"id": 1}}},
    ]

    report = await probe_ozon_read_only_connectivity(
        "LP-7-20260603121221",
        tmp_path,
        attempts=3,
        transport_order=("powershell", "curl"),
        client_factory=factory,
    )

    assert report["stable"] is True
    assert report["selected_transport"] == "curl"
    assert [item["transport"] for item in report["transport_reports"]] == ["powershell", "curl"]
    assert SequenceClient.calls == ["powershell", "powershell", "powershell", "curl", "curl", "curl"]
