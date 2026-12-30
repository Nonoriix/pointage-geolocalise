"""Outils d'administration en ligne de commande.

    python -m app.cli compte NOM [--admin]          créer / réinitialiser un compte
    python -m app.cli ajouter EMPLOYE SITE ADRESSE  rattacher un employé à un site (géocodage)
    python -m app.cli geocoder                      adresses.json -> sites.json
    python -m app.cli sauvegarde                    copie cohérente de la base + rotation
    python -m app.cli purger [--mois 12]            appliquer la durée de conservation
    python -m app.cli comptes                       lister les comptes

Dans le conteneur : docker compose exec pointage python -m app.cli ...
"""

import argparse
import getpass
import json
import os
import shutil
import sqlite3
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime

from . import config, services
from .db import connexion, init_db

URL_GEOCODAGE = "https://data.geopf.fr/geocodage/search/"  # Géoplateforme IGN, sans clé
RAYON_DEFAUT_M = 100
SCORE_MIN = 0.8
GARDER_SAUVEGARDES = 30


def geocoder_adresse(adresse: str):
    params = urllib.parse.urlencode({"q": adresse, "limit": 1})
    with urllib.request.urlopen(URL_GEOCODAGE + "?" + params, timeout=10) as rep:
        reponse = json.load(rep)
    if not reponse.get("features"):
        return None
    premier = reponse["features"][0]
    lon, lat = premier["geometry"]["coordinates"]
    return {
        "lat": round(lat, 6),
        "lon": round(lon, 6),
        "score": premier["properties"].get("score", 0),
        "libelle": premier["properties"].get("label", ""),
    }


