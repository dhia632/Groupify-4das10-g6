"""Tests unitaires du moteur K-Means réel (format ProfileResponse) et du recalcul qualité."""
from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.exceptions import RequeteInvalide
from app.main import app
from app.models import QualiteGroupement
from app.schemas.demande import CritereCreate, DemandeCreate
from app.schemas.groupe import DeplacerIn
from app.schemas.profile import ProfileResponseDTO
from app.services.clustering_service import (
    CritereConfig,
    executer_clustering,
)
from app.services.demande_service import DemandeService


# Permet d'exécuter les tests de persistance sur SQLite en mémoire sans toucher PostgreSQL
@compiles(JSONB, "sqlite")
def _compile_jsonb_sqlite(element, compiler, **kw):
    return "JSON"


def _profils_sample() -> list[ProfileResponseDTO]:
    """12 profils respectant strictement le contrat ProfileResponse de Profiling."""
    donnees = [
        (1, "STU-01", 17.5, "COMPLETE", 100),
        (2, "STU-02", 16.8, "COMPLETE", 95),
        (3, "STU-03", 15.9, "COMPLETE", 90),
        (4, "STU-04", 16.2, "COMPLETE", 100),
        (5, "STU-05", 13.0, "IN_PROGRESS", 65),
        (6, "STU-06", 12.5, "IN_PROGRESS", 60),
        (7, "STU-07", 12.8, "IN_PROGRESS", 70),
        (8, "STU-08", 13.4, "IN_PROGRESS", 55),
        (9, "STU-09", 9.5, "EMPTY", 25),
        (10, "STU-10", 8.8, "EMPTY", 20),
        (11, "STU-11", 10.1, "EMPTY", 30),
        (12, "STU-12", 9.2, "EMPTY", 25),
    ]
    return [
        ProfileResponseDTO.model_validate(
            {
                "id": pid,
                "studentId": sid,
                "gpa": gpa,
                "status": status,
                "completionRate": rate,
                "updatedAt": datetime(2026, 12, 20, 10, 0, 0),
            }
        )
        for pid, sid, gpa, status, rate in donnees
    ]


@pytest.fixture()
def sqlite_db():
    engine = create_engine("sqlite:///:memory:", future=True)
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def test_kmeans_reproductible_meme_graine():
    profils = _profils_sample()
    r1 = executer_clustering(profils, nombre_groupes=3, graine_aleatoire=42)
    r2 = executer_clustering(profils, nombre_groupes=3, graine_aleatoire=42)

    assert r1.nombre_groupes == 3
    assert len(r1.clusters) == 3
    assert len(r1.affectations) == 12
    assert [(a.student_id, a.numero_cluster, a.numero_groupe, a.distance_centre) for a in r1.affectations] == [
        (a.student_id, a.numero_cluster, a.numero_groupe, a.distance_centre) for a in r2.affectations
    ]
    assert [(q.nom_indicateur, q.valeur, q.methode) for q in r1.qualites] == [
        (q.nom_indicateur, q.valeur, q.methode) for q in r2.qualites
    ]


def test_groupes_equilibres_heterogenes_et_metriques_comparees():
    profils = _profils_sample()
    res = executer_clustering(profils, nombre_groupes=3, graine_aleatoire=42)

    tailles: dict[int, int] = {}
    clusters_par_groupe: dict[int, set[int]] = {}
    for a in res.affectations:
        tailles[a.numero_groupe] = tailles.get(a.numero_groupe, 0) + 1
        clusters_par_groupe.setdefault(a.numero_groupe, set()).add(a.numero_cluster)
        assert "cluster" in a.explication.lower()
        assert f"groupe {a.numero_groupe}" in a.explication.lower()

    assert max(tailles.values()) - min(tailles.values()) <= 1
    assert all(len(cset) == 3 for cset in clusters_par_groupe.values())

    methodes = {q.methode for q in res.qualites}
    assert methodes == {"ML", "ALEATOIRE"}

    noms_ml = {q.nom_indicateur: q.valeur for q in res.qualites if q.methode == "ML"}
    assert "silhouette" in noms_ml and -1.0 <= noms_ml["silhouette"] <= 1.0
    assert noms_ml["equilibre_tailles"] == 1.0
    assert noms_ml["diversite_clusters_moyenne"] == 1.0

    # Centroïdes réels en échelle d'origine
    for c in res.clusters:
        assert "gpa" in c.centre_profil
        assert "completionRate" in c.centre_profil
        assert c.nombre_etudiants > 0


def test_imputation_valeurs_manquantes_et_criteres_ponderes():
    profils = _profils_sample()
    profils[0] = ProfileResponseDTO(student_id="STU-01", gpa=None, status=None, completion_rate=None)
    profils[5] = ProfileResponseDTO(student_id="STU-06", gpa=None, status="IN_PROGRESS", completion_rate=60)

    res = executer_clustering(
        profils,
        taille_groupe=4,
        graine_aleatoire=7,
        criteres=[
            CritereConfig(nom_critere="gpa", poids=2.0),
            CritereConfig(nom_critere="completionRate", poids=1.0),
        ],
    )
    assert res.nombre_groupes == 3
    assert len(res.affectations) == 12
    assert all(c.centre_profil.get("status") is None for c in res.clusters)


