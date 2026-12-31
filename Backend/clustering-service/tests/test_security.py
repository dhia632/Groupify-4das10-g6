"""Tests pytest de la sécurité JWT RS256 (Keycloak) sur les vraies routes FastAPI."""
from datetime import datetime, timedelta, timezone
import json

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from jwt.algorithms import RSAAlgorithm

from app import config, security
from app.main import app

TEST_ISSUER = "https://auth.example.test/realms/unconfirmed"
TEST_JWKS_URL = f"{TEST_ISSUER}/protocol/openid-connect/certs"
TEST_AUDIENCE = "test-client-id"
TEST_KID = "test-rsa-key-1"


@pytest.fixture(scope="module")
def rsa_keys():
    """Génère une paire de clés RSA 2048 bits éphémère (aucun secret stocké)."""
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    other_private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk = json.loads(RSAAlgorithm.to_jwk(private_key.public_key()))
    jwk["kid"] = TEST_KID
    jwk["use"] = "sig"
    jwk["alg"] = "RS256"
    return private_key, other_private_key, {"keys": [jwk]}


def _make_token(
    private_key,
    *,
    iss: str = TEST_ISSUER,
    aud: str | None = TEST_AUDIENCE,
    exp_delta: timedelta = timedelta(minutes=10),
    alg: str = "RS256",
    kid: str = TEST_KID,
) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": "teacher-test",
        "iss": iss,
        "iat": int(now.timestamp()),
        "exp": int((now + exp_delta).timestamp()),
    }
    if aud is not None:
        payload["aud"] = aud
    headers = {"kid": kid} if kid else {}
    return jwt.encode(payload, private_key, algorithm=alg, headers=headers)


@pytest.fixture(autouse=True)
def _clean_security_state(monkeypatch):
    security.clear_jwks_cache()
    monkeypatch.setattr(config, "AUTH_ENABLED", False)
    monkeypatch.setattr(config, "KEYCLOAK_ISSUER_URL", "")
    monkeypatch.setattr(config, "KEYCLOAK_JWKS_URL", "")
    monkeypatch.setattr(config, "KEYCLOAK_AUDIENCE", "")


def _enable_auth(monkeypatch, jwks_doc, audience: str = TEST_AUDIENCE):
    monkeypatch.setattr(config, "AUTH_ENABLED", True)
    monkeypatch.setattr(config, "KEYCLOAK_ISSUER_URL", TEST_ISSUER)
    monkeypatch.setattr(config, "KEYCLOAK_JWKS_URL", TEST_JWKS_URL)
    monkeypatch.setattr(config, "KEYCLOAK_AUDIENCE", audience)

    def fake_jwks_get(url, headers=None, timeout=None):
        req = httpx.Request("GET", url)
        return httpx.Response(200, json=jwks_doc, request=req)

    monkeypatch.setattr(security.httpx, "get", fake_jwks_get)


def _assert_401_problem(resp):
    assert resp.status_code == 401, f"Expected 401, got {resp.status_code}: {resp.text}"
    assert "application/problem+json" in resp.headers.get("content-type", "")
    body = resp.json()
    assert body["status"] == 401
    for key in ("type", "title", "detail", "instance"):
        assert key in body


def test_auth_desactivee_par_defaut_laisse_routes_ouvertes():
    client = TestClient(app)
    assert client.get("/health").status_code == 200
    assert client.get("/info").status_code == 200
    assert client.get("/api/clustering/demandes").status_code == 200


def test_health_et_info_restent_publics_quand_auth_activee(monkeypatch, rsa_keys):
    _, _, jwks_doc = rsa_keys
    _enable_auth(monkeypatch, jwks_doc)
    client = TestClient(app)

    assert client.get("/health").status_code == 200
    assert client.get("/info").status_code == 200


def test_routes_metier_refusent_sans_token_quand_auth_activee(monkeypatch, rsa_keys):
    _, _, jwks_doc = rsa_keys
    _enable_auth(monkeypatch, jwks_doc)
    client = TestClient(app)

    _assert_401_problem(client.get("/api/clustering/demandes"))
    _assert_401_problem(client.get("/api/clustering/demandes/1/groupes"))
    _assert_401_problem(client.post("/api/clustering/demandes", json={"idCours": 1, "idEnseignant": 1}))
    _assert_401_problem(
        client.get("/api/clustering/demandes", headers={"Authorization": "Basic abcdef"})
    )


def test_routes_metier_refusent_tokens_invalides_ou_expires(monkeypatch, rsa_keys):
    priv, other_priv, jwks_doc = rsa_keys
    _enable_auth(monkeypatch, jwks_doc)
    client = TestClient(app)

    # 1. Token mal formé
    _assert_401_problem(
        client.get("/api/clustering/demandes", headers={"Authorization": "Bearer not-a-jwt"})
    )

    # 2. Mauvaise signature RSA
    bad_sig = _make_token(other_priv)
    _assert_401_problem(
        client.get("/api/clustering/demandes", headers={"Authorization": f"Bearer {bad_sig}"})
    )

    # 3. Token expiré
    expired = _make_token(priv, exp_delta=timedelta(minutes=-5))
    _assert_401_problem(
        client.get("/api/clustering/demandes", headers={"Authorization": f"Bearer {expired}"})
    )

    # 4. Mauvais issuer (iss)
    bad_iss = _make_token(priv, iss="https://evil.example.test/realms/fake")
    _assert_401_problem(
        client.get("/api/clustering/demandes", headers={"Authorization": f"Bearer {bad_iss}"})
    )

    # 5. Mauvaise audience (aud)
    bad_aud = _make_token(priv, aud="wrong-client")
    _assert_401_problem(
        client.get("/api/clustering/demandes", headers={"Authorization": f"Bearer {bad_aud}"})
    )


