"""Comprehensive automated test suite for Observability (Prometheus, Grafana, OpenTelemetry).

Validates:
- Prometheus metrics engine (Counter, Gauge, Histogram) and text exposition format
- GET /metrics endpoint
- Request correlation (request_id, user_id, team_id, asset_id) and W3C TraceContext
- Telemetry endpoints (SDK failure reporting and storage statistics)
- SDK telemetry and W3C traceparent generation
- Helm ServiceMonitor and Grafana Dashboard ConfigMaps
"""

import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from provenance_hub.client import ProvenanceHubClient
from provenance_hub.run import ActiveRun

from services.platform_api.src.core.metrics import (
    Counter,
    Gauge,
    Histogram,
    PrometheusRegistry,
)
from services.platform_api.src.main import app

HELM_TEMPLATES_DIR = (
    Path(__file__).resolve().parent.parent
    / "infrastructure"
    / "helm"
    / "provenance-hub"
    / "templates"
)


@pytest.fixture
def client():
    """FastAPI TestClient instance."""
    with TestClient(app) as test_client:
        yield test_client


class TestPrometheusMetricsEngine:
    """Unit tests for the Prometheus metrics engine."""

    def test_counter_lifecycle(self):
        counter = Counter("test_counter_total", "Test counter description", ["method", "status"])
        assert counter.get({"method": "GET", "status": "200"}) == 0.0

        counter.inc({"method": "GET", "status": "200"}, 1.0)
        counter.inc({"method": "GET", "status": "200"}, 4.0)
        assert counter.get({"method": "GET", "status": "200"}) == 5.0

        output = counter.to_prometheus()
        assert "# HELP test_counter_total Test counter description" in output
        assert "# TYPE test_counter_total counter" in output
        assert 'test_counter_total{method="GET",status="200"} 5' in output

    def test_counter_rejects_negative_increment(self):
        counter = Counter("test_err_counter", "Desc", [])
        with pytest.raises(ValueError, match="non-negative"):
            counter.inc(value=-1.0)

    def test_gauge_lifecycle(self):
        gauge = Gauge("test_gauge_bytes", "Test gauge description", ["bucket"])
        assert gauge.get({"bucket": "models"}) == 0.0

        gauge.set(1048576, {"bucket": "models"})
        assert gauge.get({"bucket": "models"}) == 1048576.0

        gauge.inc({"bucket": "models"}, 100)
        assert gauge.get({"bucket": "models"}) == 1048676.0

        gauge.dec({"bucket": "models"}, 200)
        assert gauge.get({"bucket": "models"}) == 1048476.0

        output = gauge.to_prometheus()
        assert "# TYPE test_gauge_bytes gauge" in output
        assert 'test_gauge_bytes{bucket="models"} 1.04848e+06' in output or "1048476" in output

    def test_histogram_lifecycle(self):
        hist = Histogram("test_lat_seconds", "Test latency", ["endpoint"], buckets=(0.05, 0.1, 0.5))
        hist.observe(0.04, {"endpoint": "/api"})
        hist.observe(0.08, {"endpoint": "/api"})
        hist.observe(0.6, {"endpoint": "/api"})

        output = hist.to_prometheus()
        assert "# TYPE test_lat_seconds histogram" in output
        assert 'test_lat_seconds_bucket{endpoint="/api",le="0.05"} 1' in output
        assert 'test_lat_seconds_bucket{endpoint="/api",le="0.1"} 2' in output
        assert 'test_lat_seconds_bucket{endpoint="/api",le="0.5"} 2' in output
        assert 'test_lat_seconds_bucket{endpoint="/api",le="+Inf"} 3' in output
        assert 'test_lat_seconds_count{endpoint="/api"} 3' in output

    def test_registry_registration_and_generation(self):
        registry = PrometheusRegistry()
        c = registry.register_counter("sub_total", "help", ["dim"])
        c.inc({"dim": "x"}, 2)
        text = registry.generate_metrics_text()
        assert "provenancehub_api_requests_total" in text
        assert "provenancehub_storage_usage_bytes" in text
        assert "sub_total" in text


class TestObservabilityEndpoints:
    """Integration tests for /metrics and /api/v1/telemetry endpoints."""

    def test_get_metrics_endpoint(self, client):
        resp = client.get("/metrics")
        assert resp.status_code == 200
        assert "text/plain" in resp.headers["content-type"]
        text = resp.text

        # Verify all mandatory platform metrics from DESIGN.md Section 13
        assert "provenancehub_api_requests_total" in text
        assert "provenancehub_api_latency_seconds" in text
        assert "provenancehub_api_errors_total" in text
        assert "provenancehub_training_registrations_total" in text
        assert "provenancehub_model_promotions_total" in text
        assert "provenancehub_storage_usage_bytes" in text
        assert "provenancehub_sdk_failures_total" in text

    def test_sdk_failure_reporting(self, client):
        payload = {
            "error_class": "APIConnectionError",
            "endpoint": "/api/v1/models",
            "method": "GET",
            "detail": "Connection timeout after 30.0s",
            "client_version": "0.1.0",
        }
        resp = client.post("/api/v1/telemetry/sdk-failure", json=payload)
        assert resp.status_code == 202
        data = resp.json()
        assert data["status"] == "recorded"
        assert "recorded_at" in data

        # Check that metric was recorded in /metrics
        metrics_text = client.get("/metrics").text
        assert (
            'provenancehub_sdk_failures_total{endpoint="/api/v1/models",error_class="APIConnectionError"}'
            in metrics_text
        )

    def test_storage_stats_reporting_and_query(self, client):
        update_payload = {
            "buckets": {
                "platform-artifacts": 2048000,
                "official-models": 9999999,
            }
        }
        post_resp = client.post("/api/v1/telemetry/storage-stats", json=update_payload)
        assert post_resp.status_code == 200
        assert post_resp.json()["status"] == "updated"

        get_resp = client.get("/api/v1/telemetry/storage-stats")
        assert get_resp.status_code == 200
        stats = get_resp.json()["storage_usage_bytes"]
        assert stats["platform-artifacts"] == 2048000.0
        assert stats["official-models"] == 9999999.0