def test_cas_limites_profils_identiques_et_minimum():
    identiques = [
        ProfileResponseDTO(student_id=f"S-{i}", gpa=14.0, status="COMPLETE", completion_rate=80)
        for i in range(6)
    ]
    res = executer_clustering(identiques, nombre_groupes=2, graine_aleatoire=42)
    assert len(res.clusters) == 1
    assert all(a.distance_centre == 0.0 for a in res.affectations)
    assert not any(q.nom_indicateur == "silhouette" for q in res.qualites)

    deux = _profils_sample()[:2]
    res2 = executer_clustering(deux, nombre_groupes=2, graine_aleatoire=42)
    assert res2.nombre_groupes == 2
    assert len(res2.affectations) == 2


@pytest.mark.parametrize(
    "profils_fn,kwargs,expected_msg",
    [
        (lambda: [], {}, "Au moins 2 profils"),
        (lambda: _profils_sample()[:1], {}, "Au moins 2 profils"),
        (
            lambda: _profils_sample()[:4],
            {"nombre_groupes": 5},
            "Impossible de créer 5 groupes",
        ),
        (
            lambda: [
                ProfileResponseDTO(student_id="DUP", gpa=12.0, status="EMPTY", completion_rate=25),
                ProfileResponseDTO(student_id="DUP", gpa=14.0, status="COMPLETE", completion_rate=100),
            ],
            {},
            "doublon",
        ),
        (
            lambda: _profils_sample()[:4],
            {"criteres": [CritereConfig(nom_critere="skills", poids=1.0)]},
            "non supporté",
        ),
    ],
)
def test_cas_limites_erreurs(profils_fn, kwargs, expected_msg):
    with pytest.raises(RequeteInvalide, match=expected_msg):
        executer_clustering(profils_fn(), **kwargs)


def test_persistance_et_recalcul_qualite_apres_deplacement(sqlite_db):
    service = DemandeService(sqlite_db)
    demande = service.creer_demande(
        DemandeCreate(
            id_cours=12,
            id_enseignant=1,
            nombre_groupes=3,
            graine_aleatoire=42,
            criteres=[CritereCreate(nom_critere="gpa", poids=1.0)],
        )
    )
    service.executer_avec_profils(demande.id, _profils_sample())
    assert demande.etat == "PROPOSE"
    assert demande.version_modele == "kmeans-stratified-v1"

    groupes = service.lister_groupes(demande.id)
    g1, g2 = groupes[0], groupes[1]
    etudiant_a_deplacer = g1.etudiants[0].id_etudiant

    # Déplacement manuel -> doit recalculer equilibre_tailles (< 1.0 désormais : 3/5/4)
    service.deplacer_etudiant(
        demande.id,
        DeplacerIn(id_etudiant=etudiant_a_deplacer, groupe_cible_id=g2.id, id_enseignant=1),
    )

    qualites = (
        sqlite_db.query(QualiteGroupement)
        .filter_by(demande_id=demande.id, methode="ML")
        .all()
    )
    map_q = {q.nom_indicateur: q.valeur for q in qualites}
    assert map_q["equilibre_tailles"] == 0.6  # 1 - (5 - 3) / 5 = 0.6
    assert "ecart_type_gpa_estime_groupes" in map_q
    assert "diversite_clusters_moyenne" in map_q


def test_endpoint_executer_refuse_donnees_fictives(monkeypatch):
    """POST /api/clustering/demandes/{id}/executer doit renvoyer 503 RFC 9457 si Profiling est indisponible."""
    from app.clients.exceptions import ServiceIndisponible
    import app.services.demande_service as demande_service_mod

    monkeypatch.setattr(
        demande_service_mod,
        "recuperer_tous_les_profils",
        lambda: (_ for _ in ()).throw(
            ServiceIndisponible("PROFILING-SERVICE", "Eureka est injoignable")
        ),
    )

    client = TestClient(app, raise_server_exceptions=False)
    created_id = None
    try:
        r_create = client.post(
            "/api/clustering/demandes",
            json={"idCours": 99, "idEnseignant": 1, "nombreGroupes": 2},
        )
        assert r_create.status_code == 201
        created_id = r_create.json()["id"]

        r_exec = client.post(f"/api/clustering/demandes/{created_id}/executer")
        assert r_exec.status_code == 503
        assert "application/problem+json" in r_exec.headers.get("content-type", "")
        assert "Eureka est injoignable" in r_exec.json()["detail"]

        # Vérifie qu'aucun groupe artificiel n'a été créé
        r_grp = client.get(f"/api/clustering/demandes/{created_id}/groupes")
        assert r_grp.status_code == 200 and r_grp.json() == []
    finally:
        if created_id is not None:
            client.delete(f"/api/clustering/demandes/{created_id}")


