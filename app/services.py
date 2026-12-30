"""Règles métier, indépendantes du framework web.

Les fonctions lèvent ErreurMetier (code HTTP + message) ; la couche API
la traduit en réponse. Cela permet de tester la logique sans serveur.
"""

import csv
import io
import secrets
import time
from datetime import datetime, timedelta, timezone

from . import config, geo
from .db import connexion, referentiel
from .securite import LONGUEUR_MIN, hacher, verifier


class ErreurMetier(Exception):
    def __init__(self, code: int, detail: str):
        super().__init__(detail)
        self.code = code
        self.detail = detail


# --- Heures : stockage en UTC, affichage dans le fuseau configuré -----------

def maintenant_utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def lire_heure(iso: str) -> datetime:
    heure = datetime.fromisoformat(iso)
    if heure.tzinfo is None:  # anciennes données enregistrées sans fuseau
        heure = heure.replace(tzinfo=config.FUSEAU)
    return heure


def en_local(iso: str) -> str:
    return lire_heure(iso).astimezone(config.FUSEAU).replace(tzinfo=None).isoformat(timespec="seconds")


# --- Comptes et sessions -----------------------------------------------------

def creer_ou_reinitialiser_compte(nom: str, mot_de_passe: str, admin: bool = False) -> str:
    nom = nom.strip()
    if not nom:
        raise ErreurMetier(400, "Nom vide")
    if len(mot_de_passe) < LONGUEUR_MIN:
        raise ErreurMetier(400, f"Mot de passe trop court ({LONGUEUR_MIN} caractères minimum)")
    role = "admin" if admin else "employe"
    with connexion() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO utilisateurs (nom, mot_de_passe, role) VALUES (?, ?, ?)",
            (nom, hacher(mot_de_passe), role),
        )
        # Réinitialiser un mot de passe coupe les sessions ouvertes.
        conn.execute("DELETE FROM sessions WHERE nom = ?", (nom,))
    return role


def ouvrir_session(nom: str, mot_de_passe: str) -> dict:
    nom = nom.strip()
    with connexion() as conn:
        ligne = conn.execute(
            "SELECT mot_de_passe, role FROM utilisateurs WHERE nom = ?", (nom,)
        ).fetchone()
        if ligne is None or not verifier(mot_de_passe, ligne["mot_de_passe"]):
            raise ErreurMetier(401, "Nom ou mot de passe incorrect")
        token = secrets.token_urlsafe(32)
        conn.execute(
            "INSERT INTO sessions (token, nom, cree) VALUES (?, ?, ?)",
            (token, nom, maintenant_utc()),
        )
    return {"token": token, "role": ligne["role"], "nom": nom}


def utilisateur_du_jeton(token: str) -> dict:
    with connexion() as conn:
        ligne = conn.execute(
            "SELECT s.nom, s.cree, u.role FROM sessions s "
            "JOIN utilisateurs u ON u.nom = s.nom WHERE s.token = ?",
            (token,),
        ).fetchone()
    if ligne is None:
        raise ErreurMetier(401, "Connexion requise")
    if datetime.now(timezone.utc) - lire_heure(ligne["cree"]) > config.DUREE_SESSION:
        fermer_session(token)
        raise ErreurMetier(401, "Session expirée, reconnecte-toi")
    return {"nom": ligne["nom"], "role": ligne["role"]}


def fermer_session(token: str) -> None:
    with connexion() as conn:
        conn.execute("DELETE FROM sessions WHERE token = ?", (token,))


def changer_mot_de_passe(nom: str, ancien: str, nouveau: str, token_actuel: str) -> None:
    if len(nouveau) < LONGUEUR_MIN:
        raise ErreurMetier(400, f"Mot de passe trop court ({LONGUEUR_MIN} caractères minimum)")
    if nouveau == ancien:
        raise ErreurMetier(400, "Le nouveau mot de passe doit être différent de l'ancien")
    with connexion() as conn:
        ligne = conn.execute("SELECT mot_de_passe FROM utilisateurs WHERE nom = ?", (nom,)).fetchone()
        if ligne is None or not verifier(ancien, ligne["mot_de_passe"]):
            raise ErreurMetier(403, "Ancien mot de passe incorrect")
        conn.execute("UPDATE utilisateurs SET mot_de_passe = ? WHERE nom = ?", (hacher(nouveau), nom))
        # Les autres appareils sont déconnectés, la session en cours reste ouverte.
        conn.execute("DELETE FROM sessions WHERE nom = ? AND token != ?", (nom, token_actuel))


