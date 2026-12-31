"""Tests unitaires (mocks) du client REST Profiling, retries GET, pagination et circuit breaker."""
import httpx
import pytest
from fastapi.testclient import TestClient

from app.clients import profiling_client
from app.clients.circuit_breaker import CircuitBreaker, CircuitState
from app.clients.exceptions import (
    ReponseInvalide,
    RessourceIntrouvable,
    ServiceIndisponible,
)
from app.main import app
from app.observability import CORRELATION_ID_HEADER, _correlation_id_ctx
from app.schemas.profile import ProfileResponseDTO


def _fake_response(status_code: int, json_data=None, text: str = "") -> httpx.Response:
    req = httpx.Request("GET", "http://127.0.0.1:8082/api/profiles")
    if json_data is not None:
        return httpx.Response(status_code, json=json_data, request=req)
    return httpx.Response(status_code, text=text, request=req)


@pytest.fixture(autouse=True)
def _reset_breaker(monkeypatch):
    profiling_client.profiling_breaker.reset()
    monkeypatch.setattr(profiling_client, "resoudre_url", lambda _: "http://127.0.0.1:8082")
    monkeypatch.setattr(profiling_client.time, "sleep", lambda _: None)


def test_propagation_correlation_id_et_profil_valide(monkeypatch):
    captured = {}

    def fake_get(url, params=None, headers=None, timeout=None):
        captured["url"] = url
        captured["headers"] = headers
        captured["timeout"] = timeout
        return _fake_response(
            200,
            {
                "id": 10,
                "studentId": "STU-10",
                "gpa": 15.5,
                "status": "COMPLETE",
                "completionRate": 100,
                "updatedAt": "2026-12-26T01:00:00",
            },
        )

    monkeypatch.setattr(profiling_client.httpx, "get", fake_get)
    token = _correlation_id_ctx.set("corr-ml-to-prof-1")
    try:
        dto = profiling_client.recuperer_profil("STU-10")
    finally:
        _correlation_id_ctx.reset(token)

    assert dto.student_id == "STU-10"
    assert dto.gpa == 15.5
    assert captured["headers"][CORRELATION_ID_HEADER] == "corr-ml-to-prof-1"
    assert captured["timeout"] > 0


def test_pagination_complete_format_classique(monkeypatch):
    pages = {
        0: {
            "content": [
                {"id": 1, "studentId": "S1", "gpa": 12.0, "status": "IN_PROGRESS", "completionRate": 25},
                {"id": 2, "studentId": "S2", "gpa": 16.0, "status": "COMPLETE", "completionRate": 100},
            ],
            "totalPages": 2,
            "last": False,
        },
        1: {
            "content": [
                {"id": 3, "studentId": "S3", "gpa": 9.5, "status": "EMPTY", "completionRate": 0},
            ],
            "totalPages": 2,
            "last": True,
        },
    }
    calls = []

    def fake_get(url, params=None, headers=None, timeout=None):
        calls.append(params["page"])
        return _fake_response(200, pages[params["page"]])

    monkeypatch.setattr(profiling_client.httpx, "get", fake_get)
    profils = profiling_client.recuperer_tous_les_profils(page_size=2)
    assert calls == [0, 1]
    assert [p.student_id for p in profils] == ["S1", "S2", "S3"]


def test_pagination_complete_format_via_dto(monkeypatch):
    pages = {
        0: {
            "content": [{"id": 1, "studentId": "S1", "gpa": 14.0, "status": "COMPLETE", "completionRate": 100}],
            "page": {"size": 1, "number": 0, "totalElements": 2, "totalPages": 2},
        },
        1: {
            "content": [{"id": 2, "studentId": "S2", "gpa": 11.0, "status": "IN_PROGRESS", "completionRate": 25}],
            "page": {"size": 1, "number": 1, "totalElements": 2, "totalPages": 2},
        },
    }
    monkeypatch.setattr(
        profiling_client.httpx,
        "get",
        lambda url, params=None, headers=None, timeout=None: _fake_response(200, pages[params["page"]]),
    )
    profils = profiling_client.recuperer_tous_les_profils(page_size=1)
    assert [p.student_id for p in profils] == ["S1", "S2"]


def test_validation_dto_invalide_retourne_502(monkeypatch):
    monkeypatch.setattr(
        profiling_client.httpx,
        "get",
        lambda *a, **k: _fake_response(200, {"id": 1, "gpa": 99.0}),  # studentId manquant & gpa > 20
    )
    with pytest.raises(ReponseInvalide) as exc_info:
        profiling_client.recuperer_profil("S1")
    assert exc_info.value.status_code == 502


