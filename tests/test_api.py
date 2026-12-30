"""Tests de bout en bout de l'API (nécessitent fastapi et httpx)."""

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from app import services  # noqa: E402
from app.main import app, limiteur  # noqa: E402


@pytest.fixture
def client():
    limiteur.echecs.clear()
    services.creer_ou_reinitialiser_compte("Alice", "mot-de-passe-1")
    services.creer_ou_reinitialiser_compte("Admin", "mot-de-passe-admin", admin=True)
    with TestClient(app) as c:
        yield c


def jeton(client, nom, mdp):
    r = client.post("/connexion", json={"nom": nom, "mot_de_passe": mdp})
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["token"]}


def test_sante(client):
    assert client.get("/sante").json()["statut"] == "ok"


def test_pages_servies(client):
    assert client.get("/app/").status_code == 200
    assert client.get("/app/admin.html").status_code == 200


def test_parcours_employe(client):
    h = jeton(client, "Alice", "mot-de-passe-1")
    assert client.get("/moi", headers=h).json()["sites"] == ["Site Hôtel de Ville", "Site Concorde"]
    r = client.post("/pointages/arrivee", params={"site": "Site Concorde"}, headers=h)
    assert r.status_code == 200
    assert client.post("/pointages/arrivee", params={"site": "Site Concorde"}, headers=h).status_code == 409


def test_employe_exclu_de_l_admin(client):
    h = jeton(client, "Alice", "mot-de-passe-1")
    assert client.get("/admin/durees", headers=h).status_code == 403


def test_sans_jeton(client):
    assert client.post("/pointages/arrivee", params={"site": "Site Concorde"}).status_code in (401, 403)


def test_deconnexion_revoque_le_jeton(client):
    h = jeton(client, "Alice", "mot-de-passe-1")
    assert client.post("/deconnexion", headers=h).status_code == 200
    assert client.get("/moi", headers=h).status_code == 401


def test_limitation_des_tentatives(client):
    codes = [
        client.post("/connexion", json={"nom": "Inconnu", "mot_de_passe": "faux"}).status_code
        for _ in range(7)
    ]
    assert codes == [401] * 5 + [429] * 2


def test_admin_export(client):
    h = jeton(client, "Admin", "mot-de-passe-admin")
    r = client.get("/admin/export.csv", headers=h)
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/csv")