def test_put_modifier_demande_en_attente_et_refus_apres_execution(monkeypatch):
    """PUT /api/clustering/demandes/{id} fonctionne en EN_ATTENTE, refuse 404/409/400."""
    import app.services.demande_service as demande_service_mod

    profils = [
        ProfileResponseDTO(id=i, student_id=f"UPD-{i}", gpa=10.0 + i, status="IN_PROGRESS", completion_rate=25 * (i % 4 + 1))
        for i in range(6)
    ]
    monkeypatch.setattr(demande_service_mod, "recuperer_tous_les_profils", lambda: profils)

    client = TestClient(app, raise_server_exceptions=False)
    created_id = None
    try:
        # 404 sur demande inexistante
        r_404 = client.put("/api/clustering/demandes/99999", json={"nombreGroupes": 3})
        assert r_404.status_code == 404
        assert "application/problem+json" in r_404.headers.get("content-type", "")

        # Création à l'état EN_ATTENTE
        r_create = client.post(
            "/api/clustering/demandes",
            json={
                "idCours": 44,
                "idEnseignant": 1,
                "algorithme": "KMEANS",
                "nombreGroupes": 2,
                "graineAleatoire": 42,
                "criteres": [{"nomCritere": "gpa", "poids": 1.0, "typeCritere": "NUMERIQUE"}],
            },
        )
        assert r_create.status_code == 201
        created_id = r_create.json()["id"]

        # 400 validation Pydantic invalide
        r_400 = client.put(
            f"/api/clustering/demandes/{created_id}",
            json={"nombreGroupes": 0},
        )
        assert r_400.status_code == 400
        assert "application/problem+json" in r_400.headers.get("content-type", "")

        # 200 mise à jour valide tant que EN_ATTENTE
        r_put = client.put(
            f"/api/clustering/demandes/{created_id}",
            json={
                "nombreGroupes": 3,
                "graineAleatoire": 99,
                "criteres": [
                    {"nomCritere": "gpa", "poids": 2.0, "typeCritere": "NUMERIQUE"},
                    {"nomCritere": "completionRate", "poids": 1.0, "typeCritere": "NUMERIQUE"},
                ],
            },
        )
        assert r_put.status_code == 200, r_put.text
        updated = r_put.json()
        assert updated["nombreGroupes"] == 3
        assert updated["graineAleatoire"] == 99
        assert len(updated["criteres"]) == 2
        assert updated["etat"] == "EN_ATTENTE"

        # Exécution -> passage à PROPOSE
        r_exec = client.post(f"/api/clustering/demandes/{created_id}/executer")
        assert r_exec.status_code == 202 and r_exec.json()["etat"] == "PROPOSE"

        # 409 Conflict après exécution
        r_409 = client.put(
            f"/api/clustering/demandes/{created_id}",
            json={"nombreGroupes": 2},
        )
        assert r_409.status_code == 409
        assert "application/problem+json" in r_409.headers.get("content-type", "")
    finally:
        if created_id is not None:
            client.delete(f"/api/clustering/demandes/{created_id}")


def test_openapi_documente_gateway_401_et_403():
    """Vérifie la présence de servers (Gateway), HTTPBearer, 401 et 403 sur les routes protégées."""
    spec = app.openapi()
    assert spec["servers"][0]["url"] == "http://localhost:8093"
    assert "HTTPBearer" in spec["components"]["securitySchemes"]

    protected = [
        (path, method, meta)
        for path, ops in spec["paths"].items()
        for method, meta in ops.items()
        if path.startswith("/api/clustering/demandes")
    ]
    assert len(protected) == 12  # 11 existantes + PUT /api/clustering/demandes/{demande_id}
    for path, method, meta in protected:
        assert "401" in meta["responses"], f"401 manquant sur {method.upper()} {path}"
        assert "403" in meta["responses"], f"403 manquant sur {method.upper()} {path}"
        assert meta.get("security") == [{"HTTPBearer": []}]


def test_creer_demande_accepte_champs_optionnels_null():
    """Compatibilité Jackson/OpenFeign : null explicites sur les champs optionnels utilisent les défauts."""
    client = TestClient(app, raise_server_exceptions=False)
    created_ids = []
    try:
        r1 = client.post(
            "/api/clustering/demandes",
            json={
                "idCours": 12,
                "idEnseignant": 1,
                "algorithme": None,
                "nombreGroupes": 2,
                "tailleGroupe": None,
                "graineAleatoire": None,
                "criteres": None,
            },
        )
        assert r1.status_code == 201, r1.text
        d1 = r1.json()
        created_ids.append(d1["id"])
        assert d1["algorithme"] == "KMEANS"
        assert d1["graineAleatoire"] == 42
        assert d1["criteres"] == []

        r2 = client.post(
            "/api/clustering/demandes",
            json={
                "idCours": 12,
                "idEnseignant": 1,
                "algorithme": None,
                "criteres": [{"nomCritere": "gpa", "poids": None, "typeCritere": None}],
            },
        )
        assert r2.status_code == 201, r2.text
        d2 = r2.json()
        created_ids.append(d2["id"])
        assert d2["criteres"][0]["poids"] == 1.0
        assert d2["criteres"][0]["typeCritere"] == "NUMERIQUE"
    finally:
        for cid in created_ids:
            client.delete(f"/api/clustering/demandes/{cid}")

