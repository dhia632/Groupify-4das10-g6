"""Validation JWT RS256 (Keycloak) configurable par variables d'environnement.

Règles :
  - AUTH_ENABLED=false par défaut : aucune authentification n'est imposée tant que
    le contrat Keycloak n'est pas confirmé avec l'équipe.
  - Aucun realm, port Keycloak, client, rôle ni permission n'est codé en dur.
  - Lorsque AUTH_ENABLED=true : vérifie la signature RS256 (via JWKS), `exp`, `iss`
    et `aud` (lorsque KEYCLOAK_AUDIENCE est renseigné).
"""
import logging
import time
from typing import Any, Dict, List, Optional, Sequence

import httpx
import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt.algorithms import RSAAlgorithm

from app import config
from app.exceptions import AppError

logger = logging.getLogger(__name__)

_bearer_scheme = HTTPBearer(auto_error=False)
_JWKS_CACHE_TTL_SECONDS = 300
_jwks_cache: Optional[tuple[float, List[Dict[str, Any]]]] = None


def clear_jwks_cache() -> None:
    """Vide le cache JWKS (utile pour les tests et la rotation de clés)."""
    global _jwks_cache
    _jwks_cache = None


def _unauthorized(detail: str) -> AppError:
    return AppError(status_code=401, detail=detail)


def _fetch_jwks(force_refresh: bool = False) -> List[Dict[str, Any]]:
    """Télécharge et met en cache les clés publiques JWKS depuis KEYCLOAK_JWKS_URL."""
    global _jwks_cache
    now = time.monotonic()

    if not force_refresh and _jwks_cache is not None and _jwks_cache[0] > now:
        return _jwks_cache[1]

    if not config.KEYCLOAK_JWKS_URL:
        raise AppError(
            status_code=503,
            title="Configuration sécurité incomplète",
            detail="AUTH_ENABLED=true mais KEYCLOAK_JWKS_URL n'est pas configuré.",
        )

    try:
        response = httpx.get(
            config.KEYCLOAK_JWKS_URL,
            headers={"Accept": "application/json"},
            timeout=3.0,
        )
        if response.status_code != 200:
            raise AppError(
                status_code=503,
                title="Serveur d'authentification indisponible",
                detail=f"Impossible de récupérer les clés JWKS (HTTP {response.status_code}).",
            )
        data = response.json()
        keys = data.get("keys")
        if not isinstance(keys, list) or not keys:
            raise AppError(
                status_code=503,
                title="Réponse JWKS invalide",
                detail="Le document JWKS ne contient aucune clé publique valide.",
            )
    except AppError:
        raise
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning("Erreur lors de la récupération du JWKS : %s", exc)
        raise AppError(
            status_code=503,
            title="Serveur d'authentification indisponible",
            detail="Impossible de joindre l'endpoint JWKS configuré.",
        ) from exc

    _jwks_cache = (now + _JWKS_CACHE_TTL_SECONDS, keys)
    return keys


def _select_signing_key(token: str) -> Any:
    """Sélectionne la clé RSA publique correspondant au `kid` du jeton."""
    try:
        unverified_header = jwt.get_unverified_header(token)
    except jwt.InvalidTokenError as exc:
        raise _unauthorized("En-tête JWT invalide.") from exc

    if unverified_header.get("alg") != "RS256":
        raise _unauthorized("Algorithme JWT non autorisé : seul RS256 est accepté.")

    kid = unverified_header.get("kid")
    for attempt in range(2):
        keys = _fetch_jwks(force_refresh=(attempt == 1))
        for jwk in keys:
            if jwk.get("kty") != "RSA":
                continue
            if kid and jwk.get("kid") != kid:
                continue
            try:
                return RSAAlgorithm.from_jwk(jwk)
            except Exception as exc:
                raise _unauthorized("Clé publique JWKS inutilisable.") from exc

    raise _unauthorized("Aucune clé publique correspondante trouvée pour ce jeton.")


def verify_jwt_token(token: str) -> Dict[str, Any]:
    """Valide signature RS256, `exp`, `iss` et `aud` (si configurée) d'un jeton JWT."""
    if not config.KEYCLOAK_ISSUER_URL:
        raise AppError(
            status_code=503,
            title="Configuration sécurité incomplète",
            detail="AUTH_ENABLED=true mais KEYCLOAK_ISSUER_URL n'est pas configuré.",
        )

    public_key = _select_signing_key(token)

    verify_aud = bool(config.KEYCLOAK_AUDIENCE)
    decode_kwargs: Dict[str, Any] = {
        "algorithms": ["RS256"],
        "issuer": config.KEYCLOAK_ISSUER_URL,
        "options": {
            "require": ["exp", "iss"],
            "verify_aud": verify_aud,
        },
    }
    if verify_aud:
        decode_kwargs["audience"] = config.KEYCLOAK_AUDIENCE

    try:
        return jwt.decode(token, public_key, **decode_kwargs)
    except jwt.ExpiredSignatureError as exc:
        raise _unauthorized("Jeton JWT expiré.") from exc
    except jwt.InvalidIssuerError as exc:
        raise _unauthorized("Émetteur (iss) du jeton JWT invalide.") from exc
    except jwt.InvalidAudienceError as exc:
        raise _unauthorized("Audience (aud) du jeton JWT invalide.") from exc
    except jwt.InvalidTokenError as exc:
        raise _unauthorized("Jeton JWT invalide.") from exc


def require_auth(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer_scheme),
) -> Optional[Dict[str, Any]]:
    """Dépendance FastAPI protégeant les routes métier uniquement si AUTH_ENABLED=true."""
    if not config.AUTH_ENABLED:
        return None

    if (
        credentials is None
        or credentials.scheme.lower() != "bearer"
        or not credentials.credentials
    ):
        raise _unauthorized("Jeton Bearer manquant ou mal formé.")

    return verify_jwt_token(credentials.credentials)


def _extract_roles(claims: Dict[str, Any], claim_path: str) -> set[str]:
    """Extrait les rôles d'un claim JWT configuré (plat ou imbriqué par points)."""
    current: Any = claims
    for part in claim_path.split("."):
        if not isinstance(current, dict) or part not in current:
            return set()
        current = current[part]

    if isinstance(current, (list, tuple, set)):
        return {str(item) for item in current}
    return set()


def require_roles(allowed_roles: Sequence[str]):
    """Crée une dépendance FastAPI vérifiant l'authentification (401) puis le rôle (403).

    Aucun nom de rôle ni nom de claim n'est inventé : le claim est lu depuis
    `KEYCLOAK_ROLES_CLAIM` dans les variables d'environnement.
    """
    required = {str(r).strip() for r in allowed_roles if str(r).strip()}

    def _checker(
        claims: Optional[Dict[str, Any]] = Depends(require_auth),
    ) -> Optional[Dict[str, Any]]:
        if not config.AUTH_ENABLED:
            return None
        if not required:
            return claims
        if not config.KEYCLOAK_ROLES_CLAIM:
            raise AppError(
                status_code=503,
                title="Configuration sécurité incomplète",
                detail="KEYCLOAK_ROLES_CLAIM doit être configuré pour vérifier les rôles.",
            )
        user_roles = _extract_roles(claims or {}, config.KEYCLOAK_ROLES_CLAIM)
        if not user_roles.intersection(required):
            raise AppError(
                status_code=403,
                detail="Rôle insuffisant pour effectuer cette opération.",
            )
        return claims

    return _checker
