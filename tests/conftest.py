import shutil
from pathlib import Path

import pytest

from app import config
from app.db import init_db, referentiel

RACINE = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def donnees(tmp_path, monkeypatch):
    """Chaque test travaille dans un dossier data/ neuf, rempli des données fictives."""
    dossier = tmp_path / "data"
    shutil.copytree(RACINE / "data.example", dossier)
    monkeypatch.setattr(config, "DATA_DIR", str(dossier))
    monkeypatch.setattr(config, "BACKUP_DIR", str(tmp_path / "backups"))
    referentiel._cache.clear()
    init_db()
    return dossier