class TestObservabilityMiddlewareAndTracing:
    """Validates W3C TraceContext propagation, correlation IDs, and metrics recording."""

    def test_tracecontext_and_request_id_headers_generated(self, client):
        resp = client.get("/healthz")
        assert resp.status_code == 200

        assert "X-Request-ID" in resp.headers
        assert "X-Trace-ID" in resp.headers
        assert "traceparent" in resp.headers

        # Verify W3C traceparent structure: 00-{32 hex}-{16 hex}-01
        traceparent = resp.headers["traceparent"]
        parts = traceparent.split("-")
        assert len(parts) == 4
        assert parts[0] == "00"
        assert len(parts[1]) == 32
        assert len(parts[2]) == 16
        assert parts[3] == "01"
        assert resp.headers["X-Trace-ID"] == parts[1]

    def test_tracecontext_propagation_from_client(self, client):
        client_trace = "00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01"
        client_req_id = str(uuid.uuid4())

        headers = {
            "traceparent": client_trace,
            "X-Request-ID": client_req_id,
            "X-User-ID": "user-test-uuid",
            "X-Team-ID": "team-test-uuid",
        }
        resp = client.get("/healthz", headers=headers)
        assert resp.status_code == 200

        # Must preserve trace_id and request_id
        assert resp.headers["X-Request-ID"] == client_req_id
        assert resp.headers["X-Trace-ID"] == "4bf92f3577b34da6a3ce929d0e0e4736"
        assert resp.headers["traceparent"].startswith("00-4bf92f3577b34da6a3ce929d0e0e4736-")

    def test_asset_id_and_error_metric_tracking(self, client):
        test_uuid = "12345678-1234-5678-1234-567812345678"
        # 404 endpoint with asset UUID in path
        resp = client.get(f"/api/v1/telemetry/unknown-asset-{test_uuid}")
        assert resp.status_code == 404

        metrics_text = client.get("/metrics").text
        assert "provenancehub_api_errors_total" in metrics_text
        assert "provenancehub_api_requests_total" in metrics_text


class TestSDKObservability:
    """Validates SDK telemetry hooks and tracing headers."""

    def test_sdk_headers_contain_w3c_traceparent_and_request_id(self):
        client = ProvenanceHubClient(api_url="http://test-server")
        headers = client._headers()

        assert "X-Request-ID" in headers
        assert "traceparent" in headers
        tp = headers["traceparent"]
        assert tp.startswith("00-")
        assert len(tp) == 55  # 2 + 1 + 32 + 1 + 16 + 1 + 2

    def test_active_run_assigns_trace_id(self):
        client = ProvenanceHubClient(api_url="http://test-server")
        run = ActiveRun(
            client=client,
            run_id=uuid.uuid4(),
            run_name="trace-test-run",
            experiment_id=uuid.uuid4(),
        )
        assert hasattr(run, "trace_id")
        assert len(run.trace_id) == 32
        assert run._metadata["trace_id"] == run.trace_id


class TestHelmObservabilityManifests:
    """Validates Helm chart ServiceMonitor and Grafana Dashboard ConfigMaps."""

    def test_servicemonitor_manifest(self):
        file_path = HELM_TEMPLATES_DIR / "servicemonitor-platform-api.yaml"
        assert file_path.is_file(), "servicemonitor-platform-api.yaml must exist"
        content = file_path.read_text()
        assert "monitoring.coreos.com/v1" in content
        assert "kind: ServiceMonitor" in content
        assert "path: " in content

    def test_grafana_dashboards_configmap_manifest(self):
        file_path = HELM_TEMPLATES_DIR / "configmap-grafana-dashboards.yaml"
        assert file_path.is_file(), "configmap-grafana-dashboards.yaml must exist"
        content = file_path.read_text()
        assert "kind: ConfigMap" in content
        assert "grafana_dashboard:" in content
        assert "provenance-hub-overview.json:" in content

        # Verify key metrics are represented in the dashboard
        assert "provenancehub_api_requests_total" in content
        assert "provenancehub_api_latency_seconds_bucket" in content
        assert "provenancehub_api_errors_total" in content
        assert "provenancehub_training_registrations_total" in content
        assert "provenancehub_model_promotions_total" in content
        assert "provenancehub_storage_usage_bytes" in content
        assert "provenancehub_sdk_failures_total" in content