# --- Limitation des tentatives de connexion ---------------------------------

class Limiteur:
    """Compte les échecs récents par clé (adresse IP ou nom), en mémoire."""

    def __init__(self, fenetre_s: int = config.FENETRE_ECHECS_S):
        self.fenetre = fenetre_s
        self.echecs: dict[str, list[float]] = {}

    def bloque(self, cle: str, maximum: int) -> bool:
        maintenant = time.time()
        recents = [t for t in self.echecs.get(cle, []) if maintenant - t < self.fenetre]
        if recents:
            self.echecs[cle] = recents
        else:
            self.echecs.pop(cle, None)
        return len(recents) >= maximum

    def noter(self, cle: str) -> None:
        if len(self.echecs) > 5000:  # borne la mémoire face à un balayage massif
            limite = time.time() - self.fenetre
            for k in [k for k, v in self.echecs.items() if not v or v[-1] < limite]:
                self.echecs.pop(k, None)
        self.echecs.setdefault(cle, []).append(time.time())

    def effacer(self, cle: str) -> None:
        self.echecs.pop(cle, None)


# --- Pointages ---------------------------------------------------------------

def _controler_sequence(conn, nom: str, site: str, type_pointage: str):
    dernier = conn.execute(
        "SELECT type, heure FROM pointages WHERE employe = ? AND site = ? ORDER BY id DESC LIMIT 1",
        (nom, site),
    ).fetchone()
    if type_pointage == "arrivee" and dernier is not None and dernier["type"] == "arrivee":
        raise ErreurMetier(409, "Arrivée déjà enregistrée : pointe d'abord ton départ")
    if type_pointage == "depart" and (dernier is None or dernier["type"] == "depart"):
        raise ErreurMetier(409, "Aucune arrivée en cours à clôturer")
    return dernier


def enregistrer(nom, site, type_pointage, lat=None, lon=None, precision=None) -> dict:
    site = site.strip()
    if site not in referentiel.sites_de(nom):
        raise ErreurMetier(400, "Site non attribué à cet employé")
    if (lat is None) != (lon is None):
        raise ErreurMetier(400, "lat et lon doivent être envoyés ensemble")
    if lat is not None and not geo.coordonnees_valides(lat, lon):
        raise ErreurMetier(400, "Coordonnées invalides")

    statut, distance = geo.statut_position(referentiel.sites.get(site), lat, lon)

    with connexion() as conn:
        _controler_sequence(conn, nom, site, type_pointage)
        heure = maintenant_utc()  # heure du serveur, jamais celle du téléphone
        conn.execute(
            "INSERT INTO pointages (employe, site, type, heure, lat, lon, precision_m, distance_m, statut_position) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (nom, site, type_pointage, heure, lat, lon, precision, distance, statut),
        )
    return {
        "employe": nom,
        "site": site,
        "type": type_pointage,
        "heure": heure,
        "heure_locale": en_local(heure),
        "distance_m": distance,
        "statut_position": statut,
    }


def ajouter_manuel(employe: str, site: str, type_pointage: str, heure_locale: str, admin: str) -> dict:
    """Correction par l'administration (départ oublié, téléphone sans batterie...)."""
    if type_pointage not in ("arrivee", "depart"):
        raise ErreurMetier(400, "Type inconnu")
    if site not in referentiel.sites_de(employe):
        raise ErreurMetier(400, "Site non attribué à cet employé")
    try:
        locale = datetime.fromisoformat(heure_locale)
    except ValueError:
        raise ErreurMetier(400, "Heure invalide (format AAAA-MM-JJTHH:MM)") from None
    if locale.tzinfo is None:
        locale = locale.replace(tzinfo=config.FUSEAU)
    heure_dt = locale.astimezone(timezone.utc)
    if heure_dt > datetime.now(timezone.utc):
        raise ErreurMetier(400, "Impossible de saisir un pointage dans le futur")
    heure = heure_dt.isoformat(timespec="seconds")

    with connexion() as conn:
        dernier = _controler_sequence(conn, employe, site, type_pointage)
        if dernier is not None and lire_heure(dernier["heure"]) >= heure_dt:
            raise ErreurMetier(400, "L'heure doit être postérieure au dernier pointage de ce site")
        conn.execute(
            "INSERT INTO pointages (employe, site, type, heure, statut_position, corrige_par) "
            "VALUES (?, ?, ?, ?, 'saisie_admin', ?)",
            (employe, site, type_pointage, heure, admin),
        )
    return {"employe": employe, "site": site, "type": type_pointage, "heure_locale": en_local(heure)}