def test_retry_get_sur_erreur_transitoire_mais_pas_sur_404(monkeypatch):
    attempts = {"count": 0}
    requested_urls = []

    def flaky_get(url, *a, **k):
        requested_urls.append(url)
        attempts["count"] += 1
        if attempts["count"] == 1:
            return _fake_response(503)
        return _fake_response(200, text="Bonjour")

    monkeypatch.setattr(profiling_client.httpx, "get", flaky_get)
    assert profiling_client.tester_communication() == "Bonjour"
    assert attempts["count"] == 2
    assert all(url.endswith("/api/hello") for url in requested_urls)

    # 404 -> 1 seule tentative, aucun retry
    attempts["count"] = 0

    def not_found_get(*a, **k):
        attempts["count"] += 1
        return _fake_response(404)

    monkeypatch.setattr(profiling_client.httpx, "get", not_found_get)
    with pytest.raises(RessourceIntrouvable):
        profiling_client.recuperer_profil("INCONNU")
    assert attempts["count"] == 1


def test_circuit_breaker_open_puis_half_open_puis_closed(monkeypatch):
    import app.clients.circuit_breaker as cb_mod

    now = {"t": 100.0}
    monkeypatch.setattr(cb_mod.time, "monotonic", lambda: now["t"])

    cb = CircuitBreaker("test", failure_threshold=2, recovery_timeout=5.0)
    assert cb.state == CircuitState.CLOSED
    assert cb.allow_request() is True
    cb.record_failure()
    assert cb.state == CircuitState.CLOSED
    cb.record_failure()
    assert cb.state == CircuitState.OPEN
    assert cb.allow_request() is False

    now["t"] += 5.1
    assert cb.state == CircuitState.HALF_OPEN
    assert cb.allow_request() is True
    assert cb.allow_request() is False  # une seule sonde autorisée
    cb.record_success()
    assert cb.state == CircuitState.CLOSED


def test_circuit_breaker_coupe_les_appels_profiling(monkeypatch):
    calls = {"count": 0}

    def always_timeout(*a, **k):
        calls["count"] += 1
        raise httpx.TimeoutException("timeout")

    monkeypatch.setattr(profiling_client.httpx, "get", always_timeout)
    monkeypatch.setattr(profiling_client.config, "PROFILING_MAX_RETRIES", 0)
    monkeypatch.setattr(profiling_client.profiling_breaker, "failure_threshold", 2)

    with pytest.raises(ServiceIndisponible):
        profiling_client.tester_communication()
    with pytest.raises(ServiceIndisponible):
        profiling_client.tester_communication()

    assert calls["count"] == 2
    assert profiling_client.profiling_breaker.state == CircuitState.OPEN

    # L'appel suivant est bloqué immédiatement par le circuit breaker sans appeler HTTPX
    with pytest.raises(ServiceIndisponible, match="Circuit breaker ouvert"):
        profiling_client.tester_communication()
    assert calls["count"] == 2


def test_endpoint_executer_avec_profils_mockes(monkeypatch):
    import app.services.demande_service as demande_service_mod

    profils = [
        ProfileResponseDTO(id=i, student_id=f"MOCK-{i}", gpa=10.0 + i, status="IN_PROGRESS", completion_rate=25 * (i % 4 + 1))
        for i in range(6)
    ]
    monkeypatch.setattr(demande_service_mod, "recuperer_tous_les_profils", lambda: profils)

    client = TestClient(app, raise_server_exceptions=False)
    created_id = None
    try:
        r_create = client.post(
            "/api/clustering/demandes",
            json={"idCours": 77, "idEnseignant": 1, "nombreGroupes": 2, "graineAleatoire": 42},
        )
        assert r_create.status_code == 201
        created_id = r_create.json()["id"]

        r_exec = client.post(f"/api/clustering/demandes/{created_id}/executer")
        assert r_exec.status_code == 202
        assert r_exec.json()["etat"] == "PROPOSE"

        r_grp = client.get(f"/api/clustering/demandes/{created_id}/groupes")
        assert r_grp.status_code == 200 and len(r_grp.json()) == 2

        r_qual = client.get(f"/api/clustering/demandes/{created_id}/qualite")
        assert r_qual.status_code == 200
        methodes = {q["methode"] for q in r_qual.json()}
        assert methodes == {"ML", "ALEATOIRE"}
    finally:
        if created_id is not None:
            client.delete(f"/api/clustering/demandes/{created_id}")
