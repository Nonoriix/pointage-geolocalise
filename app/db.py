"""Base SQLite et référentiel (employés, sites).

La base contient les comptes, les sessions et les pointages.
Le référentiel (qui travaille où, coordonnées des sites) est dans deux
fichiers JSON du dossier data/, relus automatiquement s'ils changent.
"""

import json
import os
import sqlite3

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS utilisateurs (
    nom TEXT PRIMARY KEY,
    mot_de_passe TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'employe'
);
CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY,
    nom TEXT NOT NULL,
    cree TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS pointages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    employe TEXT NOT NULL,
    site TEXT NOT NULL,
    type TEXT NOT NULL CHECK (type IN ('arrivee', 'depart')),
    heure TEXT NOT NULL,
    lat REAL,
    lon REAL,
    precision_m REAL,
    distance_m REAL,
    statut_position TEXT,
    corrige_par TEXT
);
CREATE INDEX IF NOT EXISTS idx_pointages_employe_site ON pointages (employe, site, id);
"""

# Colonnes ajoutées au fil des versions : une base ancienne est migrée sans perte.
MIGRATIONS = {
    "pointages": [
        ("lat", "REAL"),
        ("lon", "REAL"),
        ("precision_m", "REAL"),
        ("distance_m", "REAL"),
        ("statut_position", "TEXT"),
        ("corrige_par", "TEXT"),
    ],
    "utilisateurs": [("role", "TEXT NOT NULL DEFAULT 'employe'")],
}


def connexion() -> sqlite3.Connection:
    os.makedirs(config.DATA_DIR, exist_ok=True)
    conn = sqlite3.connect(config.chemin("pointage.db"))
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with connexion() as conn:
        conn.executescript(SCHEMA)
        for table, colonnes in MIGRATIONS.items():
            existantes = {c["name"] for c in conn.execute(f"PRAGMA table_info({table})")}
            for nom, type_sql in colonnes:
                if nom not in existantes:
                    conn.execute(f"ALTER TABLE {table} ADD COLUMN {nom} {type_sql}")


class Referentiel:
    """Lit donnees.json et sites.json, et les relit quand ils sont modifiés."""

    def __init__(self):
        self._cache = {}

    def _lire(self, nom: str) -> dict:
        chemin = config.chemin(nom)
        try:
            mtime = os.path.getmtime(chemin)
        except FileNotFoundError:
            return {}
        en_cache = self._cache.get(nom)
        if en_cache and en_cache[0] == mtime:
            return en_cache[1]
        with open(chemin, encoding="utf-8") as f:
            contenu = json.load(f)
        self._cache[nom] = (mtime, contenu)
        return contenu

    @property
    def employes(self) -> dict[str, list[str]]:
        return self._lire("donnees.json")

    @property
    def sites(self) -> dict[str, dict]:
        return self._lire("sites.json")

    def sites_de(self, nom: str) -> list[str]:
        return self.employes.get(nom, [])


referentiel = Referentiel()
