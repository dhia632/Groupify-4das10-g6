"""POST /api/clustering, filtre par étudiants et boîte d'envoi de l'événement `groups.created`."""
import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest
from fastapi.testclient import TestClient

from app import config
from app.clients import profiling_client
from app.database import SessionLocal
from app.exceptions import RequeteInvalide
from app.main import app
from app.messaging import outbox
from app.messaging.rabbitmq_manager import RabbitMQManager
from app.models import DemandeGroupement, EtudiantDemande, EvenementAPublier, EvenementTraite  # noqa: F401
from app.services.clustering_service import choisir_nombre_groupes

CLASSE_A = {"3001": 17.5, "3002": 14.0, "3003": 11.5, "3004": 8.5}
CLASSE_B = {"4001": 16.0, "4002": 12.0, "4003": 9.0, "4004": 13.0}
URL = "/api/clustering"


@pytest.fixture()
def client():
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture(autouse=True)
def _propre(monkeypatch):
    """Faux Profiling (HTTP) qui note chaque chemin appelé, et base vidée après chaque test."""
    appels = []

    def fake_get(url, params=None, headers=None, timeout=None):
        chemin = httpx.URL(url).raw_path.decode()
        appels.append(chemin)
        gpa = {**CLASSE_A, **CLASSE_B}.get(chemin.rsplit("/", 1)[-1])
        requete = httpx.Request("GET", url)
        if gpa is None:
            return httpx.Response(404, json={"status": 404}, request=requete)
        return httpx.Response(
            200,
            json={"id": 1, "studentId": chemin.rsplit("/", 1)[-1], "classId": 1, "gpa": gpa,
                  "status": "IN_PROGRESS", "completionRate": 25},
            request=requete,
        )

    profiling_client.profiling_breaker.reset()
    monkeypatch.setattr(profiling_client, "resoudre_url", lambda _: "http://profiling")
    monkeypatch.setattr(profiling_client.httpx, "get", fake_get)
    yield appels
    with SessionLocal() as db:
        for demande in db.query(DemandeGroupement).filter(DemandeGroupement.id != 1).all():
            from app.repositories.demande_repository import DemandeRepository
            DemandeRepository(db).delete(demande)
        db.query(EvenementAPublier).delete()
        db.commit()


@pytest.fixture()
def rabbit_configure(monkeypatch):
    monkeypatch.setattr(config, "RABBITMQ_URL", "amqp://localhost:5672/")
    monkeypatch.setattr(config, "RABBITMQ_EXCHANGE", "platform.events")
    monkeypatch.setattr(config, "RABBITMQ_ROUTING_KEY_CREATED", "groups.created")


def _corps(ids, **autres):
    return {"idCours": 12, "idEnseignant": 1, "etudiantIds": ids, "nombreGroupes": 2, **autres}


def _nb_demandes():
    with SessionLocal() as db:
        return db.query(DemandeGroupement).count()


def _evenements():
    with SessionLocal() as db:
        return db.query(EvenementAPublier).order_by(EvenementAPublier.date_creation).all()


@pytest.mark.parametrize("classe", [CLASSE_A, CLASSE_B])
def test_groupes_limites_aux_etudiants_de_la_classe(client, _propre, classe):
    r = client.post(URL, json=_corps([int(i) for i in classe]))
    assert r.status_code == 201, r.text
    groupes = r.json()["groupes"]
    assert sorted(i for g in groupes for i in g["etudiantIds"]) == sorted(classe)
    assert [g["nom"] for g in groupes] == ["Groupe 1", "Groupe 2"]
    assert all(len(g["etudiantIds"]) == 2 and g["ecartTypeGpa"] >= 0 for g in groupes)
    # Seuls les profils demandés sont lus, un par un
    assert sorted(_propre) == sorted(f"/api/profiles/{i}" for i in classe)
    assert r.headers["Location"] == f"/api/clustering/demandes/{r.json()['idDemandeMl']}"


def test_reexecution_garde_les_etudiants_de_la_classe(client):
    demande_id = client.post(URL, json=_corps(list(CLASSE_A))).json()["idDemandeMl"]
    assert client.get(f"/api/clustering/demandes/{demande_id}").json()["etudiantIds"] == list(CLASSE_A)
    assert client.post(f"/api/clustering/demandes/{demande_id}/executer").status_code == 202
    groupes = client.get(f"/api/clustering/demandes/{demande_id}/groupes").json()
    assert sorted(e["idEtudiant"] for g in groupes for e in g["etudiants"]) == sorted(CLASSE_A)


def test_route_existante_accepte_etudiant_ids(client):
    r = client.post("/api/clustering/demandes", json=_corps(["3001", 3002, "3001", "3003"]))
    assert r.status_code == 201 and r.json()["etudiantIds"] == ["3001", "3002", "3003"]
    demande_id = r.json()["id"]
    assert client.post(f"/api/clustering/demandes/{demande_id}/executer").status_code == 202
    sans_ids = client.post("/api/clustering/demandes", json={"idCours": 12, "idEnseignant": 1})
    assert sans_ids.status_code == 201 and sans_ids.json()["etudiantIds"] is None


def test_etudiant_inconnu_refuse_tout_sans_trace(client, rabbit_configure):
    avant = _nb_demandes()
    r = client.post(URL, json=_corps(["3001", "9998", "3002", "9999"]))
    assert r.status_code == 404
    assert "9998, 9999" in r.json()["detail"]
    assert _nb_demandes() == avant and _evenements() == []


