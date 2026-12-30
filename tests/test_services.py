import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from app import config, services
from app.services import ErreurMetier

DANS_ZONE = {"lat": 48.856614, "lon": 2.352222}


def test_compte_puis_connexion():
    services.creer_ou_reinitialiser_compte("Alice", "mot-de-passe-1")
    session = services.ouvrir_session("Alice", "mot-de-passe-1")
    assert session["role"] == "employe"
    assert services.utilisateur_du_jeton(session["token"])["nom"] == "Alice"


def test_mauvais_mot_de_passe():
    services.creer_ou_reinitialiser_compte("Alice", "mot-de-passe-1")
    with pytest.raises(ErreurMetier) as e:
        services.ouvrir_session("Alice", "faux")
    assert e.value.code == 401


def test_mot_de_passe_trop_court():
    with pytest.raises(ErreurMetier):
        services.creer_ou_reinitialiser_compte("Alice", "court")


def test_session_expiree():
    services.creer_ou_reinitialiser_compte("Alice", "mot-de-passe-1")
    token = services.ouvrir_session("Alice", "mot-de-passe-1")["token"]
    ancienne = (datetime.now(timezone.utc) - timedelta(hours=13)).isoformat()
    with sqlite3.connect(config.chemin("pointage.db")) as conn:
        conn.execute("UPDATE sessions SET cree = ?", (ancienne,))
    with pytest.raises(ErreurMetier) as e:
        services.utilisateur_du_jeton(token)
    assert e.value.code == 401


def test_cycle_arrivee_depart():
    a = services.enregistrer("Alice", "Site Hôtel de Ville", "arrivee", **DANS_ZONE)
    assert a["statut_position"] == "dans_zone"
    assert a["heure"].endswith("+00:00")  # stockée en UTC
    services.enregistrer("Alice", "Site Hôtel de Ville", "depart")
    passages, en_cours = services.calculer_durees()
    assert len(passages) == 1 and en_cours == []
    assert passages[0]["statut_fin"] == "absente"
    assert not passages[0]["position_ok"]


def test_double_arrivee_refusee():
    services.enregistrer("Alice", "Site Concorde", "arrivee")
    with pytest.raises(ErreurMetier) as e:
        services.enregistrer("Alice", "Site Concorde", "arrivee")
    assert e.value.code == 409


def test_depart_sans_arrivee_refuse():
    with pytest.raises(ErreurMetier) as e:
        services.enregistrer("Bruno", "Site Concorde", "depart")
    assert e.value.code == 409


def test_site_non_attribue():
    with pytest.raises(ErreurMetier) as e:
        services.enregistrer("Bruno", "Site Bastille", "arrivee")
    assert e.value.code == 400


def test_hors_zone_signale_sans_bloquer():
    p = services.enregistrer("Alice", "Site Concorde", "arrivee", lat=48.80, lon=2.30)
    assert p["statut_position"] == "hors_zone"
    assert p["distance_m"] > 1000


def test_saisie_manuelle_cloture_un_depart_oublie():
    services.enregistrer("Chloé", "Site Bastille", "arrivee")
    dans_une_minute = datetime.now(config.FUSEAU) + timedelta(minutes=1)
    with pytest.raises(ErreurMetier):  # pas de saisie dans le futur
        services.ajouter_manuel("Chloé", "Site Bastille", "depart", dans_une_minute.isoformat(), "Admin")
    with pytest.raises(ErreurMetier):  # pas avant l'arrivée
        services.ajouter_manuel("Chloé", "Site Bastille", "depart", "2020-01-01T10:00", "Admin")


def test_duree_anormale_signalee():
    with sqlite3.connect(config.chemin("pointage.db")) as conn:
        conn.execute(
            "INSERT INTO pointages (employe, site, type, heure, statut_position) VALUES "
            "('Alice', 'Site Concorde', 'arrivee', '2026-01-05T07:00:00+00:00', 'dans_zone'),"
            "('Alice', 'Site Concorde', 'depart', '2026-01-05T21:00:00+00:00', 'dans_zone')"
        )
    passages, _ = services.calculer_durees()
    assert passages[0]["minutes"] == 840
    assert passages[0]["a_verifier"]


def test_changement_heure_ete():
    # Nuit du passage à l'heure d'été (30 mars 2025) : 3 h réelles, pas 4.
    with sqlite3.connect(config.chemin("pointage.db")) as conn:
        conn.execute(
            "INSERT INTO pointages (employe, site, type, heure, statut_position) VALUES "
            "('Alice', 'Site Concorde', 'arrivee', '2025-03-30T00:00:00+00:00', 'dans_zone'),"
            "('Alice', 'Site Concorde', 'depart', '2025-03-30T03:00:00+00:00', 'dans_zone')"
        )
    passage = services.calculer_durees()[0][0]
    assert passage["minutes"] == 180
    assert passage["debut_local"] == "2025-03-30T01:00:00"
    assert passage["fin_local"] == "2025-03-30T05:00:00"


def test_export_csv():
    services.enregistrer("Alice", "Site Concorde", "arrivee")
    services.enregistrer("Alice", "Site Concorde", "depart")
    contenu = services.export_csv()
    assert contenu.startswith("\ufeffemploye;site;")
    assert "Alice;Site Concorde" in contenu
    with pytest.raises(ErreurMetier):
        services.export_csv("novembre")


def test_purge_conservation():
    with sqlite3.connect(config.chemin("pointage.db")) as conn:
        conn.execute(
            "INSERT INTO pointages (employe, site, type, heure) VALUES "
            "('Alice', 'Site Concorde', 'arrivee', '2020-01-01T08:00:00+00:00')"
        )
    services.enregistrer("Bruno", "Site Concorde", "arrivee")
    assert services.purger(12)["pointages_supprimes"] == 1
    assert len(services.lire_pointages()) == 1


def test_limiteur():
    lim = services.Limiteur(fenetre_s=60)
    for _ in range(5):
        assert not lim.bloque("ip:x", 5)
        lim.noter("ip:x")
    assert lim.bloque("ip:x", 5)
    lim.effacer("ip:x")
    assert not lim.bloque("ip:x", 5)


def test_saisie_manuelle_valide():
    with sqlite3.connect(config.chemin("pointage.db")) as conn:
        conn.execute(
            "INSERT INTO pointages (employe, site, type, heure, statut_position) VALUES "
            "('Chloé', 'Site Bastille', 'arrivee', '2026-01-05T07:00:00+00:00', 'dans_zone')"
        )
    services.ajouter_manuel("Chloé", "Site Bastille", "depart", "2026-01-05T11:30", "Admin")
    passage = services.calculer_durees()[0][0]
    assert passage["minutes"] == 210  # 8h00 -> 11h30 heure de Paris
    assert passage["corrige"]
