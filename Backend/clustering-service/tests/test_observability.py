"""Tests d'observabilité : /health, /info, logs JSON et X-Correlation-Id."""
import json
import logging

from fastapi.testclient import TestClient

from app.main import app
from app.observability import CORRELATION_ID_HEADER, JsonLogFormatter


def test_health_endpoint():
    client = TestClient(app)
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "UP"
    assert body["service"] == "CLUSTERING-SERVICE"
    assert body["checks"]["postgresql"]["status"] == "UP"
    assert body["checks"]["rabbitmq"]["status"] == "not_configured"


def test_info_endpoint():
    client = TestClient(app)
    r = client.get("/info")
    assert r.status_code == 200
    body = r.json()
    assert body["service"] == "CLUSTERING-SERVICE"
    assert body["version"] == "1.0.0"
    assert body["port"] == 8086
    assert body["modelVersion"] == "kmeans-stratified-v1"


def test_correlation_id_propagation_and_generation():
    client = TestClient(app)

    r_gen = client.get("/info")
    assert CORRELATION_ID_HEADER in r_gen.headers
    assert len(r_gen.headers[CORRELATION_ID_HEADER]) > 10

    custom_id = "corr-awd-test-12345"
    r_prop = client.get("/info", headers={CORRELATION_ID_HEADER: custom_id})
    assert r_prop.headers[CORRELATION_ID_HEADER] == custom_id


def test_json_log_formatter():
    formatter = JsonLogFormatter()
    record = logging.LogRecord(
        name="test.logger",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="hello structured log",
        args=(),
        exc_info=None,
    )
    rendered = formatter.format(record)
    parsed = json.loads(rendered)
    assert parsed["level"] == "INFO"
    assert parsed["service"] == "CLUSTERING-SERVICE"
    assert parsed["message"] == "hello structured log"
    assert "timestamp" in parsed
    assert "correlationId" in parsed