def test_routes_metier_acceptent_token_rs256_valide(monkeypatch, rsa_keys):
    priv, _, jwks_doc = rsa_keys
    _enable_auth(monkeypatch, jwks_doc)
    client = TestClient(app)

    valid_token = _make_token(priv)
    r = client.get("/api/clustering/demandes", headers={"Authorization": f"Bearer {valid_token}"})
    assert r.status_code == 200

    r_grp = client.get(
        "/api/clustering/demandes/1/groupes",
        headers={"Authorization": f"Bearer {valid_token}"},
    )
    assert r_grp.status_code == 200


def test_audience_non_verifiee_si_non_configuree(monkeypatch, rsa_keys):
    priv, _, jwks_doc = rsa_keys
    _enable_auth(monkeypatch, jwks_doc, audience="")
    client = TestClient(app)

    token_without_aud = _make_token(priv, aud=None)
    r = client.get(
        "/api/clustering/demandes",
        headers={"Authorization": f"Bearer {token_without_aud}"},
    )
    assert r.status_code == 200


def _make_token_with_claims(private_key, extra_claims: dict, exp_delta: timedelta = timedelta(minutes=10)) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": "user-test",
        "iss": TEST_ISSUER,
        "aud": TEST_AUDIENCE,
        "iat": int(now.timestamp()),
        "exp": int((now + exp_delta).timestamp()),
        **extra_claims,
    }
    return jwt.encode(payload, private_key, algorithm="RS256", headers={"kid": TEST_KID})


def test_require_roles_401_403_et_200(monkeypatch, rsa_keys):
    """Teste require_roles sur une vraie route FastAPI de test (claim et rôles génériques de test)."""
    from fastapi import Depends, FastAPI
    from app.exceptions import register_exception_handlers

    priv, other_priv, jwks_doc = rsa_keys
    probe_app = FastAPI()
    register_exception_handlers(probe_app)

    @probe_app.get("/protected", dependencies=[Depends(security.require_roles(["ROLE_ALLOWED_TEST"]))])
    def protected_route():
        return {"ok": True}

    probe_client = TestClient(probe_app, raise_server_exceptions=False)

    # AUTH_ENABLED=false -> ouvert
    monkeypatch.setattr(config, "AUTH_ENABLED", False)
    assert probe_client.get("/protected").status_code == 200

    # AUTH_ENABLED=true avec un claim configurable (imbriqué par points)
    _enable_auth(monkeypatch, jwks_doc)
    monkeypatch.setattr(config, "KEYCLOAK_ROLES_CLAIM", "custom_access.roles")

    # 1. Sans token -> 401
    _assert_401_problem(probe_client.get("/protected"))

    # 2. Token invalide (mauvaise signature) -> 401
    bad_tok = _make_token_with_claims(other_priv, {"custom_access": {"roles": ["ROLE_ALLOWED_TEST"]}})
    _assert_401_problem(probe_client.get("/protected", headers={"Authorization": f"Bearer {bad_tok}"}))

    # 3. Token expiré -> 401
    exp_tok = _make_token_with_claims(
        priv, {"custom_access": {"roles": ["ROLE_ALLOWED_TEST"]}}, exp_delta=timedelta(minutes=-2)
    )
    _assert_401_problem(probe_client.get("/protected", headers={"Authorization": f"Bearer {exp_tok}"}))

    # 4. Token valide MAIS mauvais rôle -> 403 RFC 9457
    wrong_role_tok = _make_token_with_claims(priv, {"custom_access": {"roles": ["ROLE_OTHER_TEST"]}})
    r_403 = probe_client.get("/protected", headers={"Authorization": f"Bearer {wrong_role_tok}"})
    assert r_403.status_code == 403
    assert "application/problem+json" in r_403.headers.get("content-type", "")
    assert r_403.json()["status"] == 403

    # 5. Token valide AVEC rôle autorisé -> 200
    ok_tok = _make_token_with_claims(priv, {"custom_access": {"roles": ["ROLE_ALLOWED_TEST"]}})
    r_200 = probe_client.get("/protected", headers={"Authorization": f"Bearer {ok_tok}"})
    assert r_200.status_code == 200 and r_200.json() == {"ok": True}

    # 6. KEYCLOAK_ROLES_CLAIM vide -> 503 (ne devine jamais le claim)
    monkeypatch.setattr(config, "KEYCLOAK_ROLES_CLAIM", "")
    r_503 = probe_client.get("/protected", headers={"Authorization": f"Bearer {ok_tok}"})
    assert r_503.status_code == 503