def lire_pointages() -> list[dict]:
    with connexion() as conn:
        lignes = conn.execute(
            "SELECT id, employe, site, type, heure, distance_m, statut_position, corrige_par "
            "FROM pointages ORDER BY id"
        ).fetchall()
    resultat = []
    for ligne in lignes:
        p = dict(ligne)
        p["heure_locale"] = en_local(p["heure"])
        resultat.append(p)
    return resultat


def calculer_durees(pointages: list[dict] | None = None):
    """Associe chaque départ à l'arrivée précédente du même employé sur le même site.

    Renvoie (passages terminés, passages encore en cours).
    """
    if pointages is None:
        pointages = lire_pointages()
    resultats, en_cours = [], {}
    for p in pointages:
        cle = (p["employe"], p["site"])
        if p["type"] == "arrivee":
            en_cours[cle] = p
        elif p["type"] == "depart" and cle in en_cours:
            a = en_cours.pop(cle)
            minutes = round((lire_heure(p["heure"]) - lire_heure(a["heure"])).total_seconds() / 60, 1)
            resultats.append({
                "employe": p["employe"],
                "site": p["site"],
                "debut_local": en_local(a["heure"]),
                "fin_local": en_local(p["heure"]),
                "minutes": minutes,
                "a_verifier": minutes > config.SEUIL_ALERTE_MIN,
                "statut_debut": a["statut_position"],
                "statut_fin": p["statut_position"],
                "distance_debut": a["distance_m"],
                "distance_fin": p["distance_m"],
                "position_ok": a["statut_position"] == geo.DANS_ZONE and p["statut_position"] == geo.DANS_ZONE,
                "corrige": bool(a.get("corrige_par") or p.get("corrige_par")),
            })
    actifs = [
        {
            "employe": p["employe"],
            "site": p["site"],
            "depuis_local": en_local(p["heure"]),
            "depuis": p["heure"],
            "statut_position": p["statut_position"],
            "distance_m": p["distance_m"],
        }
        for p in en_cours.values()
    ]
    return resultats, actifs


def export_csv(mois: str | None = None) -> str:
    if mois is not None:
        try:
            datetime.strptime(mois, "%Y-%m")
        except ValueError:
            raise ErreurMetier(400, "Format du mois : AAAA-MM, par exemple 2026-11") from None
    resultats, _ = calculer_durees()
    sortie = io.StringIO()
    ecrivain = csv.writer(sortie, delimiter=";")  # Excel en français attend « ; »
    ecrivain.writerow([
        "employe", "site", "debut", "fin", "minutes", "heures",
        "a_verifier", "statut_arrivee", "distance_arrivee_m", "statut_depart", "distance_depart_m", "corrige",
    ])
    for d in resultats:
        if mois and not d["debut_local"].startswith(mois):
            continue
        ecrivain.writerow([
            d["employe"], d["site"],
            d["debut_local"].replace("T", " "), d["fin_local"].replace("T", " "),
            str(d["minutes"]).replace(".", ","),
            str(round(d["minutes"] / 60, 2)).replace(".", ","),
            "oui" if d["a_verifier"] else "non",
            d["statut_debut"] or "", d["distance_debut"] if d["distance_debut"] is not None else "",
            d["statut_fin"] or "", d["distance_fin"] if d["distance_fin"] is not None else "",
            "oui" if d["corrige"] else "non",
        ])
    return "\ufeff" + sortie.getvalue()  # BOM : accents corrects dans Excel


def purger(mois: int = config.CONSERVATION_MOIS) -> dict:
    """Supprime les pointages plus anciens que la durée de conservation, et les sessions expirées."""
    limite = datetime.now(timezone.utc) - timedelta(days=30 * mois)
    limite_session = datetime.now(timezone.utc) - config.DUREE_SESSION
    with connexion() as conn:
        anciens = [
            r["id"] for r in conn.execute("SELECT id, heure FROM pointages")
            if lire_heure(r["heure"]) < limite
        ]
        conn.executemany("DELETE FROM pointages WHERE id = ?", [(i,) for i in anciens])
        expirees = [
            r["token"] for r in conn.execute("SELECT token, cree FROM sessions")
            if lire_heure(r["cree"]) < limite_session
        ]
        conn.executemany("DELETE FROM sessions WHERE token = ?", [(t,) for t in expirees])
    return {"pointages_supprimes": len(anciens), "sessions_supprimees": len(expirees)}
