"""Réglages lus dans les variables d'environnement.

Tout ce qui change d'une machine à l'autre passe par ici : le code reste
identique en local, dans le conteneur et sur le serveur.
"""

import os
from datetime import timedelta
from zoneinfo import ZoneInfo

DATA_DIR = os.environ.get("DATA_DIR", "data")
BACKUP_DIR = os.environ.get("BACKUP_DIR", "backups")

# Fuseau d'affichage : les heures sont stockées en UTC et converties ici.
FUSEAU = ZoneInfo(os.environ.get("FUSEAU", "Europe/Paris"))

DUREE_SESSION = timedelta(hours=int(os.environ.get("DUREE_SESSION_H", "12")))

# Au-delà de cette durée, un passage est signalé (départ oublié probable).
SEUIL_ALERTE_MIN = int(os.environ.get("SEUIL_ALERTE_MIN", "720"))

# Limitation des tentatives de connexion.
FENETRE_ECHECS_S = 900
MAX_ECHECS_IP = 5
MAX_ECHECS_NOM = 20

# En production, on ne publie pas la carte de l'API.
SANS_DOCS = os.environ.get("DISABLE_DOCS") == "1"

# Durée de conservation des pointages (RGPD), utilisée par la commande « purger ».
CONSERVATION_MOIS = int(os.environ.get("CONSERVATION_MOIS", "12"))


def chemin(nom: str) -> str:
    return os.path.join(DATA_DIR, nom)