@pytest.mark.parametrize("ids", [[], [3001], [3001, "3001"], None, "3001", [True, 3001], [3001, " "]])
def test_classe_vide_ou_ids_invalides(client, _propre, ids):
    for url in (URL, "/api/clustering/demandes"):
        if ids is None and url != URL:
            continue  # sur l'ancienne route, null = tous les profils
        r = client.post(url, json=_corps(ids))
        assert r.status_code == 400, (url, r.text)
        assert "application/problem+json" in r.headers["content-type"]
    assert _propre == []


def test_identifiant_ne_peut_pas_changer_le_chemin(client, _propre):
    assert client.post(URL, json=_corps(["../hello", "3001"])).status_code == 404
    assert "/api/profiles/..%2Fhello" in _propre


@pytest.mark.parametrize(
    "poids, statut",
    [('{"gpa": 0.5}', 201), ({"gpa": 2, "status": 0}, 201), ("", 201), ("pas du json", 400), ('{"python": 1}', 400)],
)
def test_poids_envoyes_en_texte_par_course(client, poids, statut):
    avant = _nb_demandes()
    r = client.post(URL, json=_corps(list(CLASSE_A), poidsCriteres=poids))
    assert r.status_code == statut, r.text
    if statut == 400:
        assert _nb_demandes() == avant  # aucune demande orpheline


def test_tailles_du_projet():
    assert choisir_nombre_groupes(10, None, 3, 5) == 2
    assert choisir_nombre_groupes(10, None, 2, 3) == 4
    assert choisir_nombre_groupes(10, 3, 3, 4) == 3
    assert choisir_nombre_groupes(10, None, None, None) is None
    for args in [(10, 2, 2, 4), (5, None, 3, 4), (4, 9, 1, 4)]:
        with pytest.raises(RequeteInvalide):
            choisir_nombre_groupes(*args)


def test_evenement_enregistre_avec_les_groupes(client, rabbit_configure):
    r = client.post(URL, json=_corps(list(CLASSE_A), demandeId=5))
    evenement, = _evenements()
    assert evenement.date_publication is None and evenement.routing_key == "groups.created"
    assert set(evenement.payload) == {"eventId", "eventType", "occurredAt", "payload"}
    contenu = evenement.payload["payload"]
    assert contenu["groupingRequestId"] == 5 and contenu["clusteringRequestId"] == r.json()["idDemandeMl"]
    assert [g["memberIds"] for g in contenu["groups"]] == [g["etudiantIds"] for g in r.json()["groupes"]]


def test_aucun_evenement_si_rabbitmq_non_configure(client):
    assert client.post(URL, json=_corps(list(CLASSE_A))).status_code == 201
    assert _evenements() == []


def test_rabbitmq_arrete_groupes_crees_puis_evenement_renvoye(client, rabbit_configure):
    assert client.post(URL, json=_corps(list(CLASSE_A), demandeId=5)).status_code == 201
    evenement_id = _evenements()[0].event_id

    arrete = SimpleNamespace(publish_confirmed=AsyncMock(return_value="RabbitMQ indisponible"))
    assert asyncio.run(outbox.publier_en_attente(arrete)) == 0
    e = _evenements()[0]
    assert (e.date_publication, e.tentatives, e.derniere_erreur) == (None, 1, "RabbitMQ indisponible")
    assert client.get("/health").json()["checks"]["rabbitmq"]["evenementsEnAttente"] == 1

    revenu = SimpleNamespace(publish_confirmed=AsyncMock(return_value=None))
    assert asyncio.run(outbox.publier_en_attente(revenu)) == 1
    e = _evenements()[0]
    assert e.date_publication is not None and e.tentatives == 2 and e.derniere_erreur is None
    assert revenu.publish_confirmed.call_args.args[1]["eventId"] == evenement_id  # même id : doublon détectable
    assert asyncio.run(outbox.publier_en_attente(revenu)) == 0


def test_publication_confirmee_ou_non(rabbit_configure, monkeypatch):
    monkeypatch.setattr(config, "RABBITMQ_PUBLISH_TIMEOUT", 0.05)
    message = {"eventId": "e1", "eventType": "groups.created"}

    async def jamais(*args, **kwargs):
        await asyncio.sleep(60)

    async def scenario(publish):
        manager = RabbitMQManager()
        manager._exchange = SimpleNamespace(publish=publish)
        return await manager.publish_confirmed("groups.created", message)

    assert asyncio.run(scenario(AsyncMock(return_value=SimpleNamespace(delivery_tag=1)))) is None
    assert "Aucune file" in asyncio.run(scenario(AsyncMock(return_value=SimpleNamespace(body=b"{}"))))
    assert "délai" in asyncio.run(scenario(jamais))
    assert "OSError" in asyncio.run(scenario(AsyncMock(side_effect=OSError("coupé"))))


def test_consommateurs_demarres_au_retour_de_rabbitmq(rabbit_configure, monkeypatch):
    monkeypatch.setattr(config, "OUTBOX_INTERVAL_SECS", 0.01)
    demarrer = AsyncMock()
    manager = SimpleNamespace(channel=None, connect=AsyncMock(side_effect=[False, False, True]))

    async def scenario():
        tache = asyncio.create_task(outbox.boucle_publication(demarrer, False, manager))
        await asyncio.sleep(0.5)
        tache.cancel()

    asyncio.run(scenario())
    assert manager.connect.await_count == 3
    demarrer.assert_awaited_once()


def test_sante_rabbitmq_down_pendant_une_panne(rabbit_configure):
    async def scenario():
        manager = RabbitMQManager()
        manager._connection = SimpleNamespace(is_closed=False, connected=asyncio.Event())
        pendant_la_panne = manager.get_status()
        manager._connection.connected.set()
        return pendant_la_panne, manager.get_status()

    assert asyncio.run(scenario()) == ("DOWN", "UP")