def lire_json(nom: str) -> dict:
    try:
        with open(config.chemin(nom), encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


def ecrire_json(nom: str, donnees: dict) -> None:
    """Écriture atomique : un fichier à moitié écrit n'est jamais lu par l'API."""
    chemin = config.chemin(nom)
    tmp = chemin + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(donnees, f, ensure_ascii=False, indent=2)
    os.chmod(tmp, 0o600)
    os.replace(tmp, chemin)


def cmd_compte(args):
    init_db()
    mdp = getpass.getpass("Mot de passe : ")
    if getpass.getpass("Confirmation : ") != mdp:
        sys.exit("Les deux saisies diffèrent.")
    try:
        role = services.creer_ou_reinitialiser_compte(args.nom, mdp, args.admin)
    except services.ErreurMetier as e:
        sys.exit(e.detail)
    print(f"Compte prêt pour {args.nom.strip()} (rôle : {role})")


def cmd_comptes(_args):
    init_db()
    with connexion() as conn:
        for ligne in conn.execute("SELECT nom, role FROM utilisateurs ORDER BY role, nom"):
            print(f"{ligne['role']:8} {ligne['nom']}")


def cmd_ajouter(args):
    employe, site, adresse = args.employe.strip(), args.site.strip(), args.adresse.strip()
    donnees, sites = lire_json("donnees.json"), lire_json("sites.json")

    if site in sites:
        print("Site existant, coordonnées conservées :", site)
        coord = sites[site]
    else:
        trouve = geocoder_adresse(adresse)
        if trouve is None:
            sys.exit("Adresse introuvable : rien n'a été modifié.")
        print(f"Adresse trouvée ({trouve['score']:.2f}) : {trouve['libelle']}")
        if trouve["score"] < SCORE_MIN:
            sys.exit("Correspondance trop incertaine : précise l'adresse. Rien n'a été modifié.")
        coord = {"lat": trouve["lat"], "lon": trouve["lon"], "rayon_m": RAYON_DEFAUT_M}

    nouveau = employe not in donnees
    liste = donnees.setdefault(employe, [])
    if site not in liste:
        liste.append(site)
    print("Employé :", employe, "(nouveau)" if nouveau else "(existant)", "->", liste)

    if args.essai:
        print("Essai à blanc : rien n'a été écrit.")
        return
    archive = os.path.join(config.DATA_DIR, "archives", datetime.now().strftime("%Y%m%d_%H%M%S"))
    os.makedirs(archive, mode=0o700, exist_ok=True)
    for nom in ("donnees.json", "sites.json"):
        if os.path.exists(config.chemin(nom)):
            shutil.copy2(config.chemin(nom), archive)
    sites[site] = coord
    ecrire_json("sites.json", sites)
    ecrire_json("donnees.json", donnees)
    print("OK. Anciennes versions dans :", archive)
    if nouveau:
        print(f"Crée maintenant son compte : python -m app.cli compte \"{employe}\"")


def cmd_geocoder(_args):
    adresses = lire_json("adresses.json")
    if not adresses:
        sys.exit("data/adresses.json est vide ou absent (voir data.example/adresses.json).")
    sites = lire_json("sites.json")
    for nom, adresse in adresses.items():
        try:
            trouve = geocoder_adresse(adresse)
        except Exception as erreur:  # réseau, service indisponible
            print(f"ECHEC       {nom} : {erreur}")
            continue
        if trouve is None:
            print(f"INTROUVABLE {nom}")
            continue
        rayon = sites.get(nom, {}).get("rayon_m", RAYON_DEFAUT_M)  # un rayon ajusté est conservé
        sites[nom] = {"lat": trouve["lat"], "lon": trouve["lon"], "rayon_m": rayon}
        print(f"OK ({trouve['score']:.2f})  {nom} -> {trouve['libelle']}")
        time.sleep(0.2)  # politesse envers le service public
    ecrire_json("sites.json", sites)
    print(len(sites), "site(s) dans sites.json")


def cmd_sauvegarde(_args):
    source = config.chemin("pointage.db")
    if not os.path.exists(source):
        sys.exit("Base introuvable : " + source)
    os.makedirs(config.BACKUP_DIR, mode=0o700, exist_ok=True)
    dossier = os.path.join(config.BACKUP_DIR, datetime.now().strftime("%Y-%m-%d_%H%M%S"))
    os.makedirs(dossier, mode=0o700)

    # API de sauvegarde SQLite : copie cohérente même pendant que l'appli écrit.
    src, dst = sqlite3.connect(source), sqlite3.connect(os.path.join(dossier, "pointage.db"))
    with dst:
        src.backup(dst)
    dst.close()
    src.close()

    for nom in ("donnees.json", "sites.json"):
        if os.path.exists(config.chemin(nom)):
            shutil.copy2(config.chemin(nom), dossier)
    for nom in os.listdir(dossier):
        os.chmod(os.path.join(dossier, nom), 0o600)

    controle = sqlite3.connect(os.path.join(dossier, "pointage.db"))
    resultat = controle.execute("PRAGMA integrity_check").fetchone()[0]
    controle.close()
    if resultat != "ok":
        sys.exit("Sauvegarde corrompue : " + resultat)

    anciens = sorted(d for d in os.listdir(config.BACKUP_DIR) if os.path.isdir(os.path.join(config.BACKUP_DIR, d)))
    for ancien in anciens[:-GARDER_SAUVEGARDES]:
        shutil.rmtree(os.path.join(config.BACKUP_DIR, ancien))
    print("Sauvegarde OK :", dossier)


def cmd_purger(args):
    init_db()
    resultat = services.purger(args.mois)
    print(f"{resultat['pointages_supprimes']} pointage(s) de plus de {args.mois} mois supprimé(s), "
          f"{resultat['sessions_supprimees']} session(s) expirée(s) supprimée(s).")


def main(argv=None):
    p = argparse.ArgumentParser(prog="python -m app.cli", description="Administration du pointage")
    sous = p.add_subparsers(dest="commande", required=True)

    c = sous.add_parser("compte", help="créer ou réinitialiser un compte")
    c.add_argument("nom")
    c.add_argument("--admin", action="store_true")
    c.set_defaults(func=cmd_compte)

    sous.add_parser("comptes", help="lister les comptes").set_defaults(func=cmd_comptes)

    a = sous.add_parser("ajouter", help="rattacher un employé à un site")
    a.add_argument("employe")
    a.add_argument("site")
    a.add_argument("adresse")
    a.add_argument("--essai", action="store_true", help="afficher sans écrire")
    a.set_defaults(func=cmd_ajouter)

    sous.add_parser("geocoder", help="adresses.json -> sites.json").set_defaults(func=cmd_geocoder)
    sous.add_parser("sauvegarde", help="sauvegarder la base").set_defaults(func=cmd_sauvegarde)

    pu = sous.add_parser("purger", help="supprimer les données trop anciennes")
    pu.add_argument("--mois", type=int, default=config.CONSERVATION_MOIS)
    pu.set_defaults(func=cmd_purger)

    args = p.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
